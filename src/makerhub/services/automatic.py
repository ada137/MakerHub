"""Per-library scheduler. All calls run on the existing serialized library queue."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
import errno
from pathlib import Path
from typing import Protocol

from makerhub.domain.assets import Cancelled, Meter, Update
from makerhub.domain.backup import InsufficientSpace, Summary
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Library, Theme
from makerhub.domain.schedules import Copy, FolderChanged, Identity, Issue, Policy, Schedule, Target
from makerhub.services.backups import Recovery


class Records(Protocol):
    def load(self, library: Library) -> Schedule | None: ...
    def save(self, library: Library, state: Schedule, previous: Schedule | None) -> None: ...


class Files(Protocol):
    records: Records

    def select(self, library: Library, parent: Path) -> Target: ...
    def confirm(self, library: Library, target: Target, expected: Identity | None) -> Identity: ...
    def create(self, state: Schedule, summary: Summary, theme: Theme, meter: Meter) -> Copy: ...
    def retire(self, library: Library, state: Schedule, links: frozenset[Path], meter: Meter) -> None: ...


def local_now() -> datetime:
    return datetime.now().astimezone()


def _issue(error: Exception) -> Issue:
    if isinstance(error, Cancelled):
        return Issue.CANCELLED
    if isinstance(error, FolderChanged):
        return Issue.DESTINATION
    if isinstance(error, InsufficientSpace) or (isinstance(error, OSError) and error.errno == errno.ENOSPC):
        return Issue.SPACE
    return Issue.BACKUP


class AutomaticBackups:
    def __init__(self, recovery: Recovery, files: Files, clock: Callable[[], datetime] = local_now) -> None:
        self.recovery = recovery
        self.files = files
        self.clock = clock

    @property
    def _active(self) -> Library:
        library = self.recovery.manager.current
        if not library:
            raise CatalogError("Open a library before scheduling backups.")
        return library

    def status(self) -> Schedule | None:
        try:
            return self.files.records.load(self._active)
        except CatalogError:
            raise
        except Exception as exc:
            raise CatalogError("Cannot read automatic backup settings. Check the local profile.") from exc

    def select(self, parent: Path) -> Target:
        try:
            return self.files.select(self._active, parent)
        except CatalogError:
            raise
        except Exception as exc:
            raise CatalogError("Choose a private local folder outside libraries and synced folders.") from exc

    def _save(self, state: Schedule, previous: Schedule | None) -> Schedule:
        try:
            self.files.records.save(self._active, state, previous)
        except Exception as exc:
            raise CatalogError("Could not save automatic backup status. Check the local profile and backups.") from exc
        return state

    def configure(self, target: Target, policy: Policy, previous: Schedule | None) -> Schedule:
        if self.status() != previous:
            raise CatalogError("The schedule changed. Reopen Settings and review it.")
        existing = previous if previous and target == previous.target else None
        folder_id = self.files.confirm(self._active, target, existing.folder_id if existing else None)
        # Enabling never backfills days the owner had disabled.
        through = policy.slot(self.clock())
        if existing:
            if existing.enabled and policy.daily == existing.policy.daily:
                through = existing.through
            elif existing.attempt:
                through = max(through, existing.through)
            state = replace(existing, enabled=True, policy=policy, through=through)
        else:
            state = Schedule(target, folder_id, policy, through)
        return self._save(state, previous)

    def disable(self, previous: Schedule) -> Schedule:
        # Must work even with a disconnected destination. Leave every existing file alone.
        return self._save(replace(previous, enabled=False), previous)

    def run(self, expected: Schedule, theme: Theme, update: Update | None = None, *,
            force: bool = False) -> Schedule:
        state = self.status()
        if not state or state != expected or not state.enabled:
            raise CatalogError("The library or schedule changed. Review automatic backups in Settings.")
        now = self.clock()
        if not force and not state.due(now):
            return state
        # Persist the claim before I/O. A crash or restart cannot repeat this slot silently.
        claim = self._save(replace(state, through=max(state.through, state.policy.slot(now)),
                                   attempt=now, issue=Issue.INTERRUPTED), state)
        meter = Meter(update)
        try:
            summary = self.recovery.review(update)
            copy = self.files.create(claim, summary, theme, meter)
        except Exception as exc:
            issue = _issue(exc)
            self.recovery.manager.events.record("automatic", issue.value)
            return self._save(replace(claim, issue=issue), claim)

        copies = (copy, *state.copies)
        cleanup = len(copies) > state.policy.keep
        # Never grant cleanup authority until the new verification receipt survives readback.
        saved = self._save(replace(claim, verified=self.clock(), copies=copies,
                                   issue=Issue.RETENTION if cleanup else Issue.NONE), claim)
        if not cleanup:
            return saved
        try:
            links = self.recovery.manager.catalog.files.link_paths()
            self.files.retire(self._active, saved, links, meter)
            result = Issue.NONE
        except Exception:
            self.recovery.manager.events.record("automatic", "retention")
            result = Issue.RETENTION
        # Relinquish unprovable older files. Never adopt files from a directory scan.
        return self._save(replace(saved, issue=result, copies=copies[:state.policy.keep]), saved)
