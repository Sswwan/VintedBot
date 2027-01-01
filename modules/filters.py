"""Règles indépendantes sur le titre et les attributs du catalogue."""
import re
import unicodedata
from dataclasses import dataclass

from contracts import Listing


def _normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"[^\W_]+", _normalize(text))) + " "


@dataclass(frozen=True)
class Keywords:
    include: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()

    def __post_init__(self):
        if any(not _words(term).strip() for term in self.include + self.exclude):
            raise ValueError("Un mot-clé doit contenir au moins une lettre ou un chiffre")

    def accepts(self, item: Listing) -> bool:
        return not self.reasons(item)

    def reasons(self, item: Listing) -> tuple[str, ...]:
        title = _words(item.title)
        for term in self.exclude:
            if _words(term) in title:
                return (f"Terme exclu « {term} »",)
        if self.include and not any(_words(term) in title for term in self.include):
            return ("Aucun mot-clé demandé",)
        return ()


@dataclass(frozen=True)
class Attributes:
    brands: tuple[str, ...] = ()
    sizes: tuple[str, ...] = ()

    def accepts(self, item: Listing) -> bool:
        return not self.reasons(item)

    def reasons(self, item: Listing) -> tuple[str, ...]:
        errors = []
        for field, value, options in (("Marque", item.brand, self.brands),
                                      ("Taille", item.size, self.sizes)):
            if options and not value:
                errors.append(f"{field} manquante")
            elif options and not any(_normalize(value) == _normalize(x) for x in options):
                errors.append(f"{field} non retenue")
        return tuple(errors)
