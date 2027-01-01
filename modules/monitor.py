"""Source incrémentale. Consommer entièrement chaque relevé avant le suivant."""
import logging
from dataclasses import replace
import sqlite3
from contextlib import closing, nullcontext
from pathlib import Path
from typing import Iterator

from contracts import Listing, Source


class Monitor:
    def __init__(self, source: Source, key: str, database: Path | sqlite3.Connection,
                 *, price_drops: bool = False):
        self.source = source
        self.key = key
        self.database = database
        self.price_drops = price_drops

    def fetch(self) -> Iterator[Listing]:
        # Terminer la lecture réseau avant de modifier l'historique.
        items = list(self.source.fetch())
        connection = (nullcontext(self.database) if isinstance(self.database, sqlite3.Connection)
                      else closing(sqlite3.connect(self.database)))
        with connection as db:
            db.execute("CREATE TABLE IF NOT EXISTS searches (name TEXT PRIMARY KEY)")
            db.execute("CREATE TABLE IF NOT EXISTS seen (name TEXT, id TEXT, PRIMARY KEY(name,id))")
            if self.price_drops:
                db.execute("""CREATE TABLE IF NOT EXISTS lowest_prices (
                    search TEXT, item TEXT, cents INTEGER NOT NULL, PRIMARY KEY(search,item))""")
                # Une seule observation par annonce dans le même relevé.
                items = list({item.id: item for item in items}.values())
            with db:
                initial = db.execute("INSERT OR IGNORE INTO searches VALUES (?)",
                                     (self.key,)).rowcount == 1
                if initial:
                    db.executemany("INSERT OR IGNORE INTO seen VALUES (?,?)",
                                   ((self.key, item.id) for item in items))
                    if self.price_drops:
                        db.executemany("INSERT INTO lowest_prices VALUES (?,?,?)",
                                       ((self.key, item.id, item.price_cents) for item in items))
            count = 0
            if not initial:
                for item in items:
                    # Valider après traitement pour pouvoir reprendre après un échec.
                    with db:
                        fresh = db.execute("INSERT OR IGNORE INTO seen VALUES (?,?)",
                                           (self.key, item.id)).rowcount
                        if self.price_drops:
                            previous = db.execute(
                                "SELECT cents FROM lowest_prices WHERE search=? AND item=?",
                                (self.key, item.id)).fetchone()
                            if previous is None or item.price_cents < previous[0]:
                                db.execute("INSERT OR REPLACE INTO lowest_prices VALUES (?,?,?)",
                                           (self.key, item.id, item.price_cents))
                                if previous is not None:
                                    item = replace(item, previous_price_cents=previous[0])
                        if fresh or item.previous_price_cents is not None:
                            yield item
                            count += 1
            logging.info("%s : %d annonces lues, %d nouveautés ou baisses",
                         "Référence" if initial else "Relevé", len(items), count)
