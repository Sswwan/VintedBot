from dataclasses import dataclass
from typing import Iterable, Protocol


@dataclass(frozen=True)
class Listing:
    id: str
    title: str
    price_cents: int


class Source(Protocol):
    def fetch(self) -> Iterable[Listing]: ...


class Rule(Protocol):
    def accepts(self, item: Listing) -> bool: ...


class Notifier(Protocol):
    def send(self, item: Listing) -> None: ...
