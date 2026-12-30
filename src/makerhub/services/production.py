"""Production commands for a single locked library, called through the library queue."""

from dataclasses import replace
from datetime import date
from typing import Protocol
from uuid import uuid4

from makerhub.domain.catalog import CatalogError
from makerhub.domain.production import (
    Actuals, Balance, CostReview, Equipment, Job, JobRecord, MaterialEntry, MaterialMove, MaterialProfile,
    Plan, ProductionSettings, Progress, Quote, Recipe, RecipeReview, Resources, Step,
)


class Records(Protocol):
    def resources(self) -> Resources: ...
    def save_material(self, profile: MaterialProfile) -> str: ...
    def history(self, mid: str) -> tuple[MaterialEntry, ...]: ...
    def post_material(self, move: MaterialMove) -> str: ...
    def save_machine(self, machine: Equipment) -> str: ...
    def archive_machine(self, mid: str, archived: bool) -> None: ...
    def recipes(self, pid: str) -> tuple[Recipe, ...]: ...
    def recipe(self, rid: str) -> Recipe: ...
    def pins(self, pid: str, include_archived: bool = False) -> dict[str, str]: ...
    def save_recipe(self, pid: str, name: str, steps: tuple[Step, ...]) -> Recipe: ...
    def preview_recipe(self, job: Job, name: str, steps: tuple[Step, ...], publish: bool) -> RecipeReview: ...
    def apply_recipe(self, review: RecipeReview, others: tuple[str, ...]) -> Recipe: ...
    def plan(self, plan: Plan, jid: str) -> Job: ...
    def edit(self, expected: Job, plan: Plan, confirmed: bool) -> Job: ...
    def transition(self, expected: Job, action: str) -> Job | None: ...
    def save_progress(self, progress: Progress) -> Job: ...
    def jobs(self, pid: str | None = None) -> tuple[Job, ...]: ...
    def preview(self, jid: str, actual: Actuals, day: date | None) -> Quote: ...
    def complete(self, jid: str, actual: Actuals, expected: Quote | None) -> JobRecord: ...
    def record(self, jid: str) -> JobRecord: ...
    def reverse_preview(self, jid: str) -> tuple[Balance, ...]: ...
    def reverse(self, jid: str, note: str, day: date, expected: tuple[Balance, ...] | None) -> JobRecord: ...
    def use_estimate(self, jid: str, expected: JobRecord | None) -> None: ...
    def settings(self) -> ProductionSettings: ...
    def save_settings(self, rules: ProductionSettings) -> None: ...
    def direct(self, plan: Plan, jid: str, actual: Actuals) -> Quote: ...
    def preview_cost(self, jid: str, total: int | None, reason: str, day: date, operation: str) -> CostReview: ...
    def adjust_cost(self, review: CostReview) -> JobRecord: ...


class Production:
    def __init__(self, data: Records) -> None:
        self._data: Records | None = data

    def close(self) -> None:
        self._data = None

    @property
    def _active(self) -> Records:
        if self._data is None:
            raise CatalogError("The previous library is closed.")
        return self._data

    def resources(self) -> Resources:
        return self._active.resources()

    def save_material(self, profile: MaterialProfile) -> str:
        return self._active.save_material(profile)

    def history(self, mid: str) -> tuple[MaterialEntry, ...]:
        return self._active.history(mid)

    def post_material(self, move: MaterialMove) -> str:
        return self._active.post_material(move)

    def save_machine(self, machine: Equipment) -> str:
        return self._active.save_machine(machine)

    def archive_machine(self, mid: str, archived: bool = True) -> None:
        self._active.archive_machine(mid, archived)

    def recipes(self, pid: str) -> tuple[Recipe, ...]:
        return self._active.recipes(pid)

    def recipe(self, rid: str) -> Recipe:
        return self._active.recipe(rid)

    def pins(self, pid: str, *, include_archived: bool = False) -> dict[str, str]:
        return self._active.pins(pid, include_archived)

    def save_recipe(self, pid: str, name: str, steps: tuple[Step, ...]) -> Recipe:
        return self._active.save_recipe(pid, name, steps)

    def preview_recipe(self, job: Job, name: str, steps: tuple[Step, ...], *, publish: bool = False) -> RecipeReview:
        return self._active.preview_recipe(job, name, steps, publish)

    def apply_recipe(self, review: RecipeReview, others: tuple[str, ...] = ()) -> Recipe:
        return self._active.apply_recipe(review, others)

    def schedule(self, rid: str, planned: int, location: str, day: date | None = None,
                 *, operation: str | None = None) -> Job:
        recipe = self.recipe(rid)
        return self.plan(Plan(recipe.product, planned, location, day or date.today(), rid), operation=operation)

    def plan(self, plan: Plan, *, operation: str | None = None) -> Job:
        return self._active.plan(plan, operation or uuid4().hex)

    def duplicate(self, job: Job) -> Job:
        return self.plan(replace(Plan.from_job(job), day=date.today()))

    def edit(self, job: Job, plan: Plan, *, confirmed: bool = False) -> Job:
        return self._active.edit(job, plan, confirmed)

    def transition(self, job: Job, action: str) -> Job | None:
        return self._active.transition(job, action)

    def save_progress(self, progress: Progress) -> Job:
        return self._active.save_progress(progress)

    def jobs(self, pid: str | None = None) -> tuple[Job, ...]:
        return self._active.jobs(pid)

    def preview(self, jid: str, actual: Actuals, *, day: date | None = None) -> Quote:
        return self._active.preview(jid, actual, day)

    def complete(self, jid: str, actual: Actuals, *, expected: Quote | None = None) -> JobRecord:
        return self._active.complete(jid, actual, expected)

    def record(self, jid: str) -> JobRecord:
        return self._active.record(jid)

    def reverse_preview(self, jid: str) -> tuple[Balance, ...]:
        return self._active.reverse_preview(jid)

    def reverse(self, jid: str, note: str, *, day: date | None = None,
                expected: tuple[Balance, ...] | None = None) -> JobRecord:
        return self._active.reverse(jid, note, day or date.today(), expected)

    def use_estimate(self, jid: str, *, expected: JobRecord | None = None) -> None:
        self._active.use_estimate(jid, expected)

    def settings(self) -> ProductionSettings:
        return self._active.settings()

    def save_settings(self, rules: ProductionSettings) -> None:
        self._active.save_settings(rules)

    def direct(self, plan: Plan, actual: Actuals, *, operation: str | None = None) -> Quote:
        """Review without creating anything. Pass the quote to complete to commit both steps."""
        return self._active.direct(plan, operation or uuid4().hex, actual)

    def preview_cost(self, jid: str, total: int | None, reason: str, *, day: date | None = None,
                     operation: str | None = None) -> CostReview:
        return self._active.preview_cost(jid, total, reason, day or date.today(), operation or uuid4().hex)

    def adjust_cost(self, review: CostReview) -> JobRecord:
        return self._active.adjust_cost(review)
