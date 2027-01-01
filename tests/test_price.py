from unittest import TestCase

from contracts import Listing
from modules.price import MaxPrice


class PriceTest(TestCase):
    def test_inclusive_limit(self):
        rule = MaxPrice(100)
        self.assertTrue(rule.accepts(Listing("1", "Sac", 100)))
        self.assertFalse(rule.accepts(Listing("2", "Sac", 101)))
