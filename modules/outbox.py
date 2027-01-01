"""File persistante par recherche et destination, avec un seul expéditeur."""
import logging
import sqlite3
import time
from collections import defaultdict
from threading import Lock

# Une seule requête simultanée par destination dans le processus de surveillance.
_locks = defaultdict(Lock)

from contracts import DeliveryError, Listing, Notifier


class Outbox:
    def __init__(self, db: sqlite3.Connection, search: str, channel: str, target: Notifier):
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

    def send(self, item: Listing) -> None:
        # Même transaction que l'identifiant vu. Le moniteur valide les deux.
        self.db.execute("""INSERT INTO outbox(search, channel, item_id, title, cents, url)
            VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(search, channel, item_id) DO NOTHING""",
            (*self.scope, item.id, item.title, item.price_cents, item.url))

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
            row = self.db.execute("""SELECT seq, item_id, title, cents, url FROM outbox
                WHERE search=? AND channel=? ORDER BY seq LIMIT 1""", self.scope).fetchone()
            if row is None:
                with self.db:
                    self.db.execute("DELETE FROM blocked WHERE search=? AND channel=?", self.scope)
                return
            try:
                self.target.send(Listing(*row[1:]))
            except DeliveryError as exc:
                with self.db:
                    if exc.invalid:
                        cursor = self.db.execute("""INSERT INTO rejected
                            (search, channel, item_id, title, cents, url, reason)
                            VALUES (?, ?, ?, ?, ?, ?, ?)""", (*self.scope, *row[1:], str(exc)))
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
    with db:
        cursor = db.execute("""INSERT INTO outbox(search, channel, item_id, title, cents, url)
            SELECT search, channel, item_id, title, cents, url FROM rejected WHERE id=?""",
            (failure_id,))
        if not cursor.rowcount:
            raise ValueError("Échec introuvable")
        db.execute("DELETE FROM rejected WHERE id=?", (failure_id,))


def resume(db: sqlite3.Connection, channel: str) -> None:
    with db:
        cursor = db.execute("DELETE FROM pauses WHERE channel=? AND until IS NULL", (channel,))
        if not cursor.rowcount:
            raise ValueError("Aucune suspension permanente pour ce webhook")
