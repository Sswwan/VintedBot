import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch

from contracts import DeliveryError, Listing, Notifier, Source
from modules.monitor import Monitor
from modules.outbox import Outbox
from orchestrator import run_once, watch

A = Listing("1", "Sac", 510, "https://www.vinted.fr/items/1-sac")
B = Listing("2", "Veste", 900)


class OutboxTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite3"
        self.source = Mock(spec=Source)
        self.target = Mock(spec=Notifier)

    def cycle(self, items, channel="discord:1", search="url"):
        self.source.fetch.return_value = items
        with closing(sqlite3.connect(self.path)) as db:
            queue = Outbox(db, search, channel, self.target)
            watch(Monitor(self.source, search, db), (), queue, cycles=1, flush=queue.flush)

    def test_restart_after_partial_delivery(self):
        self.cycle([])
        self.target.send.side_effect = [None, DeliveryError("offline")]
        with self.assertLogs(level="WARNING"):
            self.cycle([A, B, B])
        self.assertEqual(self.target.send.call_args_list, [call(A), call(B)])
        self.target.send.side_effect = None
        self.target.reset_mock()
        self.cycle([], channel="discord:2")
        self.cycle([], search="other")
        self.target.send.assert_not_called()
        self.cycle([])
        self.cycle([A, B])
        self.target.send.assert_called_once_with(B)

    @patch("orchestrator.time.sleep")
    def test_continue_during_outage(self, sleep):
        self.source.fetch.side_effect = [[], [A], [B], []]
        self.target.send.side_effect = [DeliveryError(), DeliveryError(), None, None]
        with closing(sqlite3.connect(self.path)) as db, self.assertLogs(level="WARNING"):
            queue = Outbox(db, "url", "channel", self.target)
            watch(Monitor(self.source, "url", db), (), queue, cycles=4, flush=queue.flush)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM outbox").fetchone(), (0,))
        self.assertEqual(self.target.send.call_args_list, [call(A), call(A), call(A), call(B)])

    def test_atomic_rollback(self):
        self.cycle([])
        self.source.fetch.return_value = [A]
        with closing(sqlite3.connect(self.path)) as db:
            queue = Outbox(db, "url", "discord:1", self.target)
            db.execute("""CREATE TRIGGER fail AFTER INSERT ON outbox
                          BEGIN SELECT RAISE(ABORT, 'failure'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                run_once(Monitor(self.source, "url", db), (), queue)
            for table in ("seen", "outbox"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone(), (0,))
