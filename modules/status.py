"""Instantanés locaux et verrou de processus libéré par le système."""
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path


@contextmanager
def exclusive(database: Path):
    if str(database) == ":memory:":
        yield
        return
    with closing(sqlite3.connect(str(database.resolve()) + ".lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            raise ValueError("Base déjà surveillée ou verrou inaccessible") from exc
        yield


class Status:
    def __init__(self, db: sqlite3.Connection, search: str, name: str):
        self.db = db
        self.search = search
        self.name = name
        db.execute("""CREATE TABLE IF NOT EXISTS status (
            search TEXT PRIMARY KEY, name TEXT, state TEXT, success REAL, next REAL)""")

    def __call__(self, state: str, delay: int | None = None) -> None:
        now = time.time()
        success = now if state == "succès" else None
        due = None if delay is None else now + delay
        with self.db:
            self.db.execute("""INSERT INTO status VALUES (?,?,?,?,?)
                ON CONFLICT(search) DO UPDATE SET name=excluded.name, state=excluded.state,
                success=coalesce(excluded.success,status.success), next=excluded.next""",
                (self.search, self.name, state, success, due))


def _utc(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat(timespec="seconds") if value else "—"


def report(path: Path) -> None:
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "pauses" in tables:
            for channel, until, reason in db.execute("SELECT channel, until, reason FROM pauses"):
                state = "suspendue" if until is None else "reprise dès " + _utc(until)
                print(f"Destination …{channel[-4:]} | {state} | {reason}")
        if "rejected" in tables:
            for number, item, reason in db.execute("SELECT id, item_id, reason FROM rejected"):
                print(f"Échec #{number} | annonce {item} | {reason}")
        if "status" not in tables:
            print("Aucun relevé enregistré")
            return
        for key, name, state, success, due in db.execute("SELECT * FROM status ORDER BY name"):
            count = 0
            if "outbox" in tables:
                count = db.execute("SELECT count(*) FROM outbox WHERE search=?", (key,)).fetchone()[0]
            blocked = ("blocked" in tables and db.execute(
                "SELECT 1 FROM blocked WHERE search=?", (key,)).fetchone())
            flag = " | FILE BLOQUÉE" if blocked and count else ""
            print(f"{name} | {state} | dernier succès {_utc(success)} | prochaine tentative {_utc(due)} "
                  f"| en attente {count}{flag}")
