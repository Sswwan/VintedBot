from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch

from contracts import Listing, Notifier, Source
from modules.monitor import Monitor
from orchestrator import watch

A = Listing("1", "Sac", 500)
B = Listing("2", "Veste", 900)


class MonitorTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "test.sqlite3"
        self.source = Mock(spec=Source)
        self.output = Mock(spec=Notifier)
        self.monitor = Monitor(self.source, "url", self.db)

    @patch("orchestrator.time.sleep")
    def test_cycles(self, sleep):
        self.source.fetch.side_effect = [[A, A], [B, B, A], [], [A, B]]
        watch(self.monitor, (), self.output, 17, 4)
        self.output.send.assert_called_once_with(B)
        self.assertEqual(sleep.call_args_list, [call(17)] * 3)

    def test_restart_and_separate_search(self):
        self.source.fetch.side_effect = [[], [B], [B], [B]]
        self.assertEqual(list(self.monitor.fetch()), [])
        self.assertEqual(list(Monitor(self.source, "other", self.db).fetch()), [])
        self.assertEqual(list(Monitor(self.source, "url", self.db).fetch()), [B])
        self.assertEqual(list(self.monitor.fetch()), [])

    def test_source_error(self):
        self.source.fetch.side_effect = [OSError(), [A], OSError(), [A, B]]
        for expected in ([], [B]):
            with self.assertRaises(OSError):
                list(self.monitor.fetch())
            self.assertEqual(list(self.monitor.fetch()), expected)

    def test_failed_delivery(self):
        self.source.fetch.side_effect = [[], [A, B], [A, B]]
        self.output.send.side_effect = [None, RuntimeError()]
        with self.assertRaises(RuntimeError):
            watch(self.monitor, (), self.output, cycles=2, interval=1)
        self.assertEqual(list(self.monitor.fetch()), [B])

    def test_invalid_configuration(self):
        for interval, cycles in [(0, None), (1, -1)]:
            with self.assertRaises(ValueError):
                watch(self.monitor, (), self.output, interval, cycles)
        self.source.fetch.assert_not_called()
