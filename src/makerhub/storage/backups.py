"""Consistent snapshots, verified local publication and side-by-side restoration."""

from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import datetime
import hashlib
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from typing import BinaryIO
from uuid import uuid4

from makerhub.domain.assets import Meter
from makerhub.domain.backup import (
    HEAD, MVP, PAYLOAD_LIMIT, RESERVE, InsufficientSpace, Package, Receipt, RestorePlan, Summary,
)
from makerhub.domain.catalog import CatalogError, key
from makerhub.domain.models import Library, LibraryError, Problem, Theme
from makerhub.domain.schedules import Copy, Identity
from makerhub.integrations.publication import discard, locked_file, publish_directory, rename
from makerhub.integrations.windows import LocalFolders, hold_directory, hold_input, regular_file, validate_name
from makerhub.storage import archive
from makerhub.storage.database import DATABASE, Schema, check_files, connect
from makerhub.storage.files import read_record, write_record
from makerhub.storage.inspection import inspect_database, require


def directory_id(path: Path) -> tuple[int, int]:
    info = path.lstat()
    return info.st_dev, info.st_ino


def package_hash(stream: BinaryIO, meter: Meter) -> str:
    stream.seek(0)
    digest = hashlib.sha256()
    while block := stream.read(1024 * 1024):
        digest.update(block)
        meter.tick()
    return digest.hexdigest()


def _space(path: Path, size: int) -> None:
    if shutil.disk_usage(path).free < size:
        raise InsufficientSpace(f"Insufficient space on {path.drive}. Allow at least {size:,} free bytes.")


def _new(path: Path) -> None:
    validate_name(path.name)
    with os.scandir(path.parent) as children:
        if any(key(child.name) == key(path.name) for child in children):
            raise CatalogError("The destination already exists. Choose a new library name.")


def _snapshot(db: Path, path: Path, meter: Meter) -> None:
    check_files(db)
    path.touch(exist_ok=False)

    def advance(status: int, remaining: int, total: int) -> None:
        meter.tick()

    with closing(connect(db)) as source, closing(connect(path, write=True)) as target:
        source.backup(target, pages=256, progress=advance)


class Backups:
    def __init__(self, folders: LocalFolders, profile: Path) -> None:
        self.folders, self.profile = folders, profile

    @contextmanager
    def _private(self, size: int) -> Iterator[Path]:
        with LocalFolders(()).transfer(self.profile) as folder:
            _space(folder, size + RESERVE)
            with TemporaryDirectory(dir=folder, prefix="verification-") as work:
                with hold_directory(Path(work)):
                    yield Path(work)

    def summary(self, library: Library, meter: Meter) -> Summary:
        root = library.location.root
        for pending in ("image-import.pending", "file-import.pending", "creation.pending", "upgrade.pending"):
            if regular_file(root / pending):
                raise LibraryError(Problem.RECOVERY)
        db = root / DATABASE
        contents = inspect_database(db, library.location.library_id, meter)
        total = sum(f.size for f in contents.files) + db.stat().st_size
        require(total + 65536 <= PAYLOAD_LIMIT)
        overhead = (len(contents.files) + len(contents.links)) * 1024 + RESERVE
        return Summary(library, contents, total + overhead)

    @contextmanager
    def destination(self, path: Path) -> Iterator[Path]:
        self.folders.check_destination(path)
        with self.folders.transfer(path) as folder:
            self.folders.check_destination(folder)
            yield folder

    @contextmanager
    def _source(self, path: Path) -> Iterator[BinaryIO]:
        validate_name(path.name)
        if path.suffix.casefold() != ".mhbackup":
            raise CatalogError("Choose a MakerHub .mhbackup file.")
        with self.folders.transfer(path.parent) as parent:
            with hold_input(parent / path.name), (parent / path.name).open("rb") as stream:
                yield stream

    def _receipt(self, library: Library) -> Path:
        value = f"{library.location.library_id.hex}|{key(str(library.location.root))}"
        token = hashlib.sha256(value.encode("utf-8")).hexdigest()
        return self.profile / f"manual-{token}.json"

    def latest(self, library: Library) -> str:
        try:
            with LocalFolders(()).transfer(self.profile):
                record = read_record(self._receipt(library))
            if record.get("version") == 1 and record.get("library") == library.location.library_id.hex:
                return datetime.fromisoformat(str(record["created"])).astimezone().strftime("%d %b %Y, %H:%M")
        except (LibraryError, OSError, TypeError, KeyError, ValueError, RecursionError, OverflowError):
            pass
        return ""

    def _record(self, summary: Summary, package: Package) -> bool:
        try:
            with LocalFolders(()).transfer(self.profile):
                write_record(self._receipt(summary.library), {
                    "version": 1, "library": package.library_id.hex, "created": package.created,
                    "backup": package.backup_id, "manifest": package.fingerprint,
                }, replace=True)
            return True
        except (OSError, LibraryError, ValueError):
            return False

    def create(self, summary: Summary, folder: Path, theme: Theme, meter: Meter, *,
               safety_id: Identity | None = None, automatic_id: Identity | None = None) -> Receipt:
        if safety_id and automatic_id:
            raise CatalogError("Choose one backup type.")
        root = summary.library.location.root
        uid = summary.library.location.library_id
        kind = "automatic" if automatic_id else "safety" if safety_id else "manual"
        proof = None
        size = (root / DATABASE).stat().st_size
        with self.destination(folder) as destination, self._private(size * 2) as work:
            if automatic_id and directory_id(destination) != automatic_id:
                raise CatalogError("The automatic backup folder changed.")
            if safety_id and directory_id(destination) != safety_id:
                raise CatalogError("The safety destination changed. Review it again.")
            _space(destination, summary.required)
            snapshot = work / "snapshot.sqlite3"
            _snapshot(root / DATABASE, snapshot, meter)
            contents = inspect_database(snapshot, uid, meter)
            if contents != summary.contents:
                raise CatalogError("The library changed. Review the backup again.")
            _space(destination, summary.required + (size if work.drive == destination.drive else 0))
            meter.count = (len(contents.files) + 2) * 2 - 1
            meter.size = (sum(f.size for f in contents.files) + snapshot.stat().st_size) * 2
            partial = destination / f".makerhub-{uuid4().hex}.partial"
            with locked_file(partial, create=True) as handle:
                try:
                    token = archive.write(handle, root, snapshot, uid, contents, theme, kind, meter)
                    verified = archive.verify(handle, work, meter)
                    require(verified.backup_id == token and verified.contents == contents
                            and verified.kind == kind and verified.library_id == uid)
                    stamp = verified.created[:19].replace(":", "").replace("-", "")
                    target = destination / f"MakerHub-{kind}-{stamp}Z-{token}.mhbackup"
                    meter.tick()
                    if automatic_id:
                        info = partial.lstat()
                        proof = Copy(target.name, (info.st_dev, info.st_ino), info.st_size,
                                     package_hash(handle, meter))
                    rename(handle, target)
                except Exception:
                    discard(handle)
                    raise
            recorded = kind == "manual" and self._record(summary, verified)
            return Receipt(target, verified.created, recorded, proof)

    def preview(self, path: Path, meter: Meter) -> Package:
        with self._source(path) as stream:
            size = archive.index(stream)
            with self._private(size) as work:
                meter.count = 0
                meter.size = os.fstat(stream.fileno()).st_size
                return archive.verify(stream, work, meter)

    def plan(self, path: Path, package: Package, current: Summary | None,
             parent: Path, name: str, safety: Path | None) -> RestorePlan:
        validate_name(name)
        with self.folders.guard(parent, parent=True) as base:
            target = base / name
            self.folders.check_destination(target)
            _new(target)
            _space(base, package.restore_space)
            safety_id = None
            if current:
                if safety is None:
                    raise CatalogError("Choose a destination for the required safety backup.")
                with self.destination(safety) as folder:
                    safety = folder
                    safety_id = directory_id(folder)
                    same_drive = package.restore_space if base.drive == folder.drive else 0
                    _space(folder, current.required + same_drive)
            else:
                safety = None
            return RestorePlan(path, package, current, target, safety, directory_id(base), safety_id)

    def publish(self, plan: RestorePlan, meter: Meter) -> tuple[int, int]:
        with self.folders.guard(plan.target.parent, parent=True) as base, self._source(plan.path) as stream:
            require(directory_id(base) == plan.parent_identity)
            self.folders.check_destination(plan.target)
            _new(plan.target)
            _space(base, plan.package.restore_space)
            meter.count = len(plan.package.contents.files) + 1
            meter.size = plan.package.required - RESERVE
            with TemporaryDirectory(dir=base, prefix=".makerhub-restore-") as temporary:
                with hold_directory(Path(temporary)):
                    work = Path(temporary) / "library"
                    work.mkdir()
                    with hold_directory(work):
                        signature = directory_id(work)
                        verified = archive.verify(stream, work, meter, restore=True)
                        if verified != plan.package:
                            raise CatalogError("The selected backup changed. Review the package again.")
                        archive.verify_staged(work, verified, meter)
                        if verified.revision != HEAD:
                            # Only the verified copy is upgraded. Never write into a backup or the active library.
                            Schema().upgrade_copy(work / DATABASE)
                            updated = inspect_database(work / DATABASE, verified.library_id, meter)
                            before = verified.contents
                            require(updated.files == before.files and updated.links == before.links)
                            counts = dict(updated.counts)
                            require(all(counts.get(table) == count + (2 if verified.revision == MVP and table == "unit" else 0)
                                        for table, count in before.counts))
                        (work / "library.lock").touch(exist_ok=False)
                        meter.tick()
                    _new(plan.target)
                    # Preserve any entry that acquired the requested name while staging.
                    publish_directory(work, plan.target, signature)
                    with hold_directory(plan.target):
                        require(directory_id(plan.target) == signature)
                    return signature
