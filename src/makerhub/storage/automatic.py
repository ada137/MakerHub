"""Pin a private destination and retire only verified files from the local inventory."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4
from zipfile import ZipFile

from makerhub.domain.assets import Meter, identity
from makerhub.domain.backup import Summary
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Library, LibraryError, Theme
from makerhub.domain.schedules import Copy, FolderChanged, Identity, Issue, Schedule, Target
from makerhub.integrations.publication import discard, locked_file
from makerhub.integrations.windows import hold_input, regular_file
from makerhub.storage import archive
from makerhub.storage.backups import Backups, directory_id, package_hash
from makerhub.storage.files import read_record, write_record
from makerhub.storage.schedule_records import Records

_MARKER = ".makerhub-automatic.json"


def _check(condition: bool) -> None:
    if not condition:
        raise FolderChanged(Issue.DESTINATION.message)


def _marker(target: Target, folder_id: Identity) -> dict[str, object]:
    return {"version": 1, "owner": target.owner, "token": target.token, "identity": list(folder_id)}


class AutomaticFiles:
    def __init__(self, packages: Backups) -> None:
        self.packages = packages
        self.records = Records(packages.profile)

    def select(self, library: Library, parent: Path) -> Target:
        with self.packages.destination(parent) as folder:
            if regular_file(folder / _MARKER):
                raise CatalogError("Choose a parent folder outside an automatic backup folder.")
            return Target(self.records.owner(library), folder, directory_id(folder), uuid4().hex,
                          library.location.root.name)

    @contextmanager
    def _folder(self, library: Library, target: Target, expected: Identity | None) -> Iterator[Identity]:
        # Only an explicit setup with a fresh token can create a directory. Never recreate a missing one.
        with ExitStack() as held:
            try:
                _check(target.owner == self.records.owner(library) and target.library_name == library.location.root.name)
                identity(target.token)
                parent = held.enter_context(self.packages.destination(target.parent))
                _check(parent == target.parent and directory_id(parent) == target.parent_id)
                if expected is None:
                    target.folder.mkdir()
                folder = held.enter_context(self.packages.destination(target.folder))
                actual = directory_id(folder)
                _check(folder == target.folder and bool(actual[1]))
                path = folder / _MARKER
                if expected is None:
                    write_record(path, _marker(target, actual))
                else:
                    _check(actual == expected)
                held.enter_context(hold_input(path))
                _check(read_record(path) == _marker(target, actual))
            except (OSError, LibraryError, ValueError, RecursionError) as exc:
                raise FolderChanged(Issue.DESTINATION.message) from exc
            yield actual

    def confirm(self, library: Library, target: Target, expected: Identity | None) -> Identity:
        with self._folder(library, target, expected) as folder_id:
            return folder_id

    def create(self, state: Schedule, summary: Summary, theme: Theme, meter: Meter) -> Copy:
        with self._folder(summary.library, state.target, state.folder_id):
            receipt = self.packages.create(summary, state.target.folder, theme, meter, automatic_id=state.folder_id)
            if receipt.automatic is None:
                raise CatalogError("Automatic backup verification was incomplete.")
            return receipt.automatic

    def retire(self, library: Library, state: Schedule, links: frozenset[Path], meter: Meter) -> None:
        # Never discover candidates by scanning a directory or trusting a filename alone.
        with self.records.held(library) as saved, self._folder(library, state.target, state.folder_id):
            _check(saved == state and state.enabled and state.verified is not None)
            folder = state.target.folder
            keep = state.policy.keep
            # Pin the new verified package while retiring older copies. A change between publication
            # and receipt persistence must not cost the owner the previous working backup.
            newest = state.copies[0]
            replacement = folder / newest.name
            with hold_input(replacement), replacement.open("rb") as stream:
                _check(_matches(replacement, newest) and package_hash(stream, meter) == newest.digest)
                for recent in state.copies[1:keep]:
                    _check(_matches(folder / recent.name, recent))
                for old in reversed(state.copies[keep:]):
                    path = folder / old.name
                    _check(path not in links and _matches(path, old))
                    with locked_file(path) as handle:
                        _check(directory_id(folder) == state.folder_id)
                        _check(_matches(path, old) and os.path.samestat(path.lstat(), os.fstat(handle.fileno())))
                        _check(package_hash(handle, meter) == old.digest)
                        _check(_automatic(handle, library, old))
                        meter.tick()
                        _check(_matches(path, old))
                        discard(handle)


def _matches(path: Path, copy: Copy) -> bool:
    if not regular_file(path):
        return False
    info = path.lstat()
    return (info.st_dev, info.st_ino) == copy.identity and info.st_size == copy.size


def _automatic(handle: BinaryIO, library: Library, copy: Copy) -> bool:
    # Validate the package kind too, so no manual or safety package can be selected.
    archive.index(handle)
    with ZipFile(handle) as package:
        info = json.loads(package.read(archive.MANIFEST))
    return (info["kind"] == "automatic" and info["library_uuid"] == library.location.library_id.hex
            and copy.name.endswith(f"-{identity(info['backup_uuid'])}.mhbackup"))
