import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from contracts import Listing
from modules.vinted import VintedError, VintedSource, parse_catalog

URL = "https://www.vinted.fr/catalog?search_text=sac&brand_ids[]=1&brand_ids[]=2&page=2"


def page(rows, state="SUCCESS"):
    data = json.dumps({"items": {"items": rows, "uiState": state}}, separators=(",", ":"))
    return "".join(f"<script>self.__next_f.push({json.dumps([1, chunk])})</script>"
                   for chunk in (data[:13], data[13:]))


class VintedTest(TestCase):
    @patch("modules.vinted.build_opener")
    def test_fetch(self, opener):
        product = {"id": 42, "title": 'Sac "été"', "price": {
            "amount": "10.09", "currencyCode": "EUR"}, "totalItemPrice": {"amount": "12"}}
        request = opener.return_value.open
        request.return_value = BytesIO(page([{"productItem": product}]).encode())
        self.assertEqual(VintedSource(URL + "#top", browser=False).fetch(), [Listing("42", 'Sac "été"', 1009)])
        request.assert_called_once_with(URL, timeout=15)

    def test_empty(self):
        self.assertEqual(parse_catalog(page([])), [])

    def test_invalid_page(self):
        for html in ("blocked", page([], "ERROR"), page([{}])):
            with self.assertRaises(VintedError):
                parse_catalog(html)

    def test_url(self):
        for url in ("http://vinted.fr/catalog", "https://vinted.fr.example/catalog",
                    "https://vinted.fr/items/123"):
            with self.assertRaises(ValueError):
                VintedSource(url)

    @patch("modules.vinted.build_opener")
    def test_http_error(self, opener):
        opener.return_value.open.side_effect = HTTPError(URL, 403, "Forbidden", {}, None)
        with self.assertRaisesRegex(VintedError, "403"):
            VintedSource(URL, browser=False).fetch()

    @patch("playwright.sync_api.sync_playwright")
    def test_browser(self, start):
        browser = start.return_value.__enter__.return_value.chromium.launch.return_value
        tab = browser.new_page.return_value
        tab.url = URL
        tab.content.return_value = page([])
        self.assertEqual(VintedSource(URL).fetch(), [])
        tab.goto.assert_called_once_with(URL, wait_until="domcontentloaded", timeout=30000)
        browser.close.assert_called_once()

    @patch("playwright.sync_api.sync_playwright")
    def test_browser_denied(self, start):
        browser = start.return_value.__enter__.return_value.chromium.launch.return_value
        response = browser.new_page.return_value.goto.return_value
        response.ok, response.status = False, 403
        with self.assertRaisesRegex(VintedError, "403"):
            VintedSource(URL).fetch()
        browser.close.assert_called_once()

    def test_listing_url(self):
        product = {"id": 42, "title": "Sac", "price": {"amount": "5", "currencyCode": "EUR"}}
        expected = "https://www.vinted.fr/items/42-sac"
        for value in ("/items/42-sac?referrer=catalog", expected + "#photo"):
            item, = parse_catalog(page([{"productItem": dict(product, url=value)}]))
            self.assertEqual(item.url, expected)

    def test_untrusted_or_unrelated_url(self):
        for value in ("https://example.org/items/42", "/items/420", "https://[", None):
            product = {"id": 42, "title": "Sac", "url": value,
                       "price": {"amount": "5", "currencyCode": "EUR"}}
            item, = parse_catalog(page([{"productItem": product}]))
            self.assertIsNone(item.url)
