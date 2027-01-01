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
