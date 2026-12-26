"""Safe working copies, Explorer selection and receipt-checked external publication."""

import hashlib
import os
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import uuid4

from makerhub.domain.assets import MAX_DEPTH, Asset, Cancelled, CopyItem, Destination, Meter, Source
from makerhub.domain.catalog import CatalogError, key
from makerhub.domain.models import LibraryError, Problem
from makerhub.domain.reports import Report
from makerhub.integrations.report_export import Progress, encode
from makerhub.integrations.images import MAX_BYTES as IMAGE_BYTES, thumbnail
from makerhub.integrations.publication import discard, locked_file, rename
from makerhub.integrations.windows import LocalFolders, hold_directory, hold_input, regular_file
from makerhub.storage.asset_files import AssetFiles
from makerhub.storage.files import inside
from makerhub.storage.transfers import parts, read_source, signature, stream


class Shell(Protocol):
    def desktop(self) -> Path: ...
    def reveal(self, path: Path) -> None: ...
    def open_copy(self, path: Path) -> None: ...


def _names(folder: Path) -> dict[str, str]:
    with os.scandir(folder) as entries:
        return {key(e.name): e.name for e in entries}


def _suggest(name: str, taken: Callable[[str], bool]) -> str:
    suffix = Path(name).suffix
    stem = Path(name).stem[:100]
    for i in range(2, 10_003):
        attempt = f"{stem} ({i}){suffix}"
        parts(attempt)
        if not taken(attempt):
            return attempt
    raise CatalogError("Choose a different destination.")


def _check_directory(path: Path) -> None:
    if any(regular_file(path / marker) for marker in ("makerhub.json", "creation.pending", "manifest.json")):
        raise LibraryError(Problem.UNSAFE)


class Delivery:
    def __init__(self, depot: AssetFiles, shell: Shell) -> None:
        self.depot = depot
        self.receipts = depot.receipts
        self.shell = shell

    def desktop(self) -> Path:
        return self.shell.desktop()

    def label(self, path: Path, pdf: bytes, links: frozenset[Path]) -> None:
        self._document(path, links, iter((pdf,)))

    def report(self, path: Path, report: Report, links: frozenset[Path], advance: Progress) -> None:
        total = len(report.table.rows) + 1
        chunks = encode(report, path.suffix.casefold(), advance)
        self._document(path, links, chunks, lambda: advance(total, total))

    def _document(self, path: Path, links: frozenset[Path], chunks: Iterator[bytes],
                  ready: Callable[[], bool] = lambda: True) -> None:
        parts(path.name, depth=1)
        with self.depot.folders.transfer(path.parent) as folder:
            _check_directory(folder)
            target = folder / path.name
            if target in links or key(target.name) in _names(folder):
                raise CatalogError("This name already exists or belongs to a link. Choose a new filename.")
            with locked_file(folder / f".makerhub-{uuid4().hex}.tmp", create=True) as staged:
                try:
                    expected = hashlib.sha256()
                    for chunk in chunks:
                        staged.write(chunk)
                        expected.update(chunk)
                    staged.flush()
                    os.fsync(staged.fileno())
                    staged.seek(0)
                    if hashlib.file_digest(staged, "sha256").digest() != expected.digest():
                        raise CatalogError("The export could not be verified.")
                    if not ready():
                        raise Cancelled("Export cancelled.")
                    rename(staged, target)
                except Exception:
                    discard(staged)
                    raise

    def destination(self, folder: Path, subfolder: str = "") -> Destination:
        with self.depot.folders.transfer(folder) as parent:
            _check_directory(parent)
            info = parent.lstat()
            return Destination(parent, (info.st_dev, info.st_ino), subfolder)

    @contextmanager
    def _parent(self, dest: Destination, group: str, *, create: bool) -> Iterator[Path | None]:
        with ExitStack() as held:
            parent = held.enter_context(self.depot.folders.transfer(dest.folder))
            info = parent.lstat()
            if (info.st_dev, info.st_ino) != dest.identity:
                raise CatalogError("The destination folder changed. Review the copy again.")
            _check_directory(parent)
            segments = parts(dest.subfolder, depth=1) + parts(group)
            for i, segment in enumerate(segments):
                existing = _names(parent).get(key(segment))
                if existing and existing != segment:
                    raise CatalogError("Conflicting subfolder name. Choose another destination.")
                parent /= segment
                if not existing:
                    if not create:
                        yield None
                        return
                    parent.mkdir()
                held.enter_context(hold_directory(parent))
                _check_directory(parent)
                if i == 0 and create and dest.subfolder:
                    self.receipts.output_folder(parent, register=True)
            yield parent

    def _previous(self, path: Path, linked: Callable[[Path], bool], meter: Meter) -> Source | None:
        try:
            if regular_file(path) and not linked(path):
                expected = self.receipts.lookup(path, signature(path.lstat()))
                if expected:
                    return read_source(path, "", meter, expected=expected)
        except Cancelled:
            raise
        except (LibraryError, OSError, CatalogError, ValueError):
            pass
        return None

    def preview(self, asset: Asset, dest: Destination, grouped: bool, reserved: set[str],
                linked: Callable[[Path], bool], meter: Meter) -> CopyItem:
        group = asset.group if grouped else ""
        prefix = group + "/" if group else ""
        name = asset.name
        relative = prefix + name
        state = self.depot.state(asset, meter)
        if state != "Ready":
            return CopyItem(asset, relative, state)
        try:
            if len(parts(name, depth=1)) != 1:
                raise LibraryError(Problem.UNSAFE)
            with self._parent(dest, group, create=False) as parent:
                existing = _names(parent) if parent else {}
                base = dest.folder / dest.subfolder / group

                def taken(value: str) -> bool:
                    return key(prefix + value) in reserved or key(value) in existing or linked(base / value)

                if not taken(name):
                    reserved.add(key(relative))
                    return CopyItem(asset, relative, "Ready")
                old = None
                if parent and existing.get(key(name)) == name and key(relative) not in reserved:
                    old = self._previous(parent / name, linked, meter)
                alternate = prefix + _suggest(name, taken)
                reserved.update((key(relative), key(alternate)))
                return CopyItem(asset, relative, "Conflict", alternate, old)
        except Cancelled:
            raise
        except (LibraryError, OSError, CatalogError, ValueError):
            return CopyItem(asset, relative, "Unsafe destination")

    def _replace(self, new: BinaryIO, path: Path, expected: Source, linked: Callable[[Path], bool],
                 meter: Meter) -> None:
        if path != expected.path or linked(path):
            raise CatalogError("This file is protected.")
        with locked_file(path) as old:
            if (signature(os.fstat(old.fileno())) != expected.signature
                    or stream(old, expected.size, meter) != expected.digest
                    or self.receipts.lookup(path, expected.signature) != expected):
                raise CatalogError("The previous export changed or is protected. Review again.")
            previous = path.with_name(f".makerhub-{uuid4().hex}.previous")
            rename(old, previous)
            try:
                rename(new, path)
            except OSError:
                # Restore without replacing an intervening file. Preserve both on a collision.
                try:
                    rename(old, path)
                except OSError as exc:
                    raise CatalogError(f"Original preserved as {previous.name}. Inspect the folder.") from exc
                raise
            try:
                discard(old)
            except OSError:
                # The verified new file is already published. Retain the old sibling if locked.
                pass

    def _write(self, asset: Asset, target: Path, meter: Meter, previous: Source | None,
               linked: Callable[[Path], bool]) -> Source:
        temporary = target.with_name(f".makerhub-{uuid4().hex}.tmp")
        with self.depot.location(asset) as source, locked_file(temporary, create=True) as staged:
            try:
                observed = read_source(source, "", meter, staged)
                if observed.size != asset.size or observed.digest != asset.digest:
                    raise CatalogError("The source changed. Check the file before copying.")
                staged.seek(0)
                if stream(staged, asset.size, meter) != asset.digest:
                    raise CatalogError("The copy failed verification.")
                # Only this handle has been verified. A later path lookup could name a different file.
                output = Source(target, "", signature(os.fstat(staged.fileno())), asset.digest)
                meter.tick()
                if previous is not None:
                    self._replace(staged, target, previous, linked, meter)
                else:
                    rename(staged, target)
            except Exception:
                discard(staged)
                raise
        return output

    def publish(self, item: CopyItem, dest: Destination, action: str, linked: Callable[[Path], bool],
                meter: Meter) -> str:
        relative = item.suggestion if action == "rename" else item.relative
        *groups, name = parts(relative, depth=MAX_DEPTH + 1)
        with self._parent(dest, "/".join(groups), create=True) as parent:
            assert parent is not None
            previous = item.previous if action == "overwrite" else None
            target = parent / name
            if (not previous and key(name) in _names(parent)) or linked(target):
                raise CatalogError("The destination is occupied or linked. Review again.")
            output = self._write(item.asset, target, meter, previous, linked)
            if not regular_file(target) or signature(target.lstat()) != output.signature:
                raise CatalogError("The destination changed after publication. Check the folder.")
            try:
                self.receipts.register(output)
            except (OSError, LibraryError, CatalogError, ValueError):
                # Lack of a receipt means that a future conflict must skip or rename.
                pass
            return str(target)

    def reveal(self, asset: Asset) -> None:
        with self.depot.location(asset) as path, hold_input(path):
            self.shell.reveal(path)

    def open_copy(self, asset: Asset, meter: Meter) -> None:
        profile = self.receipts.profile
        if not profile or not asset.can_open:
            raise CatalogError("This file is available for copy or reveal only.")
        suffix = Path(asset.name).suffix.lower()
        with (LocalFolders(()).transfer(profile) as home,
              inside(home, "working-copies", uuid4().hex, create=True) as folder):
            path = folder / ("copy" + suffix)
            self._write(asset, path, meter, None, lambda _: False)
            with hold_input(path):
                _check_document(path, asset.size)
            self.shell.open_copy(path)


def _check_document(path: Path, size: int) -> None:
    if path.suffix == ".pdf":
        with path.open("rb") as stream:
            if stream.read(5) != b"%PDF-":
                raise CatalogError("Invalid PDF. Use copy or reveal.")
    elif path.suffix == ".txt":
        with path.open("rb") as stream:
            if b"\0" in stream.read(8192):
                raise CatalogError("Binary data. Use copy or reveal.")
    else:
        if size > IMAGE_BYTES:
            raise CatalogError("This image is too large to open here. Use copy or reveal.")
        thumbnail(path.read_bytes())
