"""Production commands for a single locked library, called through the library queue."""

from datetime import date
from typing import Protocol
from uuid import uuid4

from makerhub.domain.catalog import CatalogError
from makerhub.domain.production import (
    Actuals, Balance, Equipment, Job, JobRecord, MaterialEntry, MaterialMove, MaterialProfile,
    Quote, Recipe, Resources, Step,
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
    def schedule(self, rid: str, planned: int, location: str, day: date, jid: str) -> Job: ...
    def jobs(self, pid: str | None = None) -> tuple[Job, ...]: ...
    def preview(self, jid: str, actual: Actuals) -> Quote: ...
    def complete(self, jid: str, actual: Actuals, expected: Quote | None) -> JobRecord: ...
    def record(self, jid: str) -> JobRecord: ...
    def reverse_preview(self, jid: str) -> tuple[Balance, ...]: ...
    def reverse(self, jid: str, note: str, day: date, expected: tuple[Balance, ...] | None) -> JobRecord: ...
    def use_estimate(self, jid: str) -> None: ...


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

    def schedule(self, rid: str, planned: int, location: str, day: date | None = None,
                 *, operation: str | None = None) -> Job:
        return self._active.schedule(rid, planned, location, day or date.today(), operation or uuid4().hex)

    def jobs(self, pid: str | None = None) -> tuple[Job, ...]:
        return self._active.jobs(pid)

    def preview(self, jid: str, actual: Actuals) -> Quote:
        return self._active.preview(jid, actual)

    def complete(self, jid: str, actual: Actuals, *, expected: Quote | None = None) -> JobRecord:
        return self._active.complete(jid, actual, expected)

    def record(self, jid: str) -> JobRecord:
        return self._active.record(jid)

    def reverse_preview(self, jid: str) -> tuple[Balance, ...]:
        return self._active.reverse_preview(jid)

    def reverse(self, jid: str, note: str, *, day: date | None = None,
                expected: tuple[Balance, ...] | None = None) -> JobRecord:
        return self._active.reverse(jid, note, day or date.today(), expected)

    def use_estimate(self, jid: str) -> None:
        self._active.use_estimate(jid)
