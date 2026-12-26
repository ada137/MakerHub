"""MakerHub package v1. Read only names that can be derived from application records."""

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
from typing import BinaryIO
from uuid import UUID, uuid4
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from makerhub.domain.assets import MAX_BYTES, Meter, identity
from makerhub.domain.backup import (
    ENTRY_LIMIT, HEAD, SUPPORTED, MANIFEST_LIMIT, PAYLOAD_LIMIT, RESERVE, VERSION, Contents, Member, Package,
)
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Theme
from makerhub.integrations.windows import hold_input
from makerhub.storage.database import DATABASE
from makerhub.storage.files import inside
from makerhub.storage.inspection import inspect_database, require
from makerhub.storage.transfers import CHUNK

MANIFEST = "manifest.json"
MARKER = "makerhub.json"
PREFERENCES = "preferences.json"
_METADATA = {MARKER, PREFERENCES, DATABASE, MANIFEST}
_NAME = re.compile(r"(?:images/(?:[0-9a-f]{32}/){2}|assets/(?:[0-9a-f]{32}/){3})original")
_DIRECTORY_LIMIT = 64 * 1024**2


def encoded(record: object) -> bytes:
    return json.dumps(record, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _member(name: str, data: bytes) -> Member:
    return Member(name, len(data), hashlib.sha256(data).hexdigest())


def _manifest(library: UUID, token: str, created: str, kind: str, version: str,
              content: Contents, metadata: tuple[Member, ...], revision: str = HEAD) -> bytes:
    return encoded({
        "format": "MakerHub", "version": 1, "backup_uuid": token, "kind": kind, "created_utc": created,
        "app_version": version, "library_uuid": library.hex, "layout": 1, "revision": revision,
        "counts": dict(content.counts),
        "excluded_links": [{"asset_id": aid, "name": label} for aid, label in content.links],
        "payloads": [{"name": m.name, "bytes": m.size, "sha256": m.digest}
                     for m in sorted((*metadata, *content.files))],
    })


def _copy(name: str, source: BinaryIO, size: int, meter: Meter, target: BinaryIO | None) -> Member:
    digest = hashlib.sha256()
    remaining = size
    while remaining:
        block = source.read(min(remaining, CHUNK))
        require(bool(block))
        if target is not None and target.write(block) != len(block):
            raise CatalogError("Copy was incomplete. Check free space and retry.")
        digest.update(block)
        remaining -= len(block)
        meter.tick(len(block))
    require(not source.read(1))
    meter.done += 1
    meter.tick()
    return Member(name, size, digest.hexdigest())


def _add(archive: ZipFile, name: str, path: Path, meter: Meter) -> Member:
    with hold_input(path) as info, path.open("rb") as source:
        with archive.open(name, "w", force_zip64=True) as target:
            return _copy(name, source, info.st_size, meter, target)


def write(handle: BinaryIO, root: Path, snapshot: Path, uid: UUID, contents: Contents,
          theme: Theme, kind: str, meter: Meter) -> str:
    token = uuid4().hex
    created = datetime.now(timezone.utc).isoformat()
    prefs = encoded({"version": 1, "theme": theme.value})
    with ZipFile(handle, "w", compression=ZIP_STORED, allowZip64=True) as archive:
        marker = _add(archive, MARKER, root / MARKER, meter)
        database = _add(archive, DATABASE, snapshot, meter)
        archive.writestr(PREFERENCES, prefs)
        for file in contents.files:
            *folders, leaf = file.name.split("/")
            with inside(root, *folders) as parent:
                require(_add(archive, file.name, parent / leaf, meter) == file)
        raw = _manifest(uid, token, created, kind, VERSION, contents,
                        (marker, database, _member(PREFERENCES, prefs)))
        require(len(raw) <= MANIFEST_LIMIT)
        archive.writestr(MANIFEST, raw)
    handle.flush()
    os.fsync(handle.fileno())
    handle.seek(0)
    return token


def _bounds(handle: BinaryIO) -> int:
    """Bound allocation before ZipFile builds its central directory in memory."""
    length = handle.seek(0, os.SEEK_END)
    require(22 <= length <= PAYLOAD_LIMIT + MANIFEST_LIMIT + 2 * _DIRECTORY_LIMIT)
    handle.seek(-22, os.SEEK_END)
    sig, disk, start, n, count, size, offset, comment = struct.unpack("<4s4H2IH", handle.read(22))
    require(sig == b"PK\x05\x06" and disk == start == comment == 0 and n == count)
    end = length - 22
    if end >= 76:
        handle.seek(end - 20)
        locator = handle.read(20)
        if locator[:4] == b"PK\x06\x07":
            _, disk, position, disks = struct.unpack("<4sIQI", locator)
            require(disk == 0 and disks == 1 and position == end - 76)
            handle.seek(position)
            sig, record, _, _, disk, start, n, count, size, offset = struct.unpack("<4sQ2H2I4Q", handle.read(56))
            require(sig == b"PK\x06\x06" and record == 44 and n == count and disk == start == 0)
            end = position
    require(4 <= count <= ENTRY_LIMIT and size <= _DIRECTORY_LIMIT and offset + size == end)
    handle.seek(offset)
    for _ in range(count):
        raw = handle.read(46)
        require(len(raw) == 46 and raw[:4] == b"PK\x01\x02")
        name, extra, comment = struct.unpack_from("<HHH", raw, 28)
        require(0 < name < 160 and extra <= 32 and not comment)
        handle.seek(name + extra, os.SEEK_CUR)
    require(handle.tell() == end)
    return count


def _check(info: ZipInfo) -> None:
    name = info.orig_filename
    require(name == info.filename and bool(name in _METADATA or _NAME.fullmatch(name)))
    require(info.flag_bits == 0 and info.compress_type == ZIP_STORED and info.file_size == info.compress_size)
    require(stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG) and not info.external_attr & 0x410)
    limit = {MANIFEST: MANIFEST_LIMIT, MARKER: 65536, PREFERENCES: 1024, DATABASE: PAYLOAD_LIMIT}
    require(0 <= info.file_size <= limit.get(name, MAX_BYTES))


def index(handle: BinaryIO) -> int:
    """Preflight. These claims are used only for a space check before verification."""
    count = _bounds(handle)
    with ZipFile(handle, "r") as archive:
        names: set[str] = set()
        size = 0
        require(len(archive.infolist()) == count)
        for item in archive.infolist():
            _check(item)
            require(item.filename not in names)
            names.add(item.filename)
            if item.filename != MANIFEST:
                size += item.file_size
        require(_METADATA <= names and size <= PAYLOAD_LIMIT)
        return archive.getinfo(DATABASE).file_size


def _receive(archive: ZipFile, name: str, folder: Path | None, meter: Meter) -> Member:
    info = archive.getinfo(name)
    with archive.open(info) as source:
        if folder is None:
            return _copy(name, source, info.file_size, meter, None)
        *parts, leaf = name.split("/")
        with inside(folder, *parts, create=True) as parent, (parent / leaf).open("xb") as target:
            member = _copy(name, source, info.file_size, meter, target)
            target.flush()
            os.fsync(target.fileno())
            return member


def verify(handle: BinaryIO, work: Path, meter: Meter, *, restore: bool = False) -> Package:
    index(handle)
    with ZipFile(handle, "r") as archive:
        meter.count = max(meter.count, len(archive.infolist()) - 3)
        if restore:
            meter.count = 2 * meter.count + 1
            meter.size *= 2
        raw = archive.read(MANIFEST)
        record = json.loads(raw.decode("utf-8"))
        require(isinstance(record, dict))
        uid = UUID(hex=identity(record["library_uuid"]))
        token = identity(record["backup_uuid"])
        kind, created, version = record["kind"], record["created_utc"], record["app_version"]
        require(kind in ("manual", "safety", "automatic") and record["revision"] in SUPPORTED)
        revision = record["revision"]
        require(datetime.fromisoformat(created).tzinfo == timezone.utc)
        require(bool(re.fullmatch(r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}", version)))
        prefs = archive.read(PREFERENCES)
        saved = json.loads(prefs.decode("utf-8"))
        require(isinstance(saved, dict))
        theme = Theme(saved["theme"])
        require(prefs == encoded({"version": 1, "theme": theme.value}))
        marker = archive.read(MARKER)
        expected = {"format": "MakerHub", "layout": 1, "library_id": uid.hex}
        require(marker == (json.dumps(expected, indent=2) + "\n").encode())
        db = _receive(archive, DATABASE, work, meter)
        contents = inspect_database(work / DATABASE, uid, meter, revision)
        metadata = (_member(MARKER, marker), db, _member(PREFERENCES, prefs))
        # Comparing canonical bytes rejects extra keys, duplicate JSON names and forged counts.
        require(raw == _manifest(uid, token, created, kind, version, contents, metadata, revision))
        require(set(archive.namelist()) == _METADATA | {f.name for f in contents.files})
        for item in contents.files:
            require(_receive(archive, item.name, work if restore else None, meter) == item)
        if restore:
            with (work / MARKER).open("xb") as output:
                output.write(marker)
                output.flush()
                os.fsync(output.fileno())
        required = sum(m.size for m in (*contents.files, *metadata)) + RESERVE
        return Package(uid, token, kind, created, theme, contents, required, hashlib.sha256(raw).hexdigest(),
                       db, metadata[0], revision)


def verify_staged(root: Path, package: Package, meter: Meter) -> None:
    """Read back the bytes on the target volume before making the folder available."""
    for expected in (package.database, package.marker, *package.contents.files):
        *parts, leaf = expected.name.split("/")
        with inside(root, *parts) as parent:
            with hold_input(parent / leaf) as info, (parent / leaf).open("rb") as stream:
                require(info.st_size == expected.size)
                require(_copy(expected.name, stream, expected.size, meter, None) == expected)
