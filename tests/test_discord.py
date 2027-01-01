import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from contracts import Listing, Source
from modules.discord import Discord, DiscordError
from modules.monitor import Monitor
from orchestrator import run_once

HOOK = "https://discord.com/api/webhooks/123/fake_token"
ITEM = Listing("42", "Sac @everyone", 509, "https://www.vinted.fr/items/42-sac")


class DiscordTest(TestCase):
    def setUp(self):
        client = patch("modules.discord.HTTPSConnection")
        self.conn = client.start().return_value
        self.addCleanup(client.stop)
        self.response = self.conn.getresponse.return_value
        self.response.status = 200
        self.response.read.return_value = b'{"id":"123"}'

    def test_once_after_baseline(self):
        source = Mock(spec=Source)
        source.fetch.side_effect = [[], [ITEM], [ITEM], [ITEM]]
        with TemporaryDirectory() as d:
            monitor = Monitor(source, "url", Path(d) / "db")
            for _ in range(4):
                run_once(monitor, (), Discord(HOOK))
        self.conn.request.assert_called_once()
        method, path, body, headers = self.conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/api/webhooks/123/fake_token?wait=true"))
        payload = json.loads(body)
        self.assertEqual(payload["allowed_mentions"]["parse"], [])
        embed, = payload["embeds"]
        self.assertEqual((embed["title"], embed["description"], embed["url"]),
                         (ITEM.title, "5,09 €", ITEM.url))

    def test_no_url(self):
        Discord(HOOK).send(Listing("1", "Sac", 100))
        self.assertNotIn("url", json.loads(self.conn.request.call_args.args[2])["embeds"][0])

    def test_invalid_hook(self):
        for value in ("", HOOK.replace("discord.com", "discord.com.example"), HOOK + "?x=1"):
            with self.assertRaises(DiscordError) as error:
                Discord(value)
            self.assertNotIn("fake_token", str(error.exception))

    def test_failed_confirmation(self):
        for status in (200, 302, 429, 500):
            self.response.status = status
            self.response.read.return_value = b'{}'
            with self.assertRaises(DiscordError):
                Discord(HOOK).send(ITEM)

    def test_redact_transport_error(self):
        self.conn.request.side_effect = TimeoutError(HOOK)
        with self.assertRaises(DiscordError) as error:
            Discord(HOOK).send(ITEM)
        self.assertNotIn("fake_token", str(error.exception))
        self.conn.close.assert_called_once()
