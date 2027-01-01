from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, call, patch
from urllib.error import HTTPError, URLError

from playwright.sync_api import TimeoutError as BrowserTimeout

from contracts import Listing, Notifier, Source, TemporarySourceError
from modules.monitor import Monitor
from modules.vinted import VintedError, VintedSource
from orchestrator import watch

URL = "https://www.vinted.fr/catalog"


@patch("orchestrator.time.sleep")
class RecoveryTest(TestCase):
    def test_resume_once(self, sleep):
        source, out = Mock(spec=Source), Mock(spec=Notifier)
        old, new = Listing("1", "Sac", 400), Listing("2", "Veste", 500)
        timeout = TemporarySourceError("timeout")
        source.fetch.side_effect = [[old], timeout, timeout, [old, new, new], timeout, [new]]
        with TemporaryDirectory() as d, self.assertLogs(level="WARNING"):
            watch(Monitor(source, URL, Path(d) / "db"), (), out, 3, 3)
        out.send.assert_called_once_with(new)
        self.assertEqual(sleep.call_args_list, [call(i) for i in (3, 3, 6, 3, 3)])

    @patch("modules.vinted.build_opener")
    def test_network_and_http(self, opener, sleep):
        request = opener.return_value.open
        request.side_effect = [URLError(TimeoutError()),
                               HTTPError(URL, 429, "", {"Retry-After": "600"}, None),
                               HTTPError(URL, 403, "", {}, None)]
        with self.assertLogs(level="WARNING"), self.assertRaisesRegex(VintedError, "403.*suspendue"):
            watch(VintedSource(URL, browser=False), (), Mock(), 10, 1)
        self.assertEqual(sleep.call_args_list, [call(10), call(600)])
        self.assertEqual(request.call_count, 3)

    @patch("playwright.sync_api.sync_playwright")
    @patch("modules.vinted.time.time", return_value=0)
    def test_browser_retry_date(self, clock, start, sleep):
        page = start.return_value.__enter__.return_value.chromium.launch.return_value.new_page.return_value
        response = Mock(ok=False, status=429, headers={"retry-after": "Thu, 01 Jan 1970 00:01:00 GMT"})
        page.goto.side_effect = [BrowserTimeout("timeout"), response, Mock(ok=False, status=403, headers={})]
        with self.assertLogs(level="WARNING"), self.assertRaisesRegex(VintedError, "403"):
            watch(VintedSource(URL), (), Mock(), 5, 1)
        self.assertEqual(sleep.call_args_list, [call(5), call(60)])

    def test_backoff_limit(self, sleep):
        source = Mock(spec=Source)
        source.fetch.side_effect = [TemporarySourceError("timeout")] * 5 + [[]]
        with self.assertLogs(level="WARNING"):
            watch(source, (), Mock(), 60, 1)
        self.assertEqual(sleep.call_args_list, [call(i) for i in (60, 120, 240, 300, 300)])
