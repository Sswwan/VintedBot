"""File persistante par recherche et destination, avec un seul expéditeur."""
import logging
import sqlite3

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

    def send(self, item: Listing) -> None:
        # Même transaction que l'identifiant vu. Le moniteur valide les deux.
        self.db.execute("""INSERT INTO outbox(search, channel, item_id, title, cents, url)
            VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(search, channel, item_id) DO NOTHING""",
            (*self.scope, item.id, item.title, item.price_cents, item.url))

    def flush(self) -> None:
        if self.db.in_transaction:
            raise RuntimeError("Valider les alertes avant l’envoi")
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
                    self.db.execute("INSERT OR IGNORE INTO blocked VALUES (?,?)", self.scope)
                logging.warning("%s — alertes conservées pour le prochain relevé", exc)
                return
            with self.db:
                self.db.execute("DELETE FROM outbox WHERE seq=?", (row[0],))
