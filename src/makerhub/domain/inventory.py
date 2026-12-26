"""Posting order determines stock. Business dates are labels for future reports."""

from dataclasses import dataclass, field
from datetime import date
from uuid import uuid4

from makerhub.domain.assets import identity
from makerhub.domain.catalog import CatalogError

MAX_INT = 2**63 - 1
INCOMING = ("opening", "production", "return")
OUTGOING = ("use", "gift", "damage", "sale")
REASONS = (*INCOMING, *OUTGOING, "adjustment")
STOCK_FILTERS = ("In stock", "Out of stock", "Low stock")


def whole(value: int, name: str, minimum: int = 0) -> int:
    if type(value) is not int or not minimum <= value <= MAX_INT:
        raise CatalogError(f"{name} must be a whole number between {minimum} and {MAX_INT}.")
    return value


def check_balance(balance: int, change: int) -> int:
    if balance + change < 0:
        raise CatalogError(f"Only {balance:,} available at this location. Choose a smaller quantity.")
    return whole(balance + change, "Resulting stock")


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    balance: int


@dataclass(frozen=True)
class Movement:
    product: str
    location: str
    reason: str
    delta: int
    day: date = field(default_factory=date.today)
    note: str = ""
    reference: str = ""
    reversal_of: str | None = None
    operation: str = field(default_factory=lambda: uuid4().hex)

    def validate(self) -> None:
        try:
            for uid in (self.product, self.location, self.operation):
                identity(uid)
            if self.reversal_of is not None:
                identity(self.reversal_of)
        except (ValueError, AttributeError) as exc:
            raise CatalogError("Choose a valid product, location and operation.") from exc
        if type(self.day) is not date:
            raise CatalogError("Choose a valid business date.")
        whole(self.delta, "Change", -MAX_INT)
        if not self.delta:
            raise CatalogError("A movement cannot be zero.")
        if (self.reason not in (*REASONS, "reversal")
                or (self.reason in INCOMING and self.delta < 0)
                or (self.reason in OUTGOING and self.delta > 0)
                or (self.reason == "reversal") != (self.reversal_of is not None)):
            raise CatalogError("Check the movement reason and direction.")
        if self.reason == "adjustment" and not self.note.strip():
            raise CatalogError("Add a reason for the adjustment.")
        if "\x00" in self.note or "\x00" in self.reference:
            raise CatalogError("Remove unsupported null characters.")


@dataclass(frozen=True)
class Entry:
    id: str
    movement: Movement
    posted: int
    reversed: bool
    location_name: str
    production: bool = False
    sale: bool = False

    def correction(self) -> Movement:
        m = self.movement
        if self.sale:
            raise CatalogError("Record a linked return in Sales.")
        if self.production:
            raise CatalogError("Reverse the complete job in Production.")
        if self.reversed or m.reversal_of:
            raise CatalogError("Only an original movement can be reversed once.")
        return Movement(m.product, m.location, "reversal", -m.delta, reversal_of=self.id)


@dataclass(frozen=True)
class Stock:
    locations: tuple[Place, ...]
    default: str
    threshold: int | None
    entries: tuple[Entry, ...]

    @property
    def total(self) -> int:
        return sum(p.balance for p in self.locations)

    @property
    def low(self) -> bool:
        return self.threshold is not None and self.total <= self.threshold
