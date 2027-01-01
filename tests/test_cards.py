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
from modules.vinted import parse_catalog
from test_vinted import page

PHOTO = "https://images1.vinted.net/t/example.webp?s=123"
ITEM = Listing("42", "Veste", 2400, "https://www.vinted.fr/items/42", "Nike", "M",
               3000, PHOTO, "Vestes")


class CardsTest(TestCase):
    @patch("modules.discord.HTTPSConnection")
    def test_embed(self, client):
        conn = client.return_value
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = b'{"id":"ok"}'
        target = Discord("https://discord.com/api/webhooks/123/fake")
        target.send(ITEM)
        card = json.loads(conn.request.call_args.args[2])["embeds"][0]
        self.assertEqual(card["image"]["url"], PHOTO)
        self.assertEqual([f["value"] for f in card["fields"]], ["Nike", "M"])
        self.assertEqual(card["footer"]["text"], "Recherche · Vestes")
        self.assertEqual(card["url"], ITEM.url)
        self.assertEqual(card["description"], ITEM.price_change)
        target.send(Listing("1", "Sac", 1200))
        simple = json.loads(conn.request.call_args.args[2])["embeds"][0]
        self.assertTrue({"image", "fields", "footer"}.isdisjoint(simple))

    def test_photo_fallback(self):
        product = {"id": 42, "title": "Sac", "price": {"amount": "5", "currencyCode": "EUR"},
                   "photos": [{"url": "https://images1.vinted.net.example.org/bad"}]}
        for thumbnail in (None, PHOTO):
            product["thumbnailUrl"] = thumbnail
            item, = parse_catalog(page([{"productItem": product}]))
            self.assertEqual(item.photo_url, thumbnail)

    def test_retry_after_restart(self):
        target = Mock()
        target.send.side_effect = [DeliveryError("400", invalid=True), None]
        with TemporaryDirectory() as d:
            path = Path(d) / "db"
            with closing(sqlite3.connect(path)) as db:
                queue = Outbox(db, "url", "channel", target)
                with db:
                    queue.send(ITEM)
                with self.assertLogs():
                    queue.flush()
            with closing(sqlite3.connect(path)) as db:
                retry(db, 1)
                Outbox(db, "url", "channel", target, search_name="Renommée").flush()
        target.send.assert_called_with(ITEM)
        self.assertEqual(target.send.call_count, 2)

    def test_legacy_queue(self):
        target = Mock()
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("""CREATE TABLE outbox(seq INTEGER PRIMARY KEY, search TEXT, channel TEXT,
                       item_id TEXT, title TEXT, cents INTEGER, url TEXT, previous_cents INTEGER,
                       UNIQUE(search,channel,item_id))""")
            with db:
                db.execute("INSERT INTO outbox VALUES (1,'url','channel','drop:2400:42','Veste',2400,NULL,3000)")
            Outbox(db, "url", "channel", target).flush()
        target.send.assert_called_once_with(Listing("42", "Veste", 2400, previous_price_cents=3000))
