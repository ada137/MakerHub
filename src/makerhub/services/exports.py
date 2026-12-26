"""Select current file versions and report each independent export outcome."""

from collections.abc import Callable, Mapping, Sequence
import os
from pathlib import Path
from typing import Protocol

from makerhub.domain.assets import (
    Asset, Cancelled, CopyItem, CopyPlan, CopyResult, Destination, Meter, Update,
)
from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.models import LibraryError
from makerhub.domain.reports import Report


class Records(Protocol):
    def list(self, pid: str) -> tuple[Asset, ...]: ...
    def get(self, pid: str, aid: str) -> Asset: ...
    def link_paths(self) -> frozenset[Path]: ...


class Output(Protocol):
    def desktop(self) -> Path: ...
    def label(self, path: Path, pdf: bytes, links: frozenset[Path]) -> None: ...
    def report(self, path: Path, report: Report, links: frozenset[Path],
               advance: Callable[[int, int], bool]) -> None: ...
    def destination(self, folder: Path, subfolder: str = "") -> Destination: ...
    def preview(self, asset: Asset, dest: Destination, grouped: bool, reserved: set[str],
                linked: Callable[[Path], bool], meter: Meter) -> CopyItem: ...
    def publish(self, item: CopyItem, dest: Destination, action: str, linked: Callable[[Path], bool],
                meter: Meter) -> str: ...
    def reveal(self, asset: Asset) -> None: ...
    def open_copy(self, asset: Asset, meter: Meter) -> None: ...


def product_folder(product: Product) -> str:
    name = "".join("_" if ord(c) < 32 or c in '<>:"/\\|?*' else c for c in product.metadata.name)
    name = name[:80].strip(" .") or "Product"
    if os.path.isreserved(name):
        name = "_" + name
    return f"{name} {product.display_id}"


class Exports:
    def __init__(self, data: Records, output: Output, active: Callable[[], None]) -> None:
        self.data, self.output, self.active = data, output, active

    def desktop(self) -> Path:
        self.active()
        try:
            return self.output.destination(self.output.desktop()).folder
        except (OSError, LibraryError, ValueError) as exc:
            raise CatalogError("Desktop is unavailable. Choose a local destination folder.") from exc

    def label(self, path: Path, pdf: bytes) -> None:
        self.active()
        if path.suffix.casefold() != ".pdf" or not pdf.startswith(b"%PDF-"):
            raise CatalogError("Choose a PDF filename and a valid label preview.")
        try:
            self.output.label(path, pdf, self.data.link_paths())
        except (OSError, LibraryError, ValueError) as exc:
            raise CatalogError("Could not save this label. Choose a new filename outside the library.") from exc

    def report(self, path: Path, report: Report, advance: Callable[[int, int], bool] = lambda *_: True) -> None:
        self.active()
        if path.suffix.casefold() not in (".csv", ".xlsx"):
            raise CatalogError("Choose a CSV or XLSX filename.")
        try:
            self.output.report(path, report, self.data.link_paths(), advance)
        except (OSError, LibraryError, ValueError) as exc:
            raise CatalogError("Could not save this report. Choose a new filename outside the library.") from exc

    def plan(self, product: Product, folder: Path, selected: Sequence[str] = (), *,
             production: bool = False, update: Update | None = None) -> CopyPlan:
        self.active()
        wanted = set(selected)
        items = [a for a in self.data.list(product.id) if not a.archived
                 and (a.role == "production_ready" if production else a.id in wanted)]
        if not items:
            raise CatalogError("No current production-ready files." if production else "Select a file to copy.")
        if not production and wanted != {a.id for a in items}:
            raise CatalogError("The selection changed. Review the files again.")
        grouped = production or len(items) > 1
        dest = self.output.destination(folder, product_folder(product) if grouped else "")
        links = self.data.link_paths()
        reserved: set[str] = set()
        meter = Meter(update, len(items), sum(a.size for a in items))
        rows = []
        for asset in items:
            meter.tick()
            rows.append(self.output.preview(asset, dest, grouped, reserved, links.__contains__, meter))
            meter.done += 1
        meter.tick()
        return CopyPlan(product.id, dest, tuple(rows), production)

    def copy(self, plan: CopyPlan, choices: Mapping[str, str] | None = None, *,
             update: Update | None = None) -> tuple[CopyResult, ...]:
        self.active()
        choices = choices or {}
        # The library queue serializes changes. Refresh protection for the whole command.
        links = self.data.link_paths()
        meter = Meter(update, len(plan.items), sum(i.asset.size * 2 for i in plan.items))
        result = []
        cancelled = False
        for item in plan.items:
            file = item.asset
            action = choices.get(file.id, "copy" if item.state == "Ready" else "skip")
            try:
                if cancelled:
                    raise Cancelled("Cancelled")
                meter.tick()
                if action == "skip":
                    result.append(CopyResult(file.name, "Skipped", item.state))
                else:
                    if (action not in {"copy", "rename", "overwrite"}
                            or item.state not in {"Ready", "Conflict"}
                            or (action == "overwrite" and not item.previous)
                            or (action == "rename" and not item.suggestion)
                            or (action == "copy" and item.state != "Ready")):
                        raise CatalogError("Review this conflict again.")
                    if self.data.get(plan.product, file.id) != file:
                        raise CatalogError("File selection changed. Review again.")
                    path = self.output.publish(item, plan.destination, action, links.__contains__, meter)
                    result.append(CopyResult(file.name, "Copied", path))
            except Cancelled:
                cancelled = True
                result.append(CopyResult(file.name, "Cancelled"))
            except CatalogError as exc:
                result.append(CopyResult(file.name, "Failed", str(exc)))
            except (OSError, LibraryError, ValueError):
                result.append(CopyResult(file.name, "Failed", "Check the paths, permissions and free space."))
            meter.done += 1
        return tuple(result)

    def reveal(self, pid: str, aid: str) -> None:
        self.active()
        self.output.reveal(self.data.get(pid, aid))

    def open_copy(self, pid: str, aid: str, update: Update | None = None) -> None:
        self.active()
        file = self.data.get(pid, aid)
        if not file.can_open:
            raise CatalogError("This file is available for copy or reveal only.")
        self.output.open_copy(file, Meter(update, 1, file.size * 2))
