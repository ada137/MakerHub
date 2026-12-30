"""Price a planned or actual batch once, in the library's fixed-point units."""

from dataclasses import replace
from fractions import Fraction

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Batch, Currency, Estimate, Machine, Material, estimate
from makerhub.domain.inventory import whole
from makerhub.domain.production import Actuals, Recipe, Resources, Use, Work, checked

UNKNOWN = Estimate(None, None, ())


def manual_cost(total: int, accepted: int, currency: Currency) -> Estimate:
    whole(total, "Batch cost")
    unit = currency.rounded(Fraction(total, 10**currency.digits * accepted)) if accepted else None
    return Estimate(total, unit, ())


def unpriced(actual: Actuals) -> Actuals:
    steps = tuple(replace(w, kwh_rate=None) for w in actual.steps)
    return replace(actual, steps=steps, labor=None, consumables=None, other=None, method="skip", manual_total=None)


def normalize(actual: Actuals, tracking: bool) -> Actuals:
    if not tracking or actual.method == "skip":
        return unpriced(actual)
    if (actual.method == "calculate" and not any(w.machine or w.uses for w in actual.steps)
            and (actual.labor, actual.consumables, actual.other) == (0, 0, 0)):
        # Empty forms have no evidence of a zero price. A manual zero is explicit.
        return unpriced(actual)
    return actual


def inputs(data: Resources, actual: Actuals, *, historical: bool = False) -> Batch:
    materials, machines = [], []
    priced = actual.method != "skip"
    for work in actual.steps:
        for use in work.uses:
            part = data.supply(use.material).profile
            materials.append(Material(part.name, checked(use.quantity, part.unit), part.unit,
                                      part.rate if priced else None))
        if work.machine is None:
            if work.kwh_rate is not None:
                raise CatalogError("Remove electricity charges from manual steps.")
            continue
        machine = (next(m for m in data.machines if m.id == work.machine) if historical
                   else data.machine(work.machine))
        if not work.seconds:
            if work.kwh_rate is not None:
                raise CatalogError("Enter machine time before charging electricity.")
            continue
        machines.append(Machine(machine.name, work.seconds, machine.hourly if priced else None,
                                machine.inclusive, machine.watts if priced and not machine.inclusive else None,
                                work.kwh_rate if priced else None))
    return Batch(actual.good, tuple(materials), tuple(machines), actual.labor, actual.consumables, actual.other)


def priced_cost(actual: Actuals, batch: Batch, currency: Currency) -> Estimate:
    if actual.method == "skip":
        return UNKNOWN
    if actual.method == "manual":
        return manual_cost(actual.manual_total, actual.good, currency)
    result = estimate(batch, currency)
    if any(w.machine and not w.seconds for w in actual.steps):
        return Estimate(None, None, (*result.missing, "Machine time"))
    return result


def planned_cost(data: Resources, recipe: Recipe | None, count: int) -> Estimate:
    if recipe is None or not any(s.machine or s.materials for s in recipe.steps):
        return UNKNOWN
    work = tuple(Work(s.id, s.machine, s.seconds, uses=tuple(
        Use(p.material, data.supply(p.material).profile.location, p.quantity * count)
        for p in s.materials)) for s in recipe.steps)
    actual = Actuals(count, 0, work)
    return priced_cost(actual, inputs(data, actual), data.currency)
