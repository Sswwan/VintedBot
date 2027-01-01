"""Lecture d'une page de recherche publique Vinted France."""
import json
import re
import shutil
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener

from contracts import Listing


class VintedError(RuntimeError):
    """Échec de la requête ou réponse incompatible."""


def _validate(url: str) -> str:
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.netloc.lower() not in {"www.vinted.fr", "vinted.fr"}
            or not re.fullmatch(r"/catalog(?:/[^/?#]+)*/?", parts.path)):
        raise ValueError("URL attendue : https://www.vinted.fr/catalog?search_text=...")
    return urlunsplit(parts._replace(fragment=""))


class _Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        try:
            target = _validate(newurl)
        except ValueError as exc:
            raise VintedError("Redirection hors du catalogue Vinted") from exc
        return super().redirect_request(req, fp, code, msg, headers, target)


def _listing(product: dict) -> Listing:
    price = product["price"]
    amount = str(price["amount"])
    if price["currencyCode"] != "EUR" or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", amount):
        raise VintedError("Prix en euros invalide ou devise non prise en charge")
    euros, _, fraction = amount.partition(".")
    title = product["title"]
    item_id = str(product["id"])
    if not item_id.isdecimal() or not isinstance(title, str) or not title.strip():
        raise VintedError("Identifiant ou titre invalide")
    return Listing(item_id, title, int(euros) * 100 + int(fraction.ljust(2, "0")))


def parse_catalog(html: str) -> list[Listing]:
    # Next.js répartit le même document JSON sur plusieurs scripts.
    chunks = re.findall(r'self\.__next_f\.push\((\[1,.*?\])\)</script>', html, re.S)
    try:
        payload = "".join(json.loads(chunk)[1] for chunk in chunks)
        match = re.search(r'"items":(?=\{"items":\[)', payload)
        if not match:
            raise VintedError("Catalogue introuvable. Accès bloqué ou format modifié.")
        catalog, _ = json.JSONDecoder().raw_decode(payload, match.end())
        if catalog["uiState"] != "SUCCESS":
            raise VintedError("Recherche Vinted en échec")
        return [_listing(row["productItem"]) for row in catalog["items"]]
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise VintedError("Données du catalogue illisibles") from exc


class VintedSource:
    def __init__(self, url: str, *, browser: bool = True):
        self.browser = browser
        self.url = _validate(url)

    def fetch(self) -> list[Listing]:
        if self.browser:
            return _browser_fetch(self.url)
        try:
            with build_opener(_Redirects()).open(self.url, timeout=15) as response:
                html = response.read().decode("utf-8")
        except HTTPError as exc:
            exc.close()
            raise VintedError(f"Vinted a répondu HTTP {exc.code}") from exc
        except (OSError, UnicodeError) as exc:
            raise VintedError("Impossible de lire la page Vinted") from exc
        return parse_catalog(html)


def _browser_fetch(url: str) -> list[Listing]:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as exc:
        raise VintedError("Installer Playwright et Chromium (voir README)") from exc

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
            try:
                page = browser.new_page(locale="fr-FR")
                response = page.goto(url, wait_until="domcontentloaded", timeout=30000)
                if response is None:
                    raise VintedError("Aucune réponse du catalogue")
                if not response.ok:
                    raise VintedError(f"Vinted a répondu HTTP {response.status}")
                _validate(page.url)
                return parse_catalog(page.content())
            finally:
                browser.close()
    except Error as exc:
        raise VintedError(f"Échec de Chromium : {str(exc).splitlines()[0]}") from exc
