import json
import sqlite3
from argparse import Namespace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import call, patch

from contracts import Listing, TemporarySourceError
from modules.vinted import VintedError
from orchestrator import watch
from watch import run_many

A = "https://www.vinted.fr/catalog?search_text=a"
B = "https://www.vinted.fr/catalog?search_text=b"
LOW = Listing("1", "Sac", 500)
HIGH = Listing("2", "Veste", 2001)


class MultipleTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.args = Namespace(config=root / "config.json", db=root / "db", cycles=1,
                              discord=False, max_price=None, interval=None)
        self.rows = [dict(name="A", url=A, interval=3, max_price="20,00"),
                     dict(name="B", url=B, interval=7)]
        self.save()

    def save(self):
        self.args.config.write_text(json.dumps(self.rows), encoding="utf-8")

    @patch("watch.VintedSource.fetch")
    def test_validate_before_network(self, fetch):
        for change in (dict(url=A+"#fragment"), dict(name="a"), dict(interval=True),
                       dict(max_price=-1), dict(url="https://example.org"), dict(typo=1), dict(sizes=[42]), dict(include="a"), dict(brands=[" "])):
            self.rows[1] = dict(name="B", url=B)
            self.rows[1].update(change)
            self.save()
            with self.assertRaises(ValueError):
                run_many(self.args)
        fetch.assert_not_called()
        self.assertFalse(self.args.db.exists())

    @patch("watch.Console.send")
    @patch("watch.VintedSource.fetch", autospec=True)
    def test_overlap_restart_and_price(self, fetch, send):
        fetch.return_value = []
        run_many(self.args)
        fetch.side_effect = lambda src: [LOW, HIGH] if src.url == A else []
        run_many(self.args)
        send.assert_called_once_with(LOW)
        send.reset_mock()
        fetch.side_effect = lambda src: [LOW, HIGH]
        run_many(self.args)
        run_many(self.args)
        send.assert_called_once_with(HIGH)

    @patch("watch.VintedSource.fetch", autospec=True)
    def test_independent_delays_and_403(self, fetch):
        self.args.cycles = 2
        pauses = {A: [], B: []}
        progress = Event()

        def schedule(monitor, *args, **kwargs):
            kwargs["wait"] = pauses[monitor.key].append
            watch(monitor, *args, **kwargs)

        def read(src):
            if src.url == B:
                progress.set()
                return []
            self.assertTrue(progress.wait(3))
            if not pauses[A]:
                raise TemporarySourceError("429", 60)
            raise VintedError("403")

        fetch.side_effect = read
        with patch("watch.watch", schedule), self.assertLogs(level="WARNING"):
            with self.assertRaisesRegex(ValueError, "arrêtées — A"):
                run_many(self.args)
        self.assertEqual(pauses, {A: [60], B: [7]})

    @patch.dict("os.environ", DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/123/fake")
    @patch("watch.Discord.send")
    @patch("watch.VintedSource.fetch", autospec=True)
    def test_discord_overlap(self, fetch, send):
        import os
        self.args.discord = True
        hook = os.environ["DISCORD_WEBHOOK_URL"]
        for page in ([], [LOW], [LOW]):
            os.environ["DISCORD_WEBHOOK_URL"] = hook
            fetch.return_value = page
            run_many(self.args)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[0].id, LOW.id)
        self.assertIn(send.call_args.args[0].search_name, ("A", "B"))
        with sqlite3.connect(self.args.db) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM seen").fetchone(), (2,))

    @patch("watch.Console.send")
    @patch("watch.VintedSource.fetch", autospec=True)
    def test_filters_per_search(self, fetch, send):
        self.rows[0].update(include=["sac"], exclude=["lot"], brands=["Nike"], sizes=["M"])
        self.rows[1].update(include=["veste"])
        self.save()
        fetch.return_value = []
        run_many(self.args)
        bag = Listing("10", "Sac", 1000, brand="NIKE", size="m")
        fetch.return_value = [LOW, HIGH, bag]
        run_many(self.args)
        self.assertCountEqual(send.call_args_list, [call(bag), call(HIGH)])
