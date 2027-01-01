import re
from dataclasses import dataclass

from contracts import Listing


@dataclass
class MaxPrice:
    limit_cents: int

    def accepts(self, item: Listing) -> bool:
        return item.price_cents <= self.limit_cents

    @classmethod
    def from_euros(cls, value: str) -> "MaxPrice":
        if not re.fullmatch(r"[0-9]+(?:[.,][0-9]{1,2})?", value):
            raise ValueError("Prix maximal attendu en euros, par exemple 20 ou 19,99")
        euros, _, cents = value.replace(",", ".").partition(".")
        return cls(int(euros) * 100 + int(cents.ljust(2, "0")))
