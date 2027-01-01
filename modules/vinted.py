"""Lecture d'une page de recherche publique Vinted France."""
import json
import math
import socket
import time
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
import re
import shutil
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, build_opener

from contracts import Listing, TemporarySourceError


class VintedError(RuntimeError):
    """Échec de la requête ou réponse incompatible."""


class TemporaryVintedError(TemporarySourceError, VintedError):
    """Erreur récupérable par une nouvelle lecture."""


def _delay(value: str) -> int:
    value = value.strip()
    try:
        if value.isascii() and value.isdigit():
            return int(value)
        date = parsedate_to_datetime(value)
        return max(0, math.ceil(date.timestamp() - time.time()))
    except (ValueError, TypeError, OverflowError, OSError):
        return 0


def _http_error(status: int, retry_after: str = "") -> VintedError:
    message = f"Vinted a répondu HTTP {status}"
    if status == 403:
        return VintedError(message + " — accès refusé, surveillance suspendue. "
                           "Vérifier l’accès avant de relancer.")
    if status in (408, 429, 500, 502, 503, 504):
        return TemporaryVintedError(message, _delay(retry_after))
    return VintedError(message)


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


def _item_url(value: object, item_id: str) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme or parts.netloc:
        if parts.scheme != "https" or parts.netloc.lower() not in {"www.vinted.fr", "vinted.fr"}:
            return None
    if not re.fullmatch(rf"/items/{item_id}(?:-[\w.%~-]+)?/?", parts.path):
        return None
    return "https://www.vinted.fr" + parts.path


def _attributes(product: dict) -> tuple[str | None, str | None]:
    box = product.get("itemBox")
    label = box.get("accessibilityLabel") if isinstance(box, dict) else None
    if not isinstance(label, str):
        return None, None
    # Retirer le titre libre avant de chercher les libellés de Vinted.
    details = label.removeprefix(product["title"])
    fields = {}
    for key, value in re.findall(r"(?:^|,\s*)(marque|taille|brand|size)\s*:\s*(.*?)(?=,\s+|$)",
                                 details, re.I):
        clean = " ".join(value.split())
        if clean and clean != "$undefined":
            fields[key.casefold()] = clean
    return fields.get("marque") or fields.get("brand"), fields.get("taille") or fields.get("size")


def _photo_url(product: dict) -> str | None:
    photos = product.get("photos")
    candidates = [p.get("url") for p in photos if isinstance(p, dict)] if isinstance(photos, list) else []
    for url in [*candidates, product.get("thumbnailUrl")]:
        if (isinstance(url, str) and len(url) <= 2048
                and re.fullmatch(r"https://images[0-9]*\.vinted\.net/[^\s\\]+", url)):
            return url
    return None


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
    cents = int(euros) * 100 + int(fraction.ljust(2, "0"))
    return Listing(item_id, title, cents, _item_url(product.get("url"), item_id),
                   *_attributes(product), photo_url=_photo_url(product))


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
            raise _http_error(exc.code, (exc.headers or {}).get("Retry-After", "")) from exc
        except (OSError, UnicodeError, IncompleteRead) as exc:
            reason = getattr(exc, "reason", exc)
            if isinstance(reason, (TimeoutError, ConnectionError, socket.gaierror, IncompleteRead)):
                raise TemporaryVintedError("Connexion Vinted interrompue") from exc
            raise VintedError("Impossible de lire la page Vinted") from exc
        return parse_catalog(html)


def _browser_fetch(url: str) -> list[Listing]:
    try:
        from playwright.sync_api import Error, TimeoutError as BrowserTimeout, sync_playwright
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
                    raise _http_error(response.status, response.headers.get("retry-after", ""))
                _validate(page.url)
                return parse_catalog(page.content())
            finally:
                browser.close()
    except BrowserTimeout as exc:
        raise TemporaryVintedError("Délai de chargement dépassé") from exc
    except Error as exc:
        transient = ("CONNECTION_RESET", "CONNECTION_CLOSED", "CONNECTION_REFUSED",
                     "INTERNET_DISCONNECTED", "NAME_NOT_RESOLVED", "TIMED_OUT",
                     "CONNECTION_TIMED_OUT", "NETWORK_CHANGED", "ADDRESS_UNREACHABLE")
        if any(f"net::ERR_{code}" in str(exc) for code in transient):
            raise TemporaryVintedError("Connexion Chromium interrompue") from exc
        raise VintedError(f"Échec de Chromium : {str(exc).splitlines()[0]}") from exc
