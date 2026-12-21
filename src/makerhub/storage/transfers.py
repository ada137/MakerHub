"""Shared guards and bounded, verified file transfers."""

import hashlib
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

from makerhub.domain.assets import MAX_BYTES, MAX_DEPTH, Meter, Signature, Source
from makerhub.domain.catalog import CatalogError, key
from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations.windows import LocalFolders, hold_input, regular_file, validate_name
from makerhub.storage.files import inside, read_record, write_record

CHUNK = 1024 * 1024


def parts(relative: str, *, depth: int = MAX_DEPTH) -> tuple[str, ...]:
    if not relative:
        return ()
    result = tuple(relative.split("/"))
    if len(result) > depth:
        raise CatalogError("Too many subfolders.")
    for name in result:
        validate_name(name)
        validate_name(key(name))
    return result


def signature(info: os.stat_result) -> Signature:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def stream(source: BinaryIO, size: int, meter: Meter, target: BinaryIO | None = None) -> bytes:
    if not 0 <= size <= MAX_BYTES:
        raise CatalogError("Over 20 GiB")
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        block = source.read(min(remaining, CHUNK))
        if not block:
            raise CatalogError("File changed during the transfer.")
        digest.update(block)
        if target is not None and target.write(block) != len(block):
            raise CatalogError("Incomplete write. Check disk space.")
        remaining -= len(block)
        meter.tick(len(block))
    if source.read(1):
        raise CatalogError("File changed during the transfer.")
    if target is not None:
        target.flush()
        os.fsync(target.fileno())
    return digest.digest()


def read_source(path: Path, group: str, meter: Meter, target: BinaryIO | None = None,
                expected: Source | None = None) -> Source:
    """The caller pins the parent chain. Deny writes and replacement while hashing."""
    with hold_input(path) as info:
        stamp = signature(info)
        if expected and stamp != expected.signature:
            raise CatalogError("Source changed since review. Review the files again.")
        with path.open("rb") as handle:
            digest = stream(handle, info.st_size, meter, target)
        if signature(path.lstat()) != stamp or (expected and digest != expected.digest):
            raise CatalogError("Source changed since review. Review the files again.")
        return Source(path, group, stamp, digest)


def _token(value: str) -> str:
    return hashlib.sha256(key(value).encode("utf-8")).hexdigest()


class Receipts:
    """Machine-local protection entries have priority over replaceable export receipts."""

    def __init__(self, profile: Path | None, library_id: str) -> None:
        self.profile = profile
        self.library_id = library_id

    @contextmanager
    def _folder(self) -> Iterator[Path]:
        if not self.profile:
            raise LibraryError(Problem.ACCESS)
        with LocalFolders(()).transfer(self.profile) as root:
            with inside(root, "transfers-v1", create=True) as folder:
                yield folder

    @staticmethod
    def _protected(folder: Path, path: Path, stamp: Signature) -> tuple[Path, Path]:
        return (folder / ("source-" + _token(str(path))),
                folder / ("identity-" + _token(f"{stamp[0]}-{stamp[1]}")))

    def protect(self, path: Path, stamp: Signature) -> None:
        if self.profile is None:
            return
        with self._folder() as folder:
            for marker in self._protected(folder, path, stamp):
                if not regular_file(marker):
                    marker.touch(exist_ok=False)
            # A protection marker makes any older receipt unusable, even after restart.

    def output_folder(self, path: Path, *, register: bool = False) -> bool:
        if self.profile is None:
            return False
        with self._folder() as folder:
            marker = folder / ("set-" + _token(str(path)))
            if register and not regular_file(marker):
                marker.touch(exist_ok=False)
            return regular_file(marker)

    def lookup(self, path: Path, stamp: Signature) -> Source | None:
        """Check authority before reading the contents of a destination conflict."""
        if self.profile is None or not stamp[1]:
            return None
        with self._folder() as folder:
            if any(regular_file(p) for p in self._protected(folder, path, stamp)):
                return None
            receipt = folder / (_token(str(path)) + ".json")
            if not regular_file(receipt):
                return None
            try:
                record = read_record(receipt, limit=1024)
                if (record.get("version") != 1 or record.get("library") != self.library_id
                        or record.get("signature") != list(stamp)):
                    return None
                digest = bytes.fromhex(str(record.get("digest")))
            except (ValueError, RecursionError):
                return None
            return Source(path, "", stamp, digest) if len(digest) == 32 else None

    def register(self, item: Source) -> None:
        if self.profile is None or not item.signature[1]:
            return
        with self._folder() as folder:
            if any(regular_file(p) for p in self._protected(folder, item.path, item.signature)):
                return
            receipt = folder / (_token(str(item.path)) + ".json")
            record = {"version": 1, "library": self.library_id,
                      "signature": list(item.signature), "digest": item.digest.hex()}
            write_record(receipt, record, replace=True)
