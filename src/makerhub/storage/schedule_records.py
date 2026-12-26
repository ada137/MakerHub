"""Machine-local state. No schedule or deletion authority is read from the library."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, time
import hashlib
from pathlib import Path
import re
from typing import Any

from makerhub.domain.assets import identity
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Library
from makerhub.domain.schedules import MAX_KEEP, Copy, Identity, Issue, Policy, Schedule, Target
from makerhub.integrations.windows import LocalFolders, hold_input, regular_file
from makerhub.storage.archive import encoded
from makerhub.storage.backups import directory_id
from makerhub.storage.files import read_record, write_record

_LIMIT = 1024 * 1024


def _identity(value: object) -> Identity:
    if (not isinstance(value, (tuple, list)) or len(value) != 2 or
            not all(type(v) is int and v >= 0 for v in value) or not value[1]):
        raise ValueError("Invalid physical identity")
    return value[0], value[1]


def _instant(value: str | None) -> datetime | None:
    if value is None:
        return None
    when = datetime.fromisoformat(value)
    if when.tzinfo is None:
        raise ValueError("Missing UTC offset")
    return when


def _record(state: Schedule) -> dict[str, object]:
    target = state.target
    body = {
        "version": 1, "owner": target.owner, "enabled": state.enabled, "through": state.through.isoformat(),
        "parent": str(target.parent), "parent_id": list(target.parent_id), "token": target.token,
        "folder_id": list(state.folder_id), "daily": state.policy.daily.isoformat(), "keep": state.policy.keep,
        "attempt": state.attempt.isoformat() if state.attempt else None,
        "verified": state.verified.isoformat() if state.verified else None, "issue": state.issue.value,
        "copies": [{"name": c.name, "id": list(c.identity), "bytes": c.size, "sha256": c.digest}
                   for c in state.copies],
    }
    # Detect accidental edits or partial writes before consulting any saved paths.
    return {"schedule": body, "checksum": hashlib.sha256(encoded(body)).hexdigest()}


def _decode(raw: dict[str, Any], owner: str, library: Library) -> Schedule:
    data = raw["schedule"]
    target = Target(owner, Path(data["parent"]), _identity(data["parent_id"]), identity(data["token"]),
                    library.location.root.name)
    policy = Policy(time.fromisoformat(data["daily"]), data["keep"])
    through = date.fromisoformat(data["through"])
    if (type(data["enabled"]) is not bool or not target.parent.is_absolute() or through == date.max
            or not re.fullmatch(r"[a-zA-Z]:", target.parent.drive) or len(data["copies"]) > 2 * MAX_KEEP):
        raise ValueError("Invalid schedule")
    copies = tuple(Copy(c["name"], _identity(c["id"]), c["bytes"], c["sha256"]) for c in data["copies"])
    state = Schedule(target, _identity(data["folder_id"]), policy, through, data["enabled"],
                     _instant(data["attempt"]), _instant(data["verified"]), Issue(data["issue"]), copies)
    if (raw != _record(state) or len({c.name for c in copies}) != len(copies)
            or len({c.identity for c in copies}) != len(copies) or bool(state.verified) != bool(copies)):
        raise ValueError("Inconsistent schedule")
    return state


class Records:
    def __init__(self, profile: Path) -> None:
        self.profile = profile

    @contextmanager
    def _location(self, library: Library) -> Iterator[tuple[str, Path]]:
        # Both path and directory identity matter. Even a same-volume move requires a new opt-in.
        with LocalFolders(()).transfer(self.profile) as profile:
            root = library.location.root
            key = (str(profile), _identity(directory_id(profile)), library.location.library_id.hex,
                   str(root), _identity(directory_id(root)))
            owner = hashlib.sha256(encoded(key)).hexdigest()
            yield owner, profile / f"automatic-{owner}.json"

    def owner(self, library: Library) -> str:
        with self._location(library) as (owner, _):
            return owner

    @contextmanager
    def held(self, library: Library) -> Iterator[Schedule | None]:
        with self._location(library) as (owner, path):
            if not regular_file(path):
                yield None
                return
            with hold_input(path):
                try:
                    state = _decode(read_record(path, limit=_LIMIT), owner, library)
                except (KeyError, TypeError, ValueError, RecursionError, OverflowError, CatalogError) as exc:
                    raise CatalogError("Automatic backup settings are damaged. No automatic files were changed.") from exc
                yield state

    def load(self, library: Library) -> Schedule | None:
        with self.held(library) as state:
            return state

    def save(self, library: Library, state: Schedule, previous: Schedule | None) -> None:
        # The library lock and single command queue serialize local writers.
        with self._location(library) as (owner, path):
            if state.target.owner != owner or self.load(library) != previous:
                raise CatalogError("Automatic backup settings changed. Reopen Settings and review them.")
            raw = _record(state)
            _decode(raw, owner, library)
            write_record(path, raw, replace=previous is not None, limit=_LIMIT)
            if self.load(library) != state:
                raise CatalogError("Could not verify the saved automatic backup settings.")
