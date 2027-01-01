import sqlite3
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from contracts import DeliveryError, Listing, TemporarySourceError
from modules.outbox import Outbox
from modules.status import Status, exclusive, report
from orchestrator import watch


class StatusTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "state.sqlite3"
        self.db = sqlite3.connect(self.path)
        self.addCleanup(self.db.close)
        self.status = Status(self.db, "private-url", "Vestes")

    def snapshot(self):
        output = StringIO()
        with redirect_stdout(output):
            report(self.path)
        return output.getvalue()

    def test_exclusive(self):
        with exclusive(self.path):
            with self.assertRaises(ValueError), exclusive(self.path):
                self.fail()
        with exclusive(self.path):
            self.snapshot()

    @patch("modules.status.time.time", return_value=1000)
    def test_retry_and_stop(self, clock):
        source = Mock()
        source.fetch.side_effect = [[], TemporarySourceError("429", 80), RuntimeError()]
        seen = []
        with self.assertLogs(), self.assertRaises(RuntimeError):
            watch(source, (), Mock(), 10, wait=lambda _: seen.append(self.snapshot()),
                  status=self.status)
        self.assertIn("00:16:50", seen[0])
        self.assertIn("00:18:00", seen[1])
        self.assertIn("suspendue", self.snapshot())
        self.assertIn("00:16:40", self.snapshot())
        self.assertNotIn("private-url", self.snapshot())

    def test_blocked_and_restored(self):
        self.status("succès", 30)
        target = Mock()
        target.send.side_effect = [DeliveryError("offline"), None]
        queue = Outbox(self.db, "private-url", "channel", target)
        with self.db:
            queue.send(Listing("42", "Sac", 510))
        with self.assertLogs():
            queue.flush()
        self.assertIn("en attente 1 | FILE BLOQUÉE", self.snapshot())
        queue.flush()
        self.assertIn("en attente 0", self.snapshot())
        self.assertNotIn("BLOQUÉE", self.snapshot())
