"""Lecture de recherches nommées sans accès réseau."""
import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


@dataclass(frozen=True)
class Search:
    name: str
    url: str
    interval: int = 60
    max_price: str | None = None
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    brands: tuple[str, ...] = ()
    sizes: tuple[str, ...] = ()
    price_drops: bool = False
    paused: bool = False


def load_searches(path: Path) -> list[Search]:
    data = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
    if not isinstance(data, list) or not data:
        raise ValueError("Le fichier doit contenir une liste non vide")
    result = []
    names = set()
    for i, row in enumerate(data, 1):
        if not isinstance(row, dict) or row.keys() - Search.__annotations__.keys():
            raise ValueError(f"Recherche {i} invalide ou champ inconnu")
        name, url = row.get("name"), row.get("url")
        if not isinstance(name, str) or not name.strip() or name.strip().casefold() in names:
            raise ValueError(f"Recherche {i} sans nom unique")
        names.add(name.strip().casefold())
        interval = row.get("interval", 60)
        if type(interval) is not int or not 1 <= interval <= 2147483647:
            raise ValueError(f"{name} — intervalle entier positif requis")
        if not isinstance(url, str) or not url or any(c.isspace() for c in url):
            raise ValueError(f"{name} — URL invalide")
        price = row.get("max_price")
        drops = row.get("price_drops", False)
        if not isinstance(drops, bool):
            raise ValueError(f"{name} — price_drops doit être un booléen")
        paused = row.get("paused", False)
        if not isinstance(paused, bool):
            raise ValueError(f"{name} — paused doit être un booléen")
        filters = {"price_drops": drops, "paused": paused}
        for key in ("include", "exclude", "brands", "sizes"):
            values = row.get(key, [])
            if not isinstance(values, list) or any(not isinstance(x, str) or not x.strip() for x in values):
                raise ValueError(f"{name} — {key} doit être une liste de textes non vides")
            filters[key] = tuple(x.strip() for x in values)
        result.append(Search(name.strip(), url, interval, None if price is None else str(price), **filters))
    return result
