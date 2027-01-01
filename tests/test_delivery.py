import sqlite3
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from contracts import Listing
from modules.discord import Discord
from modules.outbox import Outbox, resume
from watch import main

HOOK = "https://discord.com/api/webhooks/123456/fake_secret"


class DeliveryTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "db"
        client = patch("modules.discord.HTTPSConnection")
        self.addCleanup(client.stop)
        self.connection = client.start().return_value
        self.response = self.connection.getresponse.return_value
        self.response.getheader.return_value = None
        self.response.read.return_value = b'{"id":"123"}'
        self.target = Discord(HOOK)
        self.queue = self.open_queue("A")

    def open_queue(self, name):
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        return Outbox(db, name, self.target.channel, self.target)

    def enqueue(self, queue, *ids):
        with queue.db:
            for i in ids:
                queue.send(Listing(i, "Veste", 900))

    def command(self, *args):
        output = StringIO()
        with patch("sys.argv", ["watch.py", "--db", str(self.path), *args]), redirect_stdout(output):
            main()
        return output.getvalue()

    @patch("modules.outbox.time.time", return_value=100)
    def test_limit_shared_after_restart(self, clock):
        self.enqueue(self.queue, "1")
        self.response.status = 429
        self.response.getheader.return_value = "2"
        self.response.read.return_value = b'{"retry_after": 3.5}'
        with self.assertLogs():
            self.queue.flush()
        self.queue.db.close()
        other = self.open_queue("B")
        self.enqueue(other, "2")
        clock.return_value = 103.49
        other.flush()
        self.assertEqual(self.connection.request.call_count, 1)
        with self.assertRaises(ValueError):
            resume(other.db, self.target.channel)
        clock.return_value = 103.5
        self.response.read.return_value = b'{"id":"456"}'
        self.response.status = 200
        other.flush()
        self.open_queue("A").flush()
        self.assertEqual(self.connection.request.call_count, 3)
        self.assertEqual(other.db.execute("SELECT COUNT(*) FROM outbox").fetchone(), (0,))

    def test_invalid_isolated_then_selected_retry(self):
        self.enqueue(self.queue, "1", "2", "3")
        self.response.status = 400
        def respond():
            if self.connection.request.call_count == 3:
                self.response.status = 200
            return self.response
        self.connection.getresponse.side_effect = respond
        with self.assertLogs():
            self.queue.flush()
        self.assertEqual(self.connection.request.call_count, 3)
        self.assertIn("Échec #2", self.command("--status"))
        self.command("--retry", "2")
        self.assertEqual(self.connection.request.call_count, 3)
        self.queue.flush()
        self.assertEqual(self.connection.request.call_count, 4)
        report = self.command("--status")
        self.assertIn("Échec #1", report)
        self.assertNotIn("Échec #2", report)

    def test_revoked(self):
        self.enqueue(self.queue, "1")
        self.response.status = 404
        with self.assertLogs() as logs:
            self.queue.flush()
        self.open_queue("A").flush()
        self.connection.request.assert_called_once()
        report = self.command("--status")
        self.assertIn("suspendue", report)
        self.assertNotIn("fake_secret", report + str(logs.output))
        with patch.dict("os.environ", DISCORD_WEBHOOK_URL=HOOK):
            self.command("--resume-discord")
        self.response.status = 200
        self.queue.flush()
        self.assertEqual(self.connection.request.call_count, 2)
