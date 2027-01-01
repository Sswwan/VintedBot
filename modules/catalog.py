from dataclasses import dataclass

from contracts import Listing


@dataclass
class Catalog:
    items: tuple[Listing, ...]

    def fetch(self) -> tuple[Listing, ...]:
        return self.items
