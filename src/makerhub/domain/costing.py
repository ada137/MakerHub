"""Fixed-point entry and exact batch arithmetic. No binary floats or intermediate rounding."""

import re
from dataclasses import dataclass
from fractions import Fraction

from makerhub.domain.catalog import CatalogError, clean_name
from makerhub.domain.inventory import whole

MVP_UNITS = {"g": ("mass", 1), "kg": ("mass", 1000), "mm²": ("area", 1),
             "m²": ("area", 1_000_000), "piece": ("count", 1)}
UNITS = {**MVP_UNITS, "mL": ("volume", 1), "L": ("volume", 1000)}
SCALE = 1_000_000


def parse(text: str, digits: int, name: str) -> int | None:
    text = text.strip().replace(",", ".")
    if not text:
        return None
    left, _, right = text.partition(".")
    if len(text) > 30 or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", text) or len(right) > digits:
        raise CatalogError(f"Enter {name} as a nonnegative number with up to {digits} decimal places.")
    return whole(int(left + right.ljust(digits, "0")), name)


def number(value: int | None, digits: int, *, trim: bool = False) -> str:
    if value is None:
        return ""
    if not digits:
        return str(value)
    total, fraction = divmod(value, 10**digits)
    text = f"{total}.{fraction:0{digits}d}"
    return text.rstrip("0").rstrip(".") if trim else text


@dataclass(frozen=True)
class Currency:
    code: str = "CZK"
    digits: int = 2

    def __post_init__(self) -> None:
        if not re.fullmatch("[A-Z]{3}", self.code) or type(self.digits) is not int or not 0 <= self.digits <= 4:
            raise CatalogError("Use a three-letter currency code and 0–4 decimal places.")

    def display(self, value: int | None) -> str:
        if value is None:
            return "Unknown"
        sign = "-" if value < 0 else ""
        return f"{sign}{number(abs(value), self.digits)} {self.code}"

    def rounded(self, amount: Fraction) -> int:
        scaled = amount * 10**self.digits
        return whole((2 * scaled.numerator + scaled.denominator) // (2 * scaled.denominator), "Cost")


@dataclass(frozen=True)
class Material:
    label: str
    quantity: int  # millionths of base unit
    price_unit: str
    rate: int | None  # millionths of major currency

    @classmethod
    def from_units(cls, label: str, quantity: int, unit: str, price_unit: str, rate: int | None) -> Material:
        if unit not in UNITS or price_unit not in UNITS or UNITS[unit][0] != UNITS[price_unit][0]:
            raise CatalogError("Choose compatible units for the amount and price.")
        whole(quantity, "Quantity", 1)
        if unit == "piece" and quantity % SCALE:
            raise CatalogError("Enter whole pieces.")
        return cls(clean_name(label), whole(quantity * UNITS[unit][1], "Quantity"),
                   price_unit, rate)


@dataclass(frozen=True)
class Machine:
    label: str
    seconds: int
    hourly: int | None
    includes_energy: bool
    watts: int | None = None
    kwh_rate: int | None = None


@dataclass(frozen=True)
class Batch:
    good: int
    materials: tuple[Material, ...] = ()
    machines: tuple[Machine, ...] = ()
    labor: int | None = None
    consumables: int | None = None
    other: int | None = None

    @property
    def monetary(self) -> bool:
        return (any(v is not None for v in (self.labor, self.consumables, self.other))
                or any(m.rate is not None for m in self.materials)
                or any(m.hourly is not None or m.kwh_rate is not None for m in self.machines))


@dataclass(frozen=True)
class Estimate:
    total: int | None
    unit: int | None
    missing: tuple[str, ...]


def estimate(batch: Batch, currency: Currency) -> Estimate:
    whole(batch.good, "Good units")
    gaps: list[str] = []

    def required(value: int | None, label: str) -> int:
        if value is None:
            gaps.append(label)
            return 0
        return whole(value, label)

    amount = Fraction()
    for material in batch.materials:
        name = clean_name(material.label, "Material")
        if material.price_unit not in UNITS:
            raise CatalogError("Choose a supported price unit.")
        qty = whole(material.quantity, "Quantity", 1)
        rate = required(material.rate, f"{name} price")
        amount += Fraction(qty * rate, SCALE * SCALE * UNITS[material.price_unit][1])
    for machine in batch.machines:
        name = clean_name(machine.label, "Machine")
        if type(machine.includes_energy) is not bool:
            raise CatalogError("Choose whether the rate includes energy.")
        hourly = Fraction(required(machine.hourly, f"{name} hourly rate"), SCALE)
        if machine.includes_energy:
            if machine.watts is not None or machine.kwh_rate is not None:
                raise CatalogError("Remove separate energy charges for an all-inclusive rate.")
        else:
            power = required(machine.watts, f"{name} power")
            tariff = required(machine.kwh_rate, f"{name} electricity price")
            hourly += Fraction(power * tariff, 1000 * SCALE)
        amount += Fraction(whole(machine.seconds, "Run time", 1), 3600) * hourly
    extras = (required(batch.labor, "labor"), required(batch.consumables, "consumables"),
              required(batch.other, "other costs"))
    amount += Fraction(sum(extras), 10**currency.digits)
    if gaps:
        return Estimate(None, None, tuple(gaps))
    return Estimate(currency.rounded(amount), currency.rounded(amount / batch.good) if batch.good else None, ())


@dataclass(frozen=True)
class Costs:
    currency: Currency
    mode: str = "manual"
    manual: int | None = None
    sale: int | None = None
    batch: Batch | None = None

    @property
    def effective(self) -> int | None:
        if self.mode == "manual":
            return self.manual
        return estimate(self.batch, self.currency).unit if self.batch else None

    @property
    def monetary(self) -> bool:
        return self.manual is not None or self.sale is not None or bool(self.batch and self.batch.monetary)

    def validate(self) -> Estimate | None:
        if self.mode not in ("manual", "estimate") or (self.mode == "estimate" and self.batch is None):
            raise CatalogError("Enter a batch for the estimate or select manual cost.")
        for price in (self.manual, self.sale):
            if price is not None:
                whole(price, "Price")
        if self.batch is None:
            return None
        whole(self.batch.good, "Good units", 1)
        return estimate(self.batch, self.currency)
