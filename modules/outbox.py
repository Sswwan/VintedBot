"""File persistante par recherche et destination, avec un seul expéditeur."""
import json
import logging
import sqlite3
import time
from collections import defaultdict
from threading import Lock

# Une seule requête simultanée par destination dans le processus de surveillance.
_locks = defaultdict(Lock)
_schema_lock = Lock()

from contracts import DeliveryError, Listing, Notifier


class Outbox:
    def __init__(self, db: sqlite3.Connection, search: str, channel: str, target: Notifier,
                 *, search_name: str | None = None):
        self.search_name = search_name
        self.db = db
        self.scope = (search, channel)
        self.target = target
        db.execute("""CREATE TABLE IF NOT EXISTS outbox (
            seq INTEGER PRIMARY KEY, search TEXT NOT NULL, channel TEXT NOT NULL,
            item_id TEXT NOT NULL, title TEXT NOT NULL, cents INTEGER NOT NULL, url TEXT,
            UNIQUE(search, channel, item_id))""")

        db.execute("""CREATE TABLE IF NOT EXISTS blocked (
            search TEXT, channel TEXT, PRIMARY KEY(search, channel))""")

        db.execute("""CREATE TABLE IF NOT EXISTS pauses (
            channel TEXT PRIMARY KEY, until REAL, reason TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS rejected (
            id INTEGER PRIMARY KEY AUTOINCREMENT, search TEXT, channel TEXT,
            item_id TEXT, title TEXT, cents INTEGER, url TEXT, reason TEXT)""")

        with _schema_lock:
            for table in ("outbox", "rejected"):
                columns = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
                if "previous_cents" not in columns:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN previous_cents INTEGER")

                if "metadata" not in columns:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN metadata TEXT")

    def send(self, item: Listing) -> None:
        metadata = json.dumps(dict(brand=item.brand, size=item.size, photo_url=item.photo_url,
                                   search_name=self.search_name or item.search_name))
        # Même transaction que l'identifiant vu. Le moniteur valide les deux.
        self.db.execute("""INSERT INTO outbox(search, channel, item_id, title, cents, url, previous_cents, metadata)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(search, channel, item_id) DO NOTHING""",
            (*self.scope, item.event_id, item.title, item.price_cents, item.url, item.previous_price_cents, metadata))

    def flush(self) -> None:
        if self.db.in_transaction:
            raise RuntimeError("Valider les alertes avant l’envoi")
        with _locks[self.scope[1]]:
            self._deliver()

    def _deliver(self) -> None:
        channel = self.scope[1]
        pause = self.db.execute("SELECT until FROM pauses WHERE channel=?", (channel,)).fetchone()
        if pause:
            if pause[0] is None or pause[0] > time.time():
                return
            with self.db:
                self.db.execute("DELETE FROM pauses WHERE channel=?", (channel,))
        while True:
            row = self.db.execute("""SELECT seq, item_id, title, cents, url, previous_cents, metadata FROM outbox
                WHERE search=? AND channel=? ORDER BY seq LIMIT 1""", self.scope).fetchone()
            if row is None:
                with self.db:
                    self.db.execute("DELETE FROM blocked WHERE search=? AND channel=?", self.scope)
                return
            try:
                _, event_id, title, cents, url, previous, metadata = row
                item_id = event_id.split(":", 2)[-1] if previous is not None else event_id
                self.target.send(Listing(item_id, title, cents, url, previous_price_cents=previous,
                                         **json.loads(metadata or "{}")))
            except DeliveryError as exc:
                with self.db:
                    if exc.invalid:
                        cursor = self.db.execute("""INSERT INTO rejected
                            (search, channel, item_id, title, cents, url, previous_cents, metadata, reason)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""", (*self.scope, *row[1:], str(exc)))
                        self.db.execute("DELETE FROM outbox WHERE seq=?", (row[0],))
                        logging.warning("Alerte isolée #%d — %s", cursor.lastrowid, exc)
                        continue
                    if exc.suspended or exc.retry_after is not None:
                        until = None if exc.suspended else time.time() + exc.retry_after
                        self.db.execute("INSERT OR REPLACE INTO pauses VALUES (?,?,?)",
                                        (channel, until, str(exc)))
                        logging.warning("Destination suspendue — %s", exc)
                    else:
                        self.db.execute("INSERT OR IGNORE INTO blocked VALUES (?,?)", self.scope)
                        logging.warning("%s — nouvel essai au prochain relevé", exc)
                return
            with self.db:
                self.db.execute("DELETE FROM outbox WHERE seq=?", (row[0],))


def retry(db: sqlite3.Connection, failure_id: int) -> None:
    """Réinsérer uniquement le message choisi, sans appel réseau."""
    shared = set.intersection(*(
        {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        for table in ("outbox", "rejected")))
    extra = "".join(", " + field for field in ("previous_cents", "metadata") if field in shared)
    with db:
        cursor = db.execute(f"""INSERT INTO outbox(search, channel, item_id, title, cents, url{extra})
            SELECT search, channel, item_id, title, cents, url{extra} FROM rejected WHERE id=?""",
            (failure_id,))
        if not cursor.rowcount:
            raise ValueError("Échec introuvable")
        db.execute("DELETE FROM rejected WHERE id=?", (failure_id,))


def resume(db: sqlite3.Connection, channel: str) -> None:
    with db:
        cursor = db.execute("DELETE FROM pauses WHERE channel=? AND until IS NULL", (channel,))
        if not cursor.rowcount:
            raise ValueError("Aucune suspension permanente pour ce webhook")
