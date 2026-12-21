"""Copy-first upgrades. Only switch a verified database under the library lock."""

import hashlib
import shutil
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from uuid import UUID, uuid4

from makerhub.domain.models import Library, LibraryError, Problem
from makerhub.integrations.windows import hold_directory, regular_file
from makerhub.storage.database import DATABASE, Schema, check_files, connect
from makerhub.storage.files import read_record, write_record

PENDING = "upgrade.pending"


def _digest(path: Path) -> str:
    check_files(path)
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def reconcile(library: Library, schema: Schema) -> None:
    root = library.location.root
    pending = root / PENDING
    if not regular_file(pending):
        return
    try:
        record = read_record(pending)
        token = UUID(hex=str(record["operation"])).hex
        current = (library.revision, _digest(root / DATABASE))
        expected = ((record["old"], record["original_hash"]), (record["new"], record["candidate_hash"]))
        if (record["library"] != library.location.library_id.hex or current not in expected
                or record["old"] not in schema.revisions or record["new"] not in schema.revisions):
            raise LibraryError(Problem.RECOVERY)
        directory = root / "recovery"
        with hold_directory(directory), hold_directory(directory / token):
            snapshot = directory / token / "before.sqlite3"
            if _digest(snapshot) != record["snapshot_hash"]:
                raise LibraryError(Problem.RECOVERY)
            # Archive the known operation record without deleting either copy.
            pending.rename(directory / token / "resolved.json")
    except (OSError, ValueError, KeyError, RecursionError, LibraryError) as exc:
        raise LibraryError(Problem.RECOVERY) from exc


def upgrade(library: Library, schema: Schema) -> Library:
    root = library.location.root
    live = root / DATABASE
    if shutil.disk_usage(root).free < live.stat().st_size * 3 + 1024 * 1024:
        raise LibraryError(Problem.SPACE)
    original_hash = _digest(live)
    directory = root / "recovery"
    directory.mkdir(exist_ok=True)
    with hold_directory(directory):
        operation = directory / uuid4().hex
        operation.mkdir()
        with hold_directory(operation):
            snapshot = operation / "before.sqlite3"
            candidate = operation / "candidate.sqlite3"
            snapshot.touch(exist_ok=False)
            with closing(connect(live)) as source, closing(connect(snapshot, write=True)) as target:
                source.backup(target)
            if schema.inspect(snapshot, library.location) != library:
                raise LibraryError(Problem.RECOVERY)
            with snapshot.open("rb") as src, candidate.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            schema.upgrade_copy(candidate)
            expected = replace(library, revision=schema.head)
            if schema.inspect(candidate, library.location) != expected or _digest(live) != original_hash:
                raise LibraryError(Problem.RECOVERY)
            write_record(root / PENDING, {
                "operation": operation.name,
                "library": library.location.library_id.hex,
                "old": library.revision, "new": schema.head,
                "original_hash": original_hash, "candidate_hash": _digest(candidate),
                "snapshot_hash": _digest(snapshot),
            })
            candidate.replace(live)

    reopened = schema.inspect(live, library.location)
    if reopened != expected:
        raise LibraryError(Problem.RECOVERY)
    reconcile(reopened, schema)
    return reopened
