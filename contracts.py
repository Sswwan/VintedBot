from dataclasses import dataclass
from typing import Iterable, Protocol


@dataclass(frozen=True)
class Listing:
    id: str
    title: str
    price_cents: int
    url: str | None = None
    brand: str | None = None
    size: str | None = None
    previous_price_cents: int | None = None
    photo_url: str | None = None
    search_name: str | None = None

    @property
    def event_id(self) -> str:
        if self.previous_price_cents is None:
            return self.id
        return f"drop:{self.price_cents}:{self.id}"

    @property
    def price_change(self) -> str | None:
        old = self.previous_price_cents
        if not old or old <= self.price_cents:
            return None
        discount = 100 * (old - self.price_cents) / old
        return (f"{old / 100:.2f} € → {self.price_cents / 100:.2f} € "
                f"(−{discount:.1f} %)").replace(".", ",")


class Source(Protocol):
    def fetch(self) -> Iterable[Listing]: ...


class Rule(Protocol):
    def accepts(self, item: Listing) -> bool: ...


class Notifier(Protocol):
    def send(self, item: Listing) -> None: ...


class TemporarySourceError(RuntimeError):
    """Lecture à retenter après au moins retry_after secondes."""

    def __init__(self, message: str, retry_after: int = 0):
        super().__init__(message)
        self.retry_after = retry_after


class DeliveryError(RuntimeError):
    """Le canal n'a pas confirmé la livraison."""


    def __init__(self, message: str = "Échec de livraison", *, retry_after: float | None = None,
                 invalid: bool = False, suspended: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.invalid = invalid
        self.suspended = suspended


class DiagnosticRule(Rule, Protocol):
    def reasons(self, item: Listing) -> tuple[str, ...]: ...
