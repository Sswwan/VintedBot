import json
from argparse import Namespace
from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import Mock, patch

from contracts import Listing
from modules.dashboard import server
from modules.editor import Editor
from watch import manage, validated


class EditorTest(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "searches.json"
        self.editor = Editor(self.file, validated, Mock(), Mock(return_value="Aperçu"))
        self.form = dict(action="save", name="Vestes", interval="60", index="0",
                         url="https://www.vinted.fr/catalog", max_price="25")

    def submit(self, **kw):
        return self.editor.submit({**self.form, "version": self.editor.read()[1], **kw})

    def test_create_preview_pause(self):
        self.assertIn("Aperçu", self.submit(action="test"))
        self.assertFalse(self.file.exists())
        self.editor.apply.assert_not_called()
        self.submit()
        self.submit(toggle="0")
        self.assertTrue(validated(self.file)[0][0].paused)
        self.submit(toggle="0")
        self.assertFalse(validated(self.file)[0][0].paused)

    def test_invalid_and_stale(self):
        version = self.editor.read()[1]
        self.submit()
        before = self.file.read_bytes()
        for bad in (dict(version=version), dict(interval="0"), dict(index="1"),
                    dict(max_price="-1"), dict(url="https://example.org")):
            self.assertIsNotNone(self.submit(**bad))
            self.assertEqual(self.file.read_bytes(), before)
        self.editor.apply.assert_called_once()

    def test_http_protection(self):
        with server(self.file, 0, self.editor) as http:
            Thread(target=http.serve_forever, daemon=True).start()
            try:
                for origin in ("https://example.org", f"http://127.0.0.1:{http.server_port}"):
                    client = HTTPConnection(*http.server_address)
                    client.request("POST", "/gestion", "token=invalid", {"Origin": origin})
                    self.assertEqual(client.getresponse().status, 403)
                    client.close()
            finally:
                http.shutdown()

    @patch("watch.Console.send")
    @patch("watch.VintedSource.fetch")
    def test_live_rename(self, fetch, send):
        old = Listing("1", "Veste", 1000)
        new = Listing("2", "Veste", 1500)
        fetch.side_effect = [[old], [old, new], [old, new]]
        def simulate(db, port, editor):
            self.editor = editor
            self.submit()
            self.submit(name="Autre nom")
            self.submit(toggle="0")
            self.submit(toggle="0")
            self.submit(toggle="0")
        args = Namespace(manage=self.file, db=self.file.with_suffix(".db"),
                         discord=False, cycles=None, port=8765)
        with patch("watch.serve", simulate):
            manage(args)
        send.assert_called_once_with(new)
        self.assertEqual(json.loads(self.file.read_text())[0]["name"], "Autre nom")
