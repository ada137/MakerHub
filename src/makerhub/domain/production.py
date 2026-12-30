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
    local: bool = False

    @property
    def title(self) -> str:
        return f"{self.name} · This job only" if self.local else f"{self.name} · v{self.version}"


@dataclass(frozen=True)
class Job:
    id: str
    product: str
    product_name: str
    recipe: str | None
    title: str
    day: date
    planned: int
    location: str
    place: str
    good: int | None
    rejected: int | None
    sheet: str | None
    reversed: bool

    revision: int = 0
    started: bool = False
    cancelled: bool = False
    archived: bool = False
    posted: bool = False
    notes: str = ""
    estimate_method: str = "skip"
    estimate_total: int | None = None
    cost_method: str | None = None
    manual_total: int | None = None

    @property
    def closed(self) -> bool:
        return self.cost_method is not None

    @property
    def active(self) -> bool:
        return not (self.closed or self.cancelled or self.archived)

    @property
    def state(self) -> str:
        if self.reversed:
            return "Reversed"
        if self.closed:
            return "Completed"
        if self.archived:
            return "Archived"
        if self.cancelled:
            return "Cancelled"
        return "In progress" if self.started else "Planned"

    @property
    def accepted(self) -> int:
        return self.good or 0

    @property
    def percent(self) -> int:
        return min(100, 100 * self.accepted // self.planned)

    @property
    def remaining(self) -> int:
        return max(0, self.planned - self.accepted)

    @property
    def summary(self) -> str:
        state = "Completed early" if self.state == "Completed" and self.remaining else self.state
        return f"{state} · {self.accepted:,}/{self.planned:,} ({self.percent}%)"

    def require_active(self) -> None:
        if not self.active:
            raise CatalogError("Choose a planned or in-progress job.")

    def difference(self, accepted: int, rejected: int, reason: str) -> int:
        whole(accepted, "Accepted pieces")
        whole(rejected, "Rejected pieces")
        whole(accepted + rejected, "Total output")
        check_text(reason)
        if accepted < self.accepted and not reason.strip():
            raise CatalogError("Explain the reduction in finished stock.")
        return accepted - self.accepted


@dataclass(frozen=True)
class Plan:
    product: str
    planned: int
    location: str
    day: date = field(default_factory=date.today)
    recipe: str | None = None
    notes: str = ""
    method: str = "skip"
    total: int | None = None

    def validate(self) -> None:
        whole(self.planned, "Planned pieces", 1)
        check_day(self.day)
        check_text(self.notes)
        if self.method not in ("manual", "calculate", "skip"):
            raise CatalogError("Choose an estimate method.")
        if self.method == "manual":
            whole(self.total, "Estimated batch cost")
        elif self.total is not None:
            raise CatalogError("Only manual estimates take an entered cost.")

    @classmethod
    def from_job(cls, job: Job) -> Plan:
        return cls(job.product, job.planned, job.location, job.day, job.recipe, job.notes,
                   job.estimate_method, job.estimate_total if job.estimate_method == "manual" else None)


@dataclass(frozen=True)
class Progress:
    job: Job
    accepted: int
    rejected: int
    day: date = field(default_factory=date.today)
    reason: str = ""

    @property
    def delta(self) -> int:
        check_day(self.day)
        self.job.require_active()
        return self.job.difference(self.accepted, self.rejected, self.reason)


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
    steps: tuple[Work, ...] = ()
    labor: int | None = 0
    consumables: int | None = 0
    other: int | None = 0
    note: str = ""

    method: str = "calculate"
    manual_total: int | None = None

    def validate(self, job: Job, recipe: Recipe | None, rules: ProductionSettings) -> None:
        whole(self.good, "Good pieces")
        whole(self.rejected, "Rejected pieces")
        whole(self.good + self.rejected, "Total output", 1)
        if self.good != job.planned and not self.note.strip():
            raise CatalogError("Explain why actual output differs from plan.")
        check_text(self.note)
        if rules.require_material and not any(step.uses for step in self.steps):
            raise CatalogError("Record actual material consumption before completing.")
        if rules.require_time and not any(step.seconds for step in self.steps):
            raise CatalogError("Record production time before completing.")
        if self.method not in ("manual", "calculate", "skip"):
            raise CatalogError("Choose how to record costs.")
        if self.method == "manual":
            whole(self.manual_total, "Actual batch cost")
        elif self.manual_total is not None:
            raise CatalogError("Only manual costs take an entered batch total.")
        for value in (self.labor, self.consumables, self.other):
            if value is not None:
                whole(value, "Cost")
        if recipe is None and (len(self.steps) > 1 or any(step.step for step in self.steps)):
            raise CatalogError("Use one optional actual input group without a recipe.")
        if recipe and tuple(s.step for s in self.steps) != tuple(s.id for s in recipe.steps):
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
    day: date
    tracking: bool = True
    direct: bool = False


@dataclass(frozen=True)
class JobRecord:
    job: Job
    recipe: Recipe | None
    actuals: Actuals
    batch: Batch
    currency: Currency
    estimate: Estimate
    correction: str
    day: date
    history: tuple[CostRevision, ...] = ()
    original: Estimate | None = None

    @property
    def source(self) -> str:
        if self.history:
            return self.history[-1].source
        return cost_source(self.estimate, self.job.manual_total)


@dataclass(frozen=True)
class ProductionSettings:
    require_recipe: bool = False
    track_costs: bool = True
    require_estimate: bool = False
    require_material: bool = False
    require_time: bool = False
    allow_direct: bool = True


def cost_source(result: Estimate, manual: int | None) -> str:
    if manual is not None:
        return "Manual"
    if result.total is not None:
        return "Calculated"
    return "Partial" if result.missing else "Unknown"


@dataclass(frozen=True)
class CostRevision:
    day: date
    reason: str
    source: str
    estimate: Estimate
    sheet: str | None = None


@dataclass(frozen=True)
class CostReview:
    previous: JobRecord
    total: int | None
    batch: Batch | None
    result: Estimate
    day: date
    reason: str
    operation: str


@dataclass(frozen=True)
class RecipeEffect:
    job: Job
    calculated: Estimate


@dataclass(frozen=True)
class RecipeReview:
    name: str
    steps: tuple[Step, ...]
    publish: bool
    previous: Recipe | None
    current: RecipeEffect
    eligible: tuple[RecipeEffect, ...]
    currency: Currency
    tracking: bool

    def selection(self, others: tuple[str, ...]) -> tuple[RecipeEffect, ...]:
        choices = {e.job.id: e for e in self.eligible}
        if len(set(others)) != len(others) or any(jid not in choices for jid in others):
            raise CatalogError("Choose only the other planned jobs shown in the review.")
        return (self.current, *(choices[jid] for jid in others))


def recipe_draft(record: JobRecord, data: Resources) -> Recipe:
    """Allocate all recorded waste to yield. Round up at the supported quantity precision."""
    if record.job.reversed:
        raise CatalogError("Choose a completed job that has not been reversed.")
    divisor = record.job.accepted or record.actuals.rejected
    steps = []
    for i, work in enumerate(record.actuals.steps):
        previous = record.recipe.steps[i] if record.recipe else None
        grouped: dict[str, int] = {}
        for use in work.uses:
            grouped[use.material] = grouped.get(use.material, 0) + use.quantity
        parts = []
        for mid, qty in grouped.items():
            increment = SCALE if data.supply(mid).profile.unit == "piece" else 1
            per_piece = -(-qty // (divisor * increment)) * increment
            parts.append(Ingredient(mid, per_piece))
        steps.append(Step(previous.name if previous else "Production", work.machine, work.seconds,
                          work.settings, tuple(parts), previous.revisions if previous else ()))
    name = record.recipe.name if record.recipe else record.job.product_name
    return Recipe("", record.job.product, name, 0, tuple(steps))
