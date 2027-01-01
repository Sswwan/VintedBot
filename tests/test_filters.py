from unittest import TestCase
from unittest.mock import patch

from contracts import Listing
from modules.filters import Attributes, Keywords
from modules.vinted import parse_catalog
from test_vinted import page
from watch import main


class FiltersTest(TestCase):
    def test_keywords(self):
        item = Listing("1", "NIKE Air-Max enfant", 500)
        self.assertTrue(Keywords(("adidas", "air max")).accepts(item))
        self.assertFalse(Keywords(("air",), ("ENFANT",)).accepts(item))
        self.assertFalse(Keywords(("nike",), ("Nike",)).accepts(item))
        self.assertFalse(Keywords(("air",)).accepts(Listing("2", "Paire", 400)))
        self.assertTrue(Keywords().accepts(item))

    def test_attributes(self):
        item = Listing("1", "Nike XL", 200)
        self.assertTrue(Attributes().accepts(item))
        self.assertFalse(Attributes(("nike",)).accepts(item))
        self.assertFalse(Attributes(sizes=("XL",)).accepts(item))
        known = Listing("2", "Veste", 500, brand="The North Face", size="XL")
        self.assertTrue(Attributes(("the north face",), ("S", "xl")).accepts(known))
        self.assertFalse(Attributes(sizes=("L",)).accepts(known))

    def test_catalog(self):
        product = {"title": "Sac, marque: Fake", "id": 42,
                   "price": {"amount": "5", "currencyCode": "EUR"}}
        for label, expected in [
            ("Sac, marque: Fake, état: Bon état, taille: EU\xa032, 5 €", (None, "EU 32")),
            ("Sac, marque: Fake, marque: Nike, état: Bon état, taille: M, 5 €", ("Nike", "M")),
            (None, (None, None)),
        ]:
            product["itemBox"] = {"accessibilityLabel": label}
            item, = parse_catalog(page([{"productItem": product}]))
            self.assertEqual((item.brand, item.size), expected)

    @patch("watch.Console.send")
    def test_combined(self, send):
        items = [Listing(str(i), title, price, brand="Nike", size=size)
                 for i, (title, price, size) in enumerate([
                     ("Veste", 2000, "L"), ("Veste", 2001, "L"),
                     ("Veste lot", 100, "L"), ("Veste", 500, "XL")])]
        args = ["watch.py", "https://www.vinted.fr/catalog", "--cycles", "2",
                "--db", ":memory:", "--max-price", "20", "--include", "veste",
                "--exclude", "lot", "--brand", "nike", "--size", "L"]
        with patch("sys.argv", args), patch("orchestrator.time.sleep"), \
                patch("watch.VintedSource.fetch", side_effect=[[], items]):
            main()
        send.assert_called_once_with(items[0])
