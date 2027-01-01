from contextlib import redirect_stdout
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from contracts import Listing
from modules.vinted import VintedError
from watch import build_rules, main

URL = "https://www.vinted.fr/catalog"
ITEMS = [
    Listing("1", "Veste", 2000, brand="Nike", size="M"),
    Listing("2", "Veste LOT", 2001),
    Listing("3", "Pull", 500, brand="Zara", size="L"),
]


class PreviewTest(TestCase):
    def invoke(self, *args):
        output = StringIO()
        with patch("sys.argv", ["watch.py", "--preview", *args]), redirect_stdout(output):
            main()
        return output.getvalue()

    def test_decisions(self):
        rules = build_rules("20", ["veste"], ["lot"], ["Nike"], ["M"])
        for item, expected in zip(ITEMS, (True, False, False)):
            self.assertEqual(all(rule.accepts(item) for rule in rules), expected)
            for rule in rules:
                self.assertEqual(rule.accepts(item), not rule.reasons(item))

    @patch("watch.VintedSource.fetch", return_value=ITEMS)
    def test_reasons(self, fetch):
        report = self.invoke(URL, "--max-price", "20", "--include", "veste",
                             "--exclude", "lot", "--brand", "nike", "--size", "M")
        self.assertIn("Lecture 3 | Retenues 1 | Rejetées 2", report)
        for text in ("Prix supérieur", "Terme exclu", "Aucun mot-clé", "Marque manquante",
                     "Taille manquante", "Marque non retenue", "Taille non retenue"):
            self.assertIn(text, report)
        fetch.assert_called_once()

    @patch("watch.exclusive")
    @patch("watch.sqlite3.connect")
    @patch("watch.discord_target")
    @patch("watch.Monitor")
    @patch("watch.VintedSource.fetch", side_effect=[ITEMS, []])
    def test_no_side_effects(self, fetch, monitor, discord, connect, lock):
        report = self.invoke("--config", "searches.example.json", "--discord")
        self.assertEqual(fetch.call_count, 2)
        self.assertIn("Vestes", report)
        self.assertIn("Sacs — Lecture 0", report)
        for dependency in (monitor, discord, connect, lock):
            dependency.assert_not_called()

    @patch("watch.VintedSource.fetch", side_effect=[VintedError("403"), ITEMS])
    def test_other_search_still_runs(self, fetch):
        with patch("sys.stderr", StringIO()), self.assertLogs(level="ERROR"), self.assertRaises(SystemExit):
            self.invoke("--config", "searches.example.json")
        self.assertEqual(fetch.call_count, 2)

    @patch("watch.VintedSource.fetch", return_value=ITEMS)
    def test_no_filters(self, fetch):
        self.assertIn("Lecture 3 | Retenues 3 | Rejetées 0", self.invoke(URL))
