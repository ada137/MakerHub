"""An immutable sale and its partial refunds. Money is in integer minor units."""

from dataclasses import dataclass, field, replace
from datetime import date
from uuid import uuid4

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Currency
from makerhub.domain.inventory import whole
from makerhub.domain.production import check_day, check_text, operation_id


def _validate(day: date, ref: str, note: str, token: str) -> None:
    check_day(day)
    check_text(ref)
    check_text(note)
    operation_id(token)


@dataclass(frozen=True)
class SaleLine:
    product: str
    location: str
    quantity: int
    unit_price: int
    discount: int = 0

    @property
    def revenue(self) -> int:
        return self.quantity * self.unit_price - self.discount

    def validate(self) -> None:
        operation_id(self.product)
        operation_id(self.location)
        whole(self.quantity, "Quantity", 1)
        whole(self.unit_price, "Unit price")
        whole(self.discount, "Line discount")
        whole(self.quantity * self.unit_price, "Line total")
        if self.revenue < 0:
            raise CatalogError("The discount cannot exceed the price of this line.")


@dataclass(frozen=True)
class Sale:
    lines: tuple[SaleLine, ...]
    day: date = field(default_factory=date.today)
    reference: str = ""
    note: str = ""
    operation: str = field(default_factory=lambda: uuid4().hex)

    def validate(self) -> None:
        _validate(self.day, self.reference, self.note, self.operation)
        if not self.lines:
            raise CatalogError("Add at least one product to the sale.")
        for line in self.lines:
            line.validate()
        whole(sum(x.revenue for x in self.lines), "Sale total")


@dataclass(frozen=True)
class Sold:
    line: SaleLine
    name: str
    number: int
    place: str
    source: str
    unit_cost: int | None

    @property
    def display_id(self) -> str:
        return f"MH-{self.number:06d}"

    def cost(self, quantity: int) -> int | None:
        if not quantity:
            return 0
        if self.unit_cost is None:
            return None
        return whole(self.unit_cost * quantity, "Line cost")

    def entitlement(self, quantity: int) -> int:
        """Round cumulative entitlement half up. Never round a unit refund first."""
        total = self.line.quantity
        return (2 * self.line.revenue * quantity + total) // (2 * total)


@dataclass(frozen=True)
class ReturnLine:
    number: int  # 1-based position on the original sale
    quantity: int


@dataclass(frozen=True)
class Return:
    sale: str
    lines: tuple[ReturnLine, ...]
    day: date = field(default_factory=date.today)
    reference: str = ""
    note: str = ""
    operation: str = field(default_factory=lambda: uuid4().hex)

    def validate(self) -> None:
        _validate(self.day, self.reference, self.note, self.operation)
        operation_id(self.sale)
        if not self.lines:
            raise CatalogError("Enter a quantity to return.")
        for item in self.lines:
            whole(item.number, "Line number", 1)
            whole(item.quantity, "Return quantity", 1)
        if len({item.number for item in self.lines}) != len(self.lines):
            raise CatalogError("Choose each original sale line only once.")


@dataclass(frozen=True)
class Totals:
    revenue: int
    cost: int | None

    @property
    def margin(self) -> int | None:
        return self.revenue - self.cost if self.cost is not None else None


@dataclass(frozen=True)
class Refund:
    request: Return
    amounts: tuple[int, ...]
    totals: Totals


def _totals(revenue: int, costs: list[int | None]) -> Totals:
    known = whole(sum(c for c in costs if c is not None), "Cost total")
    return Totals(whole(revenue, "Revenue"), None if None in costs else known)


@dataclass(frozen=True)
class Receipt:
    sale: Sale
    currency: Currency
    items: tuple[Sold, ...]
    returns: tuple[Refund, ...] = ()

    @property
    def id(self) -> str:
        return self.sale.operation

    @property
    def original(self) -> Totals:
        return _totals(sum(i.line.revenue for i in self.items), [i.cost(i.line.quantity) for i in self.items])

    @property
    def remaining(self) -> tuple[int, ...]:
        result = [i.line.quantity for i in self.items]
        for credit in self.returns:
            for part in credit.request.lines:
                result[part.number - 1] -= part.quantity
        return tuple(result)

    @property
    def net(self) -> Totals:
        revenue = self.original.revenue - sum(r.totals.revenue for r in self.returns)
        return _totals(revenue, [i.cost(q) for i, q in zip(self.items, self.remaining, strict=True)])

    @property
    def state(self) -> str:
        if not self.returns:
            return "Sold"
        return "Partial return" if any(self.remaining) else "Returned"

    def refund(self, request: Return) -> Refund:
        request.validate()
        if request.sale != self.id:
            raise CatalogError("Choose the original sale.")
        amounts, costs = [], []
        remaining = self.remaining
        for line in request.lines:
            n = line.number - 1
            if n >= len(self.items) or line.quantity > remaining[n]:
                raise CatalogError("Return only the remaining quantity on each line.")
            sold = self.items[n]
            already = sold.line.quantity - remaining[n]
            amounts.append(sold.entitlement(already + line.quantity) - sold.entitlement(already))
            costs.append(sold.cost(line.quantity))
        return Refund(request, tuple(amounts), _totals(sum(amounts), costs))

    def validate_totals(self) -> None:
        # Reconcile the remaining revenue independently of the stored refund amounts.
        due = sum(i.line.revenue - i.entitlement(i.line.quantity - left)
                  for i, left in zip(self.items, self.remaining, strict=True))
        if due != self.net.revenue:
            raise CatalogError("Return amounts do not match the outstanding sale.")

    def with_refund(self, credit: Refund) -> Receipt:
        return replace(self, returns=(*self.returns, credit))

    def reverse(self, *, day: date | None = None, reference: str = "", note: str = "") -> Return:
        lines = tuple(ReturnLine(n, q) for n, q in enumerate(self.remaining, 1) if q)
        if not lines:
            raise CatalogError("This sale has already been fully returned.")
        return Return(self.id, lines, day or date.today(), reference, note)


@dataclass(frozen=True)
class Change:
    name: str
    place: str
    before: int
    after: int


@dataclass(frozen=True)
class Review:
    receipt: Receipt
    changes: tuple[Change, ...]
    refund: Refund | None = None
