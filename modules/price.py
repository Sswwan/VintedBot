from dataclasses import dataclass

from contracts import Listing


@dataclass
class MaxPrice:
    limit_cents: int

    def accepts(self, item: Listing) -> bool:
        return item.price_cents <= self.limit_cents
