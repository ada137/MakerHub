"""Photo preflight, all-or-none import and recovery under the library lock."""

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from makerhub.domain.assets import Source
from makerhub.domain.catalog import Candidate, CatalogError, Photo, Preview
from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations.images import thumbnail

type Progress = Callable[[int, int], bool]


class Records(Protocol):
    def validate_import(self, pid: str, photos: tuple[Photo, ...]) -> None: ...
    def list(self, pid: str) -> tuple[Photo, ...]: ...
    def change(self, pid: str, photo_id: str, action: str) -> tuple[Photo, ...]: ...
    def duplicates(self, digests: set[bytes]) -> set[bytes]: ...
    def commit(self, op: str, pid: str, photos: tuple[Photo, ...]) -> None: ...
    def committed(self, op: str, pid: str, photos: tuple[Photo, ...]) -> bool: ...


class Depot(Protocol):
    def source(self, path: Path) -> tuple[bytes, tuple[int, int, int, int]]: ...
    def start(self, op: str, pid: str, photos: tuple[Photo, ...]) -> None: ...
    def stage(self, op: str, item: Candidate) -> None: ...
    def promote(self, op: str, photo: Photo) -> None: ...
    def interrupted(self) -> tuple[str, str, tuple[Photo, ...]] | None: ...
    def reconcile_item(self, op: str, photo: Photo, committed: bool, *, discard_stage: bool) -> None: ...
    def finish(self, op: str) -> None: ...
    def preview(self, photo: Photo) -> bytes: ...


def _check(progress: Progress | None, done: int, total: int) -> None:
    if progress is not None and not progress(done, total):
        raise CatalogError("Import cancelled. No photos were added.")


class Gallery:
    def __init__(self, records: Records, depot: Depot) -> None:
        self.records = records
        self.depot = depot
        self._closed = False

    def close(self) -> None:
        self._closed = True

    def _require_open(self) -> None:
        if self._closed:
            raise CatalogError("The previous library is closed.")

    def sample(self, source: Source) -> bytes:
        self._require_open()
        raw, stamp = self.depot.source(source.path)
        if source.signature != stamp or source.digest != hashlib.sha256(raw).digest():
            raise CatalogError("Photo changed. Review it again.")
        return thumbnail(raw)

    def inspect(self, pid: str, paths: Sequence[Path], progress: Progress | None = None) -> Preview:
        self._require_open()
        if len(paths) > 10_000:
            raise CatalogError("Select up to 10,000 files at a time.")
        accepted: list[Candidate] = []
        rejected: list[tuple[str, str]] = []
        seen: set[bytes] = set()
        for index, path in enumerate(paths):
            _check(progress, index, len(paths))
            try:
                raw, signature = self.depot.source(path)
                thumbnail(raw)
            except CatalogError as exc:
                rejected.append((path.name, str(exc)))
                continue
            except (OSError, LibraryError, ValueError):
                rejected.append((path.name, "Inaccessible or unsafe local file"))
                continue
            digest = hashlib.sha256(raw).digest()
            photo = Photo(uuid4().hex, pid, path.name, len(raw), digest)
            accepted.append(Candidate(path, photo, signature, digest in seen))
            seen.add(digest)
        _check(progress, len(paths), len(paths))
        existing = self.records.duplicates(seen)
        items = tuple(replace(i, duplicate=True) if i.photo.digest in existing else i for i in accepted)
        return Preview(items, tuple(rejected))

    def import_photos(self, pid: str, items: tuple[Candidate, ...],
                      progress: Progress | None = None) -> tuple[Photo, ...]:
        self._require_open()
        if not items or any(i.photo.product_id != pid for i in items):
            raise CatalogError("Choose valid photos for this product.")
        photos = tuple(item.photo for item in items)
        if len(photos) > 10_000 or len({p.id for p in photos}) != len(photos):
            raise CatalogError("Choose each reviewed photo only once, up to 10,000 files.")
        self.records.validate_import(pid, photos)
        op = uuid4().hex
        self.depot.start(op, pid, photos)
        staged: set[str] = set()
        try:
            total = len(items) * 2
            for index, item in enumerate(items):
                _check(progress, index, total)
                self.depot.stage(op, item)
                staged.add(item.photo.id)
            for index, photo in enumerate(photos, len(items)):
                _check(progress, index, total)
                self.depot.promote(op, photo)
            _check(progress, total, total)
            self.records.commit(op, pid, photos)
        except Exception:
            if not self._reconcile(op, staged):
                raise
        else:
            try:
                self.depot.finish(op)
            except (LibraryError, OSError):
                # The commit is durable. A remaining marker is checked again on open.
                if not self.records.committed(op, pid, photos):
                    raise LibraryError(Problem.RECOVERY)
        return self.records.list(pid)

    def rollback_batch(self, op: str, staged: set[str]) -> bool:
        return self._reconcile(op, staged)

    def recover(self) -> bool:
        self._require_open()
        return self._reconcile("", set())

    def _reconcile(self, active: str, staged: set[str]) -> bool:
        try:
            pending = self.depot.interrupted()
            if pending is None:
                if active:
                    raise LibraryError(Problem.RECOVERY)
                return False
            op, pid, photos = pending
            if active and active != op:
                raise LibraryError(Problem.RECOVERY)
            committed = self.records.committed(op, pid, photos)
            for photo in photos:
                self.depot.reconcile_item(op, photo, committed, discard_stage=photo.id in staged)
            self.depot.finish(op)
            return committed
        except (LibraryError, OSError, TypeError, KeyError, ValueError, RecursionError, CatalogError) as exc:
            raise LibraryError(Problem.RECOVERY) from exc

    def preview(self, photo: Photo) -> bytes | None:
        self._require_open()
        try:
            return self.depot.preview(photo)
        except (OSError, LibraryError, CatalogError, ValueError):
            return None

    def photos(self, pid: str) -> tuple[Photo, ...]:
        self._require_open()
        return self.records.list(pid)

    def change(self, pid: str, photo_id: str, action: str) -> tuple[Photo, ...]:
        self._require_open()
        return self.records.change(pid, photo_id, action)
