import sqlite3

from contracts import Listing, Notifier


class Deduplicated:
    """Réserver après filtrage, dans la transaction du moniteur."""

    def __init__(self, db: sqlite3.Connection, channel: str, target: Notifier):
        self.db = db
        self.channel = channel
        self.target = target
        db.execute("""CREATE TABLE IF NOT EXISTS routed (
            channel TEXT, item_id TEXT, PRIMARY KEY(channel, item_id))""")

    def send(self, item: Listing) -> None:
        if self.db.execute("INSERT OR IGNORE INTO routed VALUES (?, ?)",
                           (self.channel, item.event_id)).rowcount:
            self.target.send(item)
