"""Quantities are integer millionths of a base unit. Durations are whole seconds."""

from dataclasses import dataclass, field
from datetime import date
from uuid import uuid4

from makerhub.domain.assets import identity
from makerhub.domain.catalog import CatalogError, clean_name
from makerhub.domain.costing import SCALE, UNITS, Batch, Currency, Estimate, number, parse
from makerhub.domain.inventory import MAX_INT, Place, whole


def check_text(value: str) -> str:
    if "\x00" in value:
        raise CatalogError("Remove unsupported null characters.")
    return value


def check_day(day: date) -> None:
    if type(day) is not date:
        raise CatalogError("Choose a valid business date.")


def operation_id(value: str) -> str:
    try:
        return identity(value)
    except (AttributeError, ValueError) as exc:
        raise CatalogError("Invalid operation ID.") from exc


def compatible(unit: str) -> tuple[str, ...]:
    if unit not in UNITS:
        raise CatalogError("Choose a supported unit.")
    return tuple(code for code in UNITS if UNITS[code][0] == UNITS[unit][0])


def checked(value: int, unit: str, *, zero: bool = False) -> int:
    compatible(unit)
    whole(value, "Material quantity", 0 if zero else 1)
    if unit == "piece" and value % SCALE:
        raise CatalogError("Enter whole pieces.")
    return value


def quantity(text: str, unit: str, quote: str, *, zero: bool = False) -> int:
    """Parse exactly at base precision, even when a rate is quoted per larger unit."""
    if unit not in compatible(quote):
        raise CatalogError("Choose compatible units for this material.")
    power = len(str(UNITS[unit][1])) - 1
    amount = parse(text, 6 + power, "quantity")
    if amount is None:
        raise CatalogError("Enter the material quantity.")
    return checked(amount, quote, zero=zero)


def convert_price(rate: int | None, source: str, target: str) -> int | None:
    if rate is None:
        return None
    if target not in compatible(source):
        raise CatalogError("Clear the price before choosing an unrelated unit.")
    result, remainder = divmod(whole(rate, "Price") * UNITS[target][1], UNITS[source][1])
    if remainder:
        raise CatalogError("The converted price needs more than six decimals. Clear it to enter a new price.")
    return whole(result, "Price")


def display_amount(value: int, unit: str) -> str:
    power = len(str(UNITS[unit][1])) - 1
    return ("-" if value < 0 else "") + number(abs(value), 6 + power, trim=True)


def amount(value: int, unit: str) -> str:
    return f"{display_amount(value, unit)} {unit}"


@dataclass(frozen=True)
class MaterialProfile:
    name: str
    kind: str
    unit: str
    location: str
    rate: int | None = None
    supplier: str = ""
    threshold: int | None = None
    id: str = ""


@dataclass(frozen=True)
class Supply:
    profile: MaterialProfile
    places: tuple[Place, ...]

    @property
    def total(self) -> int:
        return sum(p.balance for p in self.places)

    @property
    def low(self) -> bool:
        return self.profile.threshold is not None and self.total <= self.profile.threshold


@dataclass(frozen=True)
class MaterialMove:
    material: str
    location: str
    reason: str
    delta: int
    day: date = field(default_factory=date.today)
    note: str = ""
    reversal_of: str | None = None
    operation: str = field(default_factory=lambda: uuid4().hex)

    def validate(self) -> None:
        check_day(self.day)
        operation_id(self.operation)
        check_text(self.note)
        whole(self.delta, "Change", -MAX_INT)
        if (self.delta == 0 or self.reason not in ("opening", "receipt", "use", "adjustment", "reversal")
                or (self.reason in ("opening", "receipt") and self.delta < 0)
                or (self.reason == "use" and self.delta > 0)
                or (self.reason == "reversal") != (self.reversal_of is not None)):
            raise CatalogError("Check the movement reason and direction.")
        if self.reason in ("adjustment", "reversal") and not self.note.strip():
            raise CatalogError("Enter the reason for this correction.")


@dataclass(frozen=True)
class MaterialEntry:
    id: str
    move: MaterialMove
    posted: int
    reversed: bool
    location_name: str
    reference: str

    def correction(self, note: str) -> MaterialMove:
        if self.reversed or self.move.reversal_of or self.move.reason == "job":
            raise CatalogError("Reverse a production job through Production. Other entries reverse only once.")
        return MaterialMove(self.move.material, self.move.location, "reversal", -self.move.delta,
                            note=note, reversal_of=self.id)


@dataclass(frozen=True)
class Equipment:
    name: str
    technology: str
    model: str = ""
    watts: int | None = None
    hourly: int | None = None
    inclusive: bool = False
    notes: str = ""
    id: str = ""
    archived: bool = False


@dataclass(frozen=True)
class Resources:
    currency: Currency
    locations: tuple[Place, ...]
    labels: tuple[str, ...]
    technologies: tuple[str, ...]
    supplies: tuple[Supply, ...]
    machines: tuple[Equipment, ...]

    def supply(self, mid: str) -> Supply:
        for supply in self.supplies:
            if supply.profile.id == mid:
                return supply
        raise CatalogError("Choose a material with a saved profile.")

    def machine(self, mid: str) -> Equipment:
        for machine in self.machines:
            if machine.id == mid and not machine.archived:
                return machine
        raise CatalogError("Choose an active machine or restore the archived machine.")


@dataclass(frozen=True)
class Ingredient:
    material: str
    quantity: int  # per planned piece


@dataclass(frozen=True)
class Step:
    name: str
    machine: str | None = None
    seconds: int = 0  # planned time for the step
    settings: str = ""
    materials: tuple[Ingredient, ...] = ()
    revisions: tuple[str, ...] = ()
    id: str = ""

    def validate(self, resources: Resources) -> None:
        clean_name(self.name, "Step name")
        check_text(self.settings)
        whole(self.seconds, "Planned seconds")
        if self.machine is not None:
            resources.machine(self.machine)
        if len(set(self.revisions)) != len(self.revisions):
            raise CatalogError("Select each file revision once per step.")
        if len({x.material for x in self.materials}) != len(self.materials):
            raise CatalogError("Combine repeated materials in the same step.")
        for item in self.materials:
            checked(item.quantity, resources.supply(item.material).profile.unit)


@dataclass(frozen=True)
class Recipe:
    id: str
    product: str
    name: str
    version: int
    steps: tuple[Step, ...]

    @property
    def title(self) -> str:
        return f"{self.name} · v{self.version}"


@dataclass(frozen=True)
class Job:
    id: str
    product: str
    product_name: str
    recipe: str
    title: str
    day: date
    planned: int
    location: str
    place: str
    good: int | None
    rejected: int | None
    sheet: str | None
    reversed: bool

    @property
    def state(self) -> str:
        return "Reversed" if self.reversed else "Completed" if self.sheet else "Planned"


@dataclass(frozen=True)
class Use:
    material: str
    location: str
    quantity: int


@dataclass(frozen=True)
class Work:
    step: str
    machine: str | None
    seconds: int
    settings: str = ""
    uses: tuple[Use, ...] = ()
    kwh_rate: int | None = None


@dataclass(frozen=True)
class Actuals:
    good: int
    rejected: int
    steps: tuple[Work, ...]
    labor: int | None = 0
    consumables: int | None = 0
    other: int | None = 0
    note: str = ""

    def validate(self, job: Job, recipe: Recipe) -> None:
        whole(self.good, "Good pieces")
        whole(self.rejected, "Rejected pieces")
        total = whole(self.good + self.rejected, "Total output", 1)
        if total != job.planned and not self.note.strip():
            raise CatalogError("Explain why actual output differs from plan.")
        check_text(self.note)
        if not self.steps or tuple(s.step for s in self.steps) != tuple(s.id for s in recipe.steps):
            raise CatalogError("Record each step in this recipe once, in order.")
        for step in self.steps:
            whole(step.seconds, "Actual seconds")
            check_text(step.settings)
            if step.kwh_rate is not None:
                whole(step.kwh_rate, "Electricity price")


@dataclass(frozen=True)
class Balance:
    item: str
    location: str
    unit: str
    before: int
    after: int


@dataclass(frozen=True)
class Quote:
    job: Job
    actuals: Actuals
    batch: Batch
    currency: Currency
    estimate: Estimate
    balances: tuple[Balance, ...]


@dataclass(frozen=True)
class JobRecord:
    job: Job
    recipe: Recipe
    actuals: Actuals
    batch: Batch
    currency: Currency
    estimate: Estimate
    correction: str
