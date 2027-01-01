from unittest import TestCase

from contracts import Listing
from modules.price import MaxPrice


class PriceTest(TestCase):
    def test_inclusive_limit(self):
        rule = MaxPrice(100)
        self.assertTrue(rule.accepts(Listing("1", "Sac", 100)))
        self.assertFalse(rule.accepts(Listing("2", "Sac", 101)))

    def test_euros(self):
        for value, cents in (("20", 2000), ("19,9", 1990), ("0.29", 29), ("0", 0)):
            self.assertEqual(MaxPrice.from_euros(value).limit_cents, cents)

    def test_invalid_price(self):
        for value in ("", "-1", "1.005", "NaN", "1e2", "20,"):
            with self.assertRaises(ValueError):
                MaxPrice.from_euros(value)
