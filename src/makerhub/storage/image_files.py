"""Managed photo originals, bounded reads, staging and disposable preview files."""

import hashlib
import os
import shutil
from pathlib import Path
from uuid import UUID

from makerhub.domain.catalog import Candidate, CatalogError, Photo
from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations.images import MAX_BYTES, thumbnail, valid_cache
from makerhub.integrations.windows import (
    LocalFolders, hold_directory, hold_input, known_sync_roots, regular_file, validate_name,
)
from makerhub.storage.files import inside as _inside, read_record, write_record
from makerhub.storage.transfers import Receipts

_RECORD_LIMIT = 2 * 1024 * 1024
_CACHE_LIMIT = 256 * 1024 * 1024


def _identity(value: str) -> str:
    if UUID(hex=value).hex != value:
        raise ValueError("Invalid photo identity")
    return value


def _read(path: Path) -> tuple[bytes, tuple[int, int, int, int]]:
    with hold_input(path) as info:
        if info.st_size > MAX_BYTES:
            raise CatalogError("Over 50 MiB")
        with path.open("rb") as stream:
            raw = stream.read(info.st_size + 1)
        if not raw or len(raw) != info.st_size or path.stat().st_mtime_ns != info.st_mtime_ns:
            raise CatalogError("Empty file or file changed during import")
        return raw, (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


def _matches(path: Path, photo: Photo) -> bool:
    raw, _ = _read(path)
    return len(raw) == photo.size and hashlib.sha256(raw).digest() == photo.digest


class ImageFiles:
    def __init__(self, root: Path, receipts: Receipts) -> None:
        self.root = root
        self.receipts = receipts
        self.inputs = LocalFolders((root, *known_sync_roots()))
        self.pending = root / "image-import.pending"
        self._cache_remaining: int | None = None

    def source(self, path: Path) -> tuple[bytes, tuple[int, int, int, int]]:
        validate_name(path.name)
        with self.inputs.photo_source(path.parent) as parent:
            return _read(parent / path.name)

    def start(self, op: str, pid: str, photos: tuple[Photo, ...]) -> None:
        if regular_file(self.pending):
            raise LibraryError(Problem.RECOVERY)
        if shutil.disk_usage(self.root).free < sum(p.size for p in photos) + 1024 * 1024:
            raise CatalogError("Not enough space for these photos.")
        record = {"version": 1, "operation": _identity(op), "product": _identity(pid),
                  "items": [[_identity(p.id), p.size, p.digest.hex()] for p in photos]}
        with _inside(self.root, "staging", create=True) as directory:
            (directory / op).mkdir()
        write_record(self.pending, record, limit=_RECORD_LIMIT)

    def stage(self, op: str, item: Candidate) -> None:
        raw, signature = self.source(item.source)
        if signature != item.signature or hashlib.sha256(raw).digest() != item.photo.digest:
            raise CatalogError("A source changed after preview. Select the photos again.")
        self.receipts.protect(item.source, signature)
        with _inside(self.root, "staging", _identity(op)) as directory:
            path = directory / _identity(item.photo.id)
            with path.open("xb") as target:
                target.write(raw)
                target.flush()
                os.fsync(target.fileno())
            if not _matches(path, item.photo):
                raise CatalogError("The staged photo did not match its source.")

    def promote(self, op: str, photo: Photo) -> None:
        with (_inside(self.root, "staging", _identity(op)) as staging,
              _inside(self.root, "images", _identity(photo.product_id), create=True) as parent):
            target = parent / _identity(photo.id)
            target.mkdir()
            with hold_directory(target):
                (staging / photo.id).rename(target / "original")
                if not _matches(target / "original", photo):
                    raise LibraryError(Problem.RECOVERY)

    def interrupted(self) -> tuple[str, str, tuple[Photo, ...]] | None:
        if not regular_file(self.pending):
            return None
        record = read_record(self.pending, limit=_RECORD_LIMIT)
        if record.get("version") != 1:
            raise LibraryError(Problem.RECOVERY)
        op = _identity(str(record["operation"]))
        pid = _identity(str(record["product"]))
        items = record["items"]
        if not isinstance(items, list) or not 1 <= len(items) <= 10000:
            raise LibraryError(Problem.RECOVERY)
        photos = tuple(Photo(_identity(str(i)), pid, "", size, bytes.fromhex(h)) for i, size, h in items)
        if len({p.id for p in photos}) != len(photos) or any(
            type(p.size) is not int or not 0 < p.size <= MAX_BYTES or len(p.digest) != 32 for p in photos
        ):
            raise LibraryError(Problem.RECOVERY)
        return op, pid, photos

    def reconcile_item(self, op: str, photo: Photo, committed: bool, *, discard_stage: bool) -> None:
        # Only relocate an unreferenced, verified payload into its own staging area.
        with _inside(self.root, "staging", _identity(op)) as stage:
            try:
                with _inside(self.root, "images", _identity(photo.product_id), _identity(photo.id)) as folder:
                    final = folder / "original"
                    if not _matches(final, photo):
                        raise LibraryError(Problem.RECOVERY)
                    if not committed:
                        final.rename(stage / photo.id)
            except FileNotFoundError:
                if committed:
                    raise LibraryError(Problem.RECOVERY)
            # Only a live rollback knows which staged copies it successfully created.
            # After process loss, keep these files isolated for inspection instead.
            if discard_stage and not committed:
                temporary = stage / photo.id
                if not _matches(temporary, photo):
                    raise LibraryError(Problem.RECOVERY)
                temporary.unlink()

    def finish(self, op: str) -> None:
        self.pending.unlink()
        with _inside(self.root, "staging") as directory:
            try:
                (directory / _identity(op)).rmdir()
            except OSError:
                # Nonempty or uncertain stages stay isolated. Never recursively delete.
                pass

    def _cache(self, path: Path, data: bytes) -> None:
        """Stop adding previews at the budget. Never evict or replace existing files."""
        try:
            if self._cache_remaining is None:
                remaining = _CACHE_LIMIT
                with os.scandir(path.parent) as entries:
                    for entry in entries:
                        remaining -= entry.stat(follow_symlinks=False).st_size
                        if remaining <= 0:
                            break
                self._cache_remaining = remaining
            if len(data) <= self._cache_remaining:
                with path.open("xb") as stream:
                    self._cache_remaining -= len(data)
                    stream.write(data)
        except OSError:
            # A missing cache entry can always be regenerated in memory.
            pass

    def preview(self, photo: Photo) -> bytes:
        with _inside(self.root, "images", _identity(photo.product_id), _identity(photo.id)) as folder:
            original = folder / "original"
            if not regular_file(original) or original.stat().st_size != photo.size:
                raise CatalogError("Photo original is unavailable.")
            with _inside(self.root, "cache", "photos", create=True) as cache:
                path = cache / (photo.digest.hex() + ".png")
                if regular_file(path) and path.stat().st_size <= 2 * 1024 * 1024:
                    with hold_input(path):
                        cached = path.read_bytes()
                    if valid_cache(cached):
                        return cached
                raw, _ = _read(original)
                if hashlib.sha256(raw).digest() != photo.digest:
                    raise CatalogError("Photo failed its integrity check.")
                output = thumbnail(raw)
                if not regular_file(path):
                    self._cache(path, output)
                return output
