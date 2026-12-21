from dataclasses import dataclass
from collections.abc import Callable
from pathlib import Path
from time import monotonic_ns
from typing import Protocol
from uuid import UUID

from makerhub.domain.models import Library, LibraryError, Preferences, Problem, UpgradeRequired
from makerhub.services.catalog import Catalog


class UserSettings(Protocol):
    @property
    def warning(self) -> str: ...
    def load(self) -> Preferences: ...
    def save(self, prefs: Preferences) -> bool: ...


class ActiveSession(Protocol):
    @property
    def catalog(self) -> Catalog: ...
    @property
    def library(self) -> Library: ...
    def close(self) -> None: ...


class Store(Protocol):
    def acquire(self, path: Path, *, name: str | None, expected: UUID | None,
                approved: Library | None) -> ActiveSession: ...


class Recorder(Protocol):
    def record(self, action: str, outcome: str, elapsed_ms: int = 0) -> None: ...


@dataclass(frozen=True)
class Request:
    folder: Path
    name: str | None = None
    expected: UUID | None = None
    approved: Library | None = None


class LibraryManager:
    """All commands run serially. Keep the existing session until activation succeeds."""

    def __init__(self, store: Store, events: Recorder) -> None:
        self.store = store
        self.events = events
        self._session: ActiveSession | None = None

    @property
    def catalog(self) -> Catalog:
        if self._session is None:
            raise LibraryError(Problem.MISSING)
        return self._session.catalog

    @property
    def current(self) -> Library | None:
        return self._session.library if self._session else None

    def open_restored(self, root: Path, expected: UUID, persist: Callable[[Library], None]) -> Library:
        old = self._session
        new = self.store.acquire(root, name=None, expected=expected, approved=None)
        try:
            if new.library.location.root != root:
                raise LibraryError(Problem.IDENTITY)
            persist(new.library)
        except Exception:
            new.close()
            raise
        self._session = new
        if old:
            old.close()
        return new.library

    def activate(self, request: Request) -> Library:
        action = "create" if request.name is not None else "open"
        start = monotonic_ns()
        outcome = "failed"
        try:
            old = self._session
            if old and request.name is None and old.library.location.root == request.folder:
                if request.expected and old.library.location.library_id != request.expected:
                    raise LibraryError(Problem.IDENTITY)
                outcome = "active"
                return old.library
            new = self.store.acquire(request.folder, name=request.name, expected=request.expected,
                                     approved=request.approved)
            self._session = new
            if old:
                old.close()
            outcome = "ready"
            return new.library
        except UpgradeRequired:
            outcome = "confirmation"
            raise
        except LibraryError as exc:
            outcome = exc.problem.name
            raise
        except Exception as exc:
            raise LibraryError(Problem.FAILED) from exc
        finally:
            self.events.record(action, outcome, (monotonic_ns() - start) // 1_000_000)

    def close(self) -> None:
        if self._session:
            self._session.close()
            self._session = None
