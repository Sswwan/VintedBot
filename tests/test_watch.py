from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch, call

from contracts import Listing
from watch import main

ITEMS = [Listing("1", "Sac", 2000), Listing("2", "Veste", 2001)]


class WatchTest(TestCase):
    def run_watch(self, *options):
        args = ["watch.py", "https://www.vinted.fr/catalog", "--cycles", "2",
                "--db", ":memory:", *options]
        with patch("sys.argv", args), patch("orchestrator.time.sleep"), \
                patch("watch.VintedSource.fetch", side_effect=[[], ITEMS]):
            main()

    @patch("watch.Console.send")
    def test_limit(self, send):
        self.run_watch("--max-price", "20")
        send.assert_called_once_with(ITEMS[0])

    @patch("watch.Console.send")
    def test_no_limit(self, send):
        self.run_watch()
        self.assertEqual(send.call_args_list, [call(item) for item in ITEMS])

    @patch.dict("os.environ", DISCORD_WEBHOOK_URL="https://discord.com/api/webhooks/123/fake")
    @patch("watch.Discord.send")
    def test_discord(self, send):
        self.run_watch("--discord", "--max-price", "20,00")
        send.assert_called_once_with(replace(ITEMS[0], search_name="Recherche unique"))
