"""One-time directory snapshots and recoverable managed file promotion."""

import os
import shutil
import stat
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path

from makerhub.domain.assets import (
    MAX_BYTES, MAX_COUNT, MAX_DEPTH, Asset, Batch, Cancelled, Meter, Payload, Review, Source, identity,
)
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations.publication import discard, locked_file, rename
from makerhub.integrations.windows import LocalFolders, hold_directory, regular_file, validate_name
from makerhub.storage.files import inside, read_record, write_record
from makerhub.storage.transfers import Receipts, parts, read_source, stream

_LIMIT = 4 * 1024 * 1024


class Intake:
    """Collect paths once. Do not follow links, extract archives or revisit a folder on commit."""

    def __init__(self, folders: LocalFolders, receipts: Receipts, meter: Meter) -> None:
        self.folders, self.receipts, self.meter = folders, receipts, meter
        self.files: list[tuple[Path, str, int]] = []
        self.rejected: list[tuple[str, str]] = []

    def _visit(self, path: Path, group: str) -> None:
        self.meter.tick()
        if len(self.files) + len(self.rejected) >= MAX_COUNT:
            raise CatalogError("Choose up to 10,000 files. Split this import into smaller batches.")
        try:
            validate_name(path.name)
            with self.folders.transfer(path.parent) as parent:
                path = parent / path.name
                info = path.lstat()
                if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise LibraryError(Problem.UNSAFE)
                if stat.S_ISDIR(info.st_mode):
                    self._folder(path, group)
                elif regular_file(path):
                    parts("/".join(filter(None, (group, path.name))), depth=MAX_DEPTH + 1)
                    if info.st_size > MAX_BYTES:
                        self.rejected.append((str(path), "Over 20 GiB"))
                    else:
                        self.files.append((path, group, info.st_size))
                else:
                    self.rejected.append((str(path), "Missing"))
        except (LibraryError, OSError, ValueError):
            self.rejected.append((str(path), "Missing, inaccessible or unsafe path"))

    def _folder(self, path: Path, parent: str) -> None:
        group = "/".join(filter(None, (parent, path.name)))
        if len(group.split("/")) > MAX_DEPTH:
            self.rejected.append((str(path), "Over 32 folder levels"))
            return
        with self.folders.transfer(path) as folder:
            if self.receipts.output_folder(folder):
                self.rejected.append((str(path), "Previous export folder"))
                return
            empty = True
            with os.scandir(folder) as entries:
                for entry in entries:
                    empty = False
                    self._visit(folder / entry.name, group)
            if empty:
                self.rejected.append((str(folder), "Empty folder"))

    def review(self, paths: Sequence[Path]) -> Review:
        if len(paths) > MAX_COUNT:
            raise CatalogError("Choose up to 10,000 files or folders. Split this import into smaller batches.")
        for path in paths:
            self._visit(path, "")
        result: list[Source] = []
        self.meter.count = len(self.files)
        self.meter.size = sum(size for _, _, size in self.files)
        for path, group, _ in sorted(self.files, key=lambda item: str(item[0]).casefold()):
            self.meter.tick()
            try:
                with self.folders.transfer(path.parent) as parent:
                    result.append(read_source(parent / path.name, group, self.meter))
            except Cancelled:
                raise
            except (OSError, LibraryError, CatalogError):
                self.rejected.append((str(path), "Cannot read file or file changed"))
            self.meter.done += 1
        self.meter.tick()
        return Review(tuple(result), tuple(self.rejected))


class AssetFiles:
    def __init__(self, root: Path, receipts: Receipts) -> None:
        self.root, self.receipts = root, receipts
        self.folders = LocalFolders((root, receipts.profile) if receipts.profile else (root,))
        self.pending = root / "file-import.pending"

    def review(self, paths: Sequence[Path], meter: Meter) -> Review:
        return Intake(self.folders, self.receipts, meter).review(paths)

    @contextmanager
    def location(self, asset: Asset) -> Iterator[Path]:
        if asset.path:
            validate_name(asset.path.name)
            with self.folders.transfer(asset.path.parent) as parent:
                yield parent / asset.path.name
        else:
            assert asset.current
            with inside(self.root, "assets", identity(asset.product), identity(asset.id),
                        identity(asset.current.id)) as directory:
                yield directory / "original"

    def state(self, asset: Asset, meter: Meter) -> str:
        try:
            with self.location(asset) as path:
                if not regular_file(path):
                    return "Missing"
                if path.stat().st_size != asset.size:
                    return "Changed"
                return "Ready" if read_source(path, "", meter).digest == asset.digest else "Changed"
        except Cancelled:
            raise
        except FileNotFoundError:
            return "Missing"
        except (OSError, LibraryError, CatalogError, ValueError):
            return "Inaccessible"

    def verify_link(self, source: Source, meter: Meter) -> None:
        validate_name(source.path.name)
        with self.folders.transfer(source.path.parent) as parent:
            read_source(parent / source.path.name, source.group, meter, expected=source)
            self.receipts.protect(source.path, source.signature)

    def start(self, batch: Batch) -> None:
        if regular_file(self.pending):
            raise CatalogError("Reopen the library to reconcile the pending file import.")
        required = sum(item.size for item in batch.items if item.revision)
        if shutil.disk_usage(self.root).free < required + 1024 * 1024:
            raise CatalogError("Insufficient free space. Choose fewer files or free space and retry.")
        op = identity(batch.operation)
        record = {"version": 1, "operation": op, "product": identity(batch.product),
                  "items": [[i.asset, i.revision, i.size, i.digest.hex()] for i in batch.items]}
        with inside(self.root, "staging", create=True) as staging:
            (staging / op).mkdir()
        write_record(self.pending, record, limit=_LIMIT)

    def stage(self, batch: Batch, item: Payload, source: Source, meter: Meter) -> None:
        parts(source.group)
        if not item.revision:
            self.verify_link(source, meter)
            return
        validate_name(source.path.name)
        with (self.folders.transfer(source.path.parent) as parent,
              inside(self.root, "staging", identity(batch.operation)) as staging):
            path = staging / identity(item.revision)
            with locked_file(path, create=True) as target:
                try:
                    read_source(parent / source.path.name, source.group, meter, target, source)
                    self.receipts.protect(source.path, source.signature)
                except Exception:
                    discard(target)
                    raise

    def promote(self, batch: Batch, item: Payload, meter: Meter) -> None:
        if item.revision:
            rid = identity(item.revision)
            with (inside(self.root, "staging", identity(batch.operation)) as staging,
                  inside(self.root, "assets", identity(batch.product), identity(item.asset), create=True) as parent):
                with locked_file(staging / rid) as handle:
                    if stream(handle, item.size, meter) != item.digest:
                        raise LibraryError(Problem.RECOVERY)
                    target = parent / rid
                    target.mkdir()
                    with hold_directory(target):
                        rename(handle, target / "original")

    def interrupted(self) -> Batch | None:
        if not regular_file(self.pending):
            return None
        record = read_record(self.pending, limit=_LIMIT)
        rows = record["items"]
        if record.get("version") != 1 or not isinstance(rows, list) or not 1 <= len(rows) <= MAX_COUNT:
            raise LibraryError(Problem.RECOVERY)
        items = tuple(Payload(identity(a), identity(r) if r is not None else None, n, bytes.fromhex(h))
                      for a, r, n, h in rows)
        if (len({item.asset for item in items}) != len(rows)
                or any(type(i.size) is not int or not 0 <= i.size <= MAX_BYTES or len(i.digest) != 32
                       for i in items)):
            raise LibraryError(Problem.RECOVERY)
        return Batch(identity(record["operation"]), identity(record["product"]), items)

    def reconcile(self, batch: Batch, committed: bool, staged: set[str]) -> None:
        with inside(self.root, "staging", batch.operation) as staging:
            for item in batch.items:
                if not item.revision:
                    continue
                temp = staging / item.revision
                try:
                    with inside(self.root, "assets", batch.product, item.asset, item.revision) as folder:
                        original = folder / "original"
                        with locked_file(original) as handle:
                            if stream(handle, item.size, Meter()) != item.digest:
                                raise LibraryError(Problem.RECOVERY)
                            if not committed:
                                rename(handle, temp)
                except FileNotFoundError:
                    if committed:
                        raise LibraryError(Problem.RECOVERY)
                if not committed and item.revision in staged and regular_file(temp):
                    with locked_file(temp) as handle:
                        if stream(handle, item.size, Meter()) != item.digest:
                            raise LibraryError(Problem.RECOVERY)
                        discard(handle)

    def finish(self, batch: Batch) -> None:
        if batch != self.interrupted():
            raise LibraryError(Problem.RECOVERY)
        self.pending.unlink()
        with inside(self.root, "staging") as staging:
            try:
                (staging / identity(batch.operation)).rmdir()
            except OSError:
                # Quarantine after process loss. Do not sweep unrelated contents.
                pass
