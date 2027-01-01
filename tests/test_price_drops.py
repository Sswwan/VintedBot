import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from contracts import DeliveryError, Listing
from modules.discord import Discord
from modules.outbox import Outbox, retry
from watch import main

URL = "https://www.vinted.fr/catalog?search_text=veste"


def item(price, old=None):
    return Listing("42", "Veste", price, previous_price_cents=old)


class PriceDropsTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "db"

    def cycle(self, price, *options):
        with patch("sys.argv", ["watch.py", "--db", str(self.db), "--cycles", "1", *options]), \
                patch("watch.VintedSource.fetch", return_value=[item(price)]):
            main()

    @patch("watch.Console.send")
    def test_limit_restart(self, send):
        for price in (3000, 2400, 2400, 2700, 2400):
            self.cycle(price, URL, "--price-drops", "--max-price", "25")
        send.assert_called_once_with(item(2400, 3000))

    @patch("watch.Console.send")
    def test_opt_in_and_filters(self, send):
        for price in (3000, 2400):
            self.cycle(price, URL)
        self.cycle(2300, URL, "--price-drops")
        self.cycle(2100, URL, "--price-drops", "--exclude", "veste")
        send.assert_not_called()
        self.cycle(2000, URL, "--price-drops")
        send.assert_called_once_with(item(2000, 2100))

    @patch("watch.Console.send")
    def test_multiple(self, send):
        config = self.db.with_suffix(".json")
        config.write_text(json.dumps([dict(name=name, url=URL+name, price_drops=True)
                                      for name in ("A", "B")]))
        for price in (3000, 2400, 2400, 1900):
            self.cycle(price, "--config", str(config))
        self.assertEqual(send.call_count, 2)
        send.assert_called_with(item(1900, 2400))

    def test_queue_and_retry(self):
        target = Mock()
        with closing(sqlite3.connect(self.db)) as db:
            queue = Outbox(db, "url", "channel", target)
            with db:
                queue.send(item(3000))
                queue.send(item(2400, 3000))
                queue.send(item(1900, 2400))
        with closing(sqlite3.connect(self.db)) as db:
            queue = Outbox(db, "url", "channel", target)
            target.send.side_effect = [None, DeliveryError("400", invalid=True), None, None]
            with self.assertLogs():
                queue.flush()
            retry(db, 1)
            queue.flush()
            target.send.assert_called_with(item(2400, 3000))

    @patch("modules.discord.HTTPSConnection")
    def test_message(self, client):
        conn = client.return_value
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = b'{"id":"ok"}'
        Discord("https://discord.com/api/webhooks/123/fake").send(item(2500, 4000))
        self.assertEqual(json.loads(conn.request.call_args.args[2])["embeds"][0]["description"],
                         "40,00 € → 25,00 € (−37,5 %)")
