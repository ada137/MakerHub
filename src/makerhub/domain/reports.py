"""Read-only report values. Sum signed integers before converting units for display."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Currency
from makerhub.domain.production import display_amount

type Cell = str | int | Decimal | date | None
type Row = tuple[Cell, ...]
type Metric = tuple[str, str]


class Kind(StrEnum):
    SALES = "Sales and margins"
    PRODUCTION = "Production"
    USE = "Material use"
    STOCK = "Stock on hand"
    STOCK_LOG = "Stock movements"
    MATERIALS = "Material stock"
    MATERIAL_LOG = "Material movements"

    @property
    def current(self) -> bool:
        return self in (Kind.STOCK, Kind.MATERIALS)


@dataclass(frozen=True)
class Request:
    kind: Kind
    start: date | None = None
    end: date | None = None
    daily: bool = False

    def validate(self) -> None:
        if not isinstance(self.kind, Kind):
            raise CatalogError("Choose a report.")
        if self.kind.current and (self.start or self.end or self.daily):
            raise CatalogError("Stock on hand is current. Choose movements for a date range.")
        if any(value is not None and type(value) is not date for value in (self.start, self.end)):
            raise CatalogError("Choose valid business dates.")
        if self.start and self.end and self.start > self.end:
            raise CatalogError("The start date must be on or before the end date.")


@dataclass(frozen=True)
class Table:
    headers: tuple[str, ...]
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Dashboard:
    counts: tuple[Metric, ...]
    low: Table
    recent: Table


@dataclass(frozen=True)
class Report:
    request: Request
    table: Table
    metrics: tuple[Metric, ...]
    currency: Currency
    missing: int = 0


@dataclass(frozen=True)
class Level:
    name: str
    code: str
    unit: str
    threshold: int | None
    locations: tuple[tuple[str, int], ...]
    archived: bool = False

    @property
    def total(self) -> int:
        return sum(q for _, q in self.locations)

    @property
    def low(self) -> bool:
        return not self.archived and self.threshold is not None and self.total <= self.threshold

    def value(self, quantity: int) -> int | Decimal:
        return quantity if self.unit == "pieces" else Decimal(display_amount(quantity, self.unit))


def levels_report(request: Request, levels: tuple[Level, ...], currency: Currency) -> Report:
    products = request.kind == Kind.STOCK
    columns = ("Product", "Product ID") if products else ("Material", "Type")
    rows = []
    for item in levels:
        state = "Archived" if item.archived else "Low stock" if item.low else "In stock" if item.total else "Empty"
        threshold = "" if item.threshold is None else item.value(item.threshold)
        for location, count in item.locations:
            rows.append((item.name, item.code, location, item.value(count), item.unit, state, threshold))
    metrics = [("Products" if products else "Materials", f"{len(levels):,}"),
               ("Low stock", f"{sum(x.low for x in levels):,}")]
    if products:
        metrics.insert(1, ("Pieces on hand", f"{sum(x.total for x in levels):,}"))
    else:
        metrics.insert(1, ("Locations in use", str(len({n for x in levels for n, q in x.locations if q}))))
    table = Table((*columns, "Location", "On hand", "Unit", "Overall status", "Low at (total)"), tuple(rows))
    return Report(request, table, tuple(metrics), currency)


@dataclass(frozen=True)
class Event:
    day: date
    action: str
    item: str
    unit: str
    # Signed base quantities or minor currency units, in the order specified by MEASURES.
    amounts: tuple[int | None, ...]
    details: Row
    origin: str = ""  # original job or sale line for offsetting unknown costs


MEASURES = {
    Kind.SALES: ("Pieces", "Revenue", "Cost", "Est. margin"),
    Kind.PRODUCTION: ("Jobs", "Good", "Rejected", "Batch cost", "Seconds"),
    Kind.USE: ("Used",),
    Kind.STOCK_LOG: ("Change",),
    Kind.MATERIAL_LOG: ("Change",),
}
MONEY = frozenset(("Revenue", "Cost", "Est. margin", "Batch cost", "Unit price", "Discount", "Unit cost"))
DETAILS = {
    Kind.SALES: ("Product ID", "Location", "Unit price", "Discount", "Unit cost", "Cost source", "Sale ID", "Line"),
    Kind.PRODUCTION: ("Product ID", "Location", "Recipe", "Planned", "Job ID", "Unit cost", "Cost source"),
    Kind.USE: ("Location", "Product", "Step", "Job ID"),
    Kind.STOCK_LOG: ("Product ID", "Location"),
    Kind.MATERIAL_LOG: ("Location",),
}


def money(value: int | None, unit: Currency) -> Decimal | None:
    if value is None:
        return None
    # Avoid Decimal context rounding even for large aggregate integer totals.
    return Decimal(f"{value}e-{unit.digits}")


def _values(kind: Kind, amounts: tuple[int | None, ...], unit: str, currency: Currency) -> Row:
    if kind in (Kind.USE, Kind.MATERIAL_LOG):
        return (Decimal(display_amount(amounts[0], unit)),)
    result = tuple(money(n, currency) if field in MONEY else n
                   for n, field in zip(amounts, MEASURES[kind], strict=True))
    return (*result, currency.code) if kind in (Kind.SALES, Kind.PRODUCTION) else result


class _Sum:
    """An unknown cost cancels only with the matching quantity on its own original line."""

    def __init__(self, kind: Kind) -> None:
        self.values = [0] * len(MEASURES[kind])
        self.unknown: Counter[str] = Counter()
        self.gaps: set[int] = set()
        self.progress_only = kind == Kind.PRODUCTION

    def add(self, event: Event) -> None:
        if event.amounts[0]:
            self.progress_only = False
        if None in event.amounts:
            self.unknown[event.origin] += event.amounts[0]
        for i, n in enumerate(event.amounts):
            if n is None:
                self.gaps.add(i)
            else:
                self.values[i] += n

    def totals(self) -> tuple[int | None, ...]:
        missing = self.progress_only or any(self.unknown.values())
        return tuple(None if missing and i in self.gaps else n for i, n in enumerate(self.values))


def _metrics(kind: Kind, totals: dict[str, _Sum], currency: Currency, incoming: int, outgoing: int) -> tuple[Metric, ...]:
    if kind in (Kind.USE, Kind.MATERIAL_LOG):
        prefix = "Used" if kind == Kind.USE else "Net change"
        return tuple((f"{prefix} · {u}", display_amount(totals[u].values[0], u)) for u in sorted(totals))
    amounts = totals.get("pieces", _Sum(kind)).totals()
    if kind == Kind.STOCK_LOG:
        return (("Received", f"{incoming:,}"), ("Removed", f"{outgoing:,}"), ("Net pieces", f"{amounts[0]:,}"))
    return tuple((f"Net {name.lower()}" if name in ("Pieces", "Revenue", "Jobs") else name,
                  currency.display(value) if name in MONEY else f"{value:,}")
                 for name, value in zip(MEASURES[kind], amounts, strict=True) if name != "Seconds")


def event_report(request: Request, events: Iterable[Event], currency: Currency) -> Report:
    kind = request.kind
    totals: dict[str, _Sum] = {}
    daily: dict[tuple[date, str], _Sum] = {}
    rows = []
    missing = incoming = outgoing = 0
    for event in events:
        if event.unit not in totals:
            totals[event.unit] = _Sum(kind)
        totals[event.unit].add(event)
        missing += int(None in event.amounts and bool(event.amounts[0]))
        if kind == Kind.STOCK_LOG:
            delta = event.amounts[0]
            incoming += max(delta, 0)
            outgoing += max(-delta, 0)
        if request.daily:
            key = event.day, event.unit
            if key not in daily:
                daily[key] = _Sum(kind)
            daily[key].add(event)
        else:
            rows.append((event.day, event.action, event.item, event.unit,
                         *_values(kind, event.amounts, event.unit, currency), *event.details))
    measures = MEASURES[kind]
    if kind in (Kind.SALES, Kind.PRODUCTION):
        measures = (*measures, "Currency")
    if request.daily:
        headers = ("Date", "Unit", *measures)
        for (day, unit), group in sorted(daily.items(), reverse=True):
            rows.append((day, unit, *_values(kind, group.totals(), unit, currency)))
    else:
        subject = "Material" if kind in (Kind.MATERIAL_LOG, Kind.USE) else "Product"
        headers = ("Date", "Event", subject, "Unit", *measures, *DETAILS[kind], "Reference", "Note", "Posting ID")
    return Report(request, Table(headers, tuple(rows)), _metrics(kind, totals, currency, incoming, outgoing),
                  currency, missing)


def without_production_costs(report: Report) -> Report:
    hidden = {"Currency", "Batch cost", "Unit cost", "Cost source"}
    columns = [i for i, name in enumerate(report.table.headers) if name not in hidden]

    def project(row: Row) -> Row:
        return tuple(row[i] for i in columns)

    table = Table(tuple(report.table.headers[i] for i in columns), tuple(project(r) for r in report.table.rows))
    return Report(report.request, table, tuple(m for m in report.metrics if m[0] not in hidden), report.currency)
