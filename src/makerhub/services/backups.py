"""One serialized library command for each backup or confirmed restore."""

from contextlib import contextmanager
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from makerhub.domain.assets import Meter, Update
from makerhub.domain.backup import Package, Receipt, Restored, RestorePlan, Summary
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Library, LibraryError, Location, Preferences, Theme
from makerhub.services.library import LibraryManager


class Packages(Protocol):
    def summary(self, library: Library, meter: Meter) -> Summary: ...
    def latest(self, library: Library) -> str: ...
    def create(self, summary: Summary, folder: Path, theme: Theme, meter: Meter, *,
               safety_id: tuple[int, int] | None = None) -> Receipt: ...
    def preview(self, path: Path, meter: Meter) -> Package: ...
    def plan(self, path: Path, package: Package, current: Summary | None,
             parent: Path, name: str, safety: Path | None) -> RestorePlan: ...
    def publish(self, plan: RestorePlan, meter: Meter) -> tuple[int, int]: ...


class Startup(Protocol):
    def switch(self, previous: Location | None, prefs: Preferences, signature: tuple[int, int]) -> None: ...


@contextmanager
def _checked(action: str) -> Iterator[None]:
    try:
        yield
    except (CatalogError, LibraryError):
        raise
    except Exception as exc:
        raise CatalogError(f"{action} failed. Check the package, available space and folder permissions.") from exc


class Recovery:
    def __init__(self, manager: LibraryManager, packages: Packages, startup: Startup) -> None:
        self.manager, self.packages, self.startup = manager, packages, startup

    def latest(self) -> str:
        current = self.manager.current
        return self.packages.latest(current) if current else ""

    def review(self, update: Update | None = None) -> Summary:
        current = self.manager.current
        if not current:
            raise CatalogError("Open a library before creating a backup.")
        with _checked("Library check"):
            # Earlier writes have drained on the one library queue.
            self.manager.catalog.files.recover()
            self.manager.catalog.gallery.recover()
            return self.packages.summary(current, Meter(update))

    def backup(self, reviewed: Summary, destination: Path, theme: Theme, update: Update | None = None) -> Receipt:
        if reviewed != self.review(update):
            raise CatalogError("The library changed. Review the backup again.")
        with _checked("Backup"):
            return self.packages.create(reviewed, destination, theme, Meter(update))

    def inspect(self, source: Path, update: Update | None = None) -> Package:
        with _checked("Backup verification"):
            return self.packages.preview(source, Meter(update))

    def plan(self, source: Path, package: Package, parent: Path, name: str,
             safety: Path | None = None, update: Update | None = None) -> RestorePlan:
        current = self.review(update) if self.manager.current else None
        with _checked("Destination check"):
            return self.packages.plan(source, package, current, parent, name, safety)

    def restore(self, plan: RestorePlan, prefs: Preferences, *, apply_theme: bool = False,
                update: Update | None = None) -> Restored:
        current = self.review(update) if self.manager.current else None
        if current != plan.current:
            raise CatalogError("The active library changed. Review the restore again.")
        previous = current.library.location if current else None
        safety = None
        if current:
            if not plan.safety or not plan.safety_identity:
                raise CatalogError("A verified safety backup is required.")
            with _checked("Safety backup"):
                receipt = self.packages.create(current, plan.safety, prefs.theme, Meter(update),
                                               safety_id=plan.safety_identity)
                safety = receipt.path
        theme = plan.package.theme if apply_theme else prefs.theme
        with _checked("Restore"):
            signature = self.packages.publish(plan, Meter(update))

        def persist(library: Library) -> None:
            self.startup.switch(previous, replace(prefs, theme=theme, last=library.location), signature)

        try:
            restored = self.manager.open_restored(plan.target, plan.package.library_id, persist)
        except Exception as exc:
            raise CatalogError("The restored folder was preserved. Switching failed. Check the current library "
                               "and profile before opening the restored folder.") from exc
        return Restored(restored, safety, theme)
