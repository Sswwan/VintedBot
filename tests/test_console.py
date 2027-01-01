from unittest import TestCase
from unittest.mock import patch

from contracts import Listing
from modules.console import Console


class ConsoleTest(TestCase):
    @patch("builtins.print")
    def test_optional_url(self, output):
        Console().send(Listing("42", "Sac", 510))
        output.assert_called_once_with("Sac — 5.10 €")
        url = "https://www.vinted.fr/items/42-sac"
        Console().send(Listing("42", "Sac", 510, url))
        output.assert_called_with(f"Sac — 5.10 € — {url}")
