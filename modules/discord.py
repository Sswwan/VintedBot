"""Notifications par webhook Discord avec confirmation de livraison."""
import json
import re
import math
import time
from email.utils import parsedate_to_datetime
from http.client import HTTPException, HTTPSConnection

from contracts import DeliveryError, Listing


class DiscordError(DeliveryError):
    """Diagnostic sans URL ni jeton."""


def _retry_after(response) -> float:
    header = response.getheader("Retry-After")
    try:
        body = json.loads(response.read())
    except (ValueError, HTTPException, OSError):
        body = {}
    delays = []
    for value in (header, body.get("retry_after") if isinstance(body, dict) else None):
        if type(value) not in (str, int, float):
            continue
        try:
            delay = float(value)
        except (ValueError, OverflowError):
            try:
                delay = parsedate_to_datetime(str(value)).timestamp() - time.time()
            except (TypeError, ValueError, OverflowError, OSError):
                continue
        if math.isfinite(delay) and delay > 0:
            delays.append(delay)
    return max(delays, default=60.0)


class Discord:
    def __init__(self, webhook: str):
        match = re.fullmatch(
            r"https://discord\.com(/api/(?:v[0-9]+/)?webhooks/[0-9]+/[A-Za-z0-9._-]+)",
            webhook.strip(),
        )
        if not match:
            raise DiscordError("DISCORD_WEBHOOK_URL absent ou invalide")
        self.channel = "discord:" + match[1].split("/")[-2]
        self._path = match[1] + "?wait=true"

    def send(self, item: Listing) -> None:
        euros, cents = divmod(item.price_cents, 100)
        embed = {
            "title": item.title[:256],
            "description": item.price_change or f"{euros},{cents:02d} €",
            "color": 0x007782,
        }
        if item.url:
            embed["url"] = item.url
        if item.photo_url:
            embed["image"] = {"url": item.photo_url}
        fields = [{"name": label, "value": value[:256], "inline": True}
                  for label, value in (("Marque", item.brand), ("Taille", item.size)) if value]
        if fields:
            embed["fields"] = fields
        if item.search_name:
            embed["footer"] = {"text": "Recherche · " + item.search_name[:256]}
        body = json.dumps({"embeds": [embed], "allowed_mentions": {"parse": []}})
        connection = HTTPSConnection("discord.com", timeout=10)
        try:
            connection.request("POST", self._path, body, {
                "Content-Type": "application/json",
                "User-Agent": "DiscordBot (https://github.com/Sswwan/VintedBot, 1.0)",
            })
            response = connection.getresponse()
            if response.status != 200:
                code = response.status
                raise DiscordError(f"Envoi Discord refusé (HTTP {code})",
                                   retry_after=_retry_after(response) if code == 429 else None,
                                   invalid=code in (400, 413, 422),
                                   suspended=code in (401, 403, 404, 410))
            message = json.loads(response.read())
            if not isinstance(message, dict) or not message.get("id"):
                raise DiscordError("Confirmation Discord manquante")
        except (OSError, HTTPException, ValueError):
            raise DiscordError("Envoi Discord non confirmé. Vérifier le salon.") from None
        finally:
            connection.close()
