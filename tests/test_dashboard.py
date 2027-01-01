import sqlite3
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase

from modules.dashboard import render, server, snapshot


class DashboardTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "db"

    def seed(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE status(search,name,state,success,next);
                INSERT INTO status VALUES ('secret-url','<Vestes>','succès',100,200),
                  ('B','Sacs','succès',120,NULL),('C','https://discord.com/api/webhooks/secret','lecture',NULL,NULL);
                CREATE TABLE outbox(search,channel,title);
                INSERT INTO outbox VALUES ('B','secret-channel','secret-title');
                CREATE TABLE blocked(search,channel);
                INSERT INTO blocked VALUES ('B','secret-channel');
                CREATE TABLE pauses(channel,until,reason);
                CREATE TABLE rejected(search,reason);
                INSERT INTO rejected VALUES ('B','secret-reason');
            """)

    def test_missing(self):
        self.assertIn("Aucun relevé", render(self.path).decode())
        self.assertFalse(self.path.exists())

    def test_read_only(self):
        self.seed()
        before = self.path.read_bytes()
        page = render(self.path).decode()
        for value in ("En retard", "File bloquée", "&lt;Vestes&gt;", "1 rejet", "Nom masqué"):
            self.assertIn(value, page)
        self.assertNotIn("secret", page)
        self.assertNotIn("Nom masqué", render(self.path, True).decode())
        self.assertEqual(self.path.read_bytes(), before)

    def test_pause(self):
        self.seed()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO pauses VALUES ('secret-channel',300,'secret')")
        rows = {r["name"]: r for r in snapshot(self.path, 150)}
        self.assertFalse(rows["<Vestes>"]["late"])
        self.assertEqual(rows["Sacs"]["issues"], ["Débit limité"])

    def test_http(self):
        with server(self.path, 0) as http:
            self.assertEqual(http.server_address[0], "127.0.0.1")
            thread = Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                for method, path, headers, code in (
                    ("GET", "/", {}, 200), ("GET", "/incidents", {}, 200),
                    ("GET", "/", {"Host": "invalid.example"}, 403),
                    ("GET", "/webhook.txt", {}, 404), ("POST", "/", {}, 501)
                ):
                    with closing(HTTPConnection(*http.server_address, timeout=3)) as client:
                        client.request(method, path, headers=headers)
                        self.assertEqual(client.getresponse().status, code)
            finally:
                http.shutdown()
                thread.join()
