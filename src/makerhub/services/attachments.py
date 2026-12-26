"""Review, import and maintain one library's managed files and read-only links."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from makerhub.domain.assets import (
    MAX_COUNT, MODES, ROLES, Asset, Batch, Meter, Payload, Review, Revision, Source, Update,
)
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError, Problem
from makerhub.services.exports import Exports, Output
from makerhub.domain.previews import Rendered
from makerhub.services.previews import Previews


class FileData(Protocol):
    def list(self, pid: str) -> tuple[Asset, ...]: ...
    def get(self, pid: str, aid: str) -> Asset: ...
    def revisions(self, pid: str, aid: str) -> tuple[Revision, ...]: ...
    def duplicates(self, digests: set[bytes]) -> set[bytes]: ...
    def commit(self, batch: Batch, sources: tuple[Source, ...], role: str, note: str,
               revision_of: str | None, snapshot_of: str | None) -> None: ...
    def committed(self, batch: Batch) -> bool: ...
    def select(self, pid: str, aid: str, rid: str) -> None: ...
    def relink(self, pid: str, aid: str, source: Source, accept_changed: bool) -> None: ...
    def classify(self, pid: str, aid: str, role: str, archived: bool) -> None: ...
    def link_paths(self) -> frozenset[Path]: ...


class Depot(Protocol):
    def review(self, paths: Sequence[Path], meter: Meter) -> Review: ...
    def state(self, asset: Asset, meter: Meter) -> str: ...
    def verify_link(self, source: Source, meter: Meter) -> None: ...
    def start(self, batch: Batch) -> None: ...
    def stage(self, batch: Batch, item: Payload, source: Source, meter: Meter) -> None: ...
    def promote(self, batch: Batch, item: Payload, meter: Meter) -> None: ...
    def interrupted(self) -> Batch | None: ...
    def reconcile(self, batch: Batch, committed: bool, staged: set[str]) -> None: ...
    def finish(self, batch: Batch) -> None: ...


class Attachments:
    def __init__(self, data: FileData, files: Depot, output: Output, previews: Previews) -> None:
        self.previews = previews
        self.data, self.files = data, files
        self.exports = Exports(data, output, self.require_active)
        self._closed = False
        self._blocked = False

    def close(self) -> None:
        self._closed = True

    def require_active(self) -> None:
        if self._closed:
            raise CatalogError("The previous library is closed.")
        if self._blocked:
            raise CatalogError("Reopen the library to check an interrupted operation. Preserve all copies.")

    def list(self, pid: str) -> tuple[Asset, ...]:
        self.require_active()
        return self.data.list(pid)

    def link_paths(self) -> frozenset[Path]:
        self.require_active()
        return self.data.link_paths()

    def preview(self, pid: str, aid: str, update: Update | None = None) -> Rendered:
        self.require_active()
        return self.previews.load(self.data.get(pid, aid), update)

    def review(self, paths: Sequence[Path], update: Update | None = None) -> Review:
        self.require_active()
        result = self.files.review(paths, Meter(update))
        known = self.data.duplicates({s.digest for s in result.accepted})
        rows = []
        for source in result.accepted:
            rows.append(replace(source, duplicate=source.digest in known))
            known.add(source.digest)
        return Review(tuple(rows), result.rejected)

    def import_files(self, pid: str, sources: Sequence[Source], *, mode: str = "managed",
                     role: str = "source", note: str = "", revision_of: str | None = None,
                     snapshot_of: str | None = None, update: Update | None = None) -> tuple[Asset, ...]:
        self.require_active()
        if not 1 <= len(sources) <= MAX_COUNT or mode not in MODES or role not in ROLES:
            raise CatalogError("Choose valid files, a role and an import mode.")
        sources = tuple(sources)
        if revision_of or snapshot_of:
            if len(sources) != 1 or mode != "managed" or (revision_of and snapshot_of):
                raise CatalogError("Choose a single managed file for this operation.")
            old = self.data.get(pid, revision_of or snapshot_of)
            role = old.role
            if revision_of and not old.current:
                raise CatalogError("Take a snapshot of a link before creating revisions.")
            if snapshot_of:
                if not old.path or old.path != sources[0].path or old.digest != sources[0].digest:
                    raise CatalogError("Review and accept the linked file change before taking a snapshot.")
                sources = (replace(sources[0], group=old.group),)
        items = tuple(Payload(revision_of or uuid4().hex, uuid4().hex if mode == "managed" else None,
                              s.size, s.digest) for s in sources)
        batch = Batch(uuid4().hex, pid, items)
        meter = Meter(update, len(items), sum(i.size for i in items) * (2 if mode == "managed" else 1))
        staged: set[str] = set()
        meter.tick()
        self.files.start(batch)
        try:
            for item, source in zip(items, sources, strict=True):
                self.files.stage(batch, item, source, meter)
                if item.revision:
                    staged.add(item.revision)
                meter.tick()
            for item in items:
                self.files.promote(batch, item, meter)
                meter.done += 1
                meter.tick()
            self.data.commit(batch, sources, role, note.strip(), revision_of, snapshot_of)
        except Exception:
            if not self._reconcile(batch, staged):
                raise
        else:
            try:
                self.files.finish(batch)
            except (OSError, LibraryError, ValueError, TypeError, KeyError, RecursionError) as exc:
                self._blocked = True
                raise CatalogError(
                    f"Files saved. Reopen the library to finish cleanup for import {batch.operation}."
                ) from exc
        added = {item.asset for item in items}
        return tuple(a for a in self.data.list(pid) if a.id in added)

    def rollback_batch(self, batch: Batch, staged: set[str]) -> bool:
        return self._reconcile(batch, staged)

    def recover(self) -> None:
        self.require_active()
        self._reconcile(None, set())

    def _reconcile(self, active: Batch | None, staged: set[str]) -> bool:
        try:
            batch = self.files.interrupted()
            if active and active != batch:
                raise LibraryError(Problem.RECOVERY)
            if batch is None:
                return False
            committed = self.data.committed(batch)
            self.files.reconcile(batch, committed, staged)
            self.files.finish(batch)
            return committed
        except Exception as exc:
            self._blocked = True
            raise LibraryError(Problem.RECOVERY) from exc

    def states(self, pid: str, update: Update | None = None) -> dict[str, str]:
        files = self.list(pid)
        meter = Meter(update, len(files), sum(a.size for a in files if not a.archived))
        result = {}
        for file in files:
            meter.tick()
            result[file.id] = "Archived" if file.archived else self.files.state(file, meter)
            meter.done += 1
        return result

    def revisions(self, pid: str, aid: str) -> tuple[Revision, ...]:
        self.require_active()
        return self.data.revisions(pid, aid)

    def select(self, pid: str, aid: str, rid: str, update: Update | None = None) -> None:
        self.require_active()
        file = self.data.get(pid, aid)
        rev = next((r for r in self.data.revisions(pid, aid) if r.id == rid), None)
        if not rev:
            raise CatalogError("Choose a revision of this file.")
        candidate = replace(file, current=rev, name=rev.name, size=rev.size, digest=rev.digest)
        if self.files.state(candidate, Meter(update, 1, rev.size)) != "Ready":
            raise CatalogError("Revision is missing, inaccessible or changed.")
        self.data.select(pid, aid, rid)

    def relink(self, pid: str, aid: str, source: Source, *, accept_changed: bool = False,
               update: Update | None = None) -> None:
        self.require_active()
        old = self.data.get(pid, aid)
        if not old.path:
            raise CatalogError("Choose a linked file.")
        if old.digest != source.digest and not accept_changed:
            raise CatalogError("Content differs. Confirm the new file before relinking.")
        self.files.verify_link(source, Meter(update, 1, source.size))
        self.data.relink(pid, aid, source, accept_changed)

    def classify(self, pid: str, aid: str, role: str, *, archived: bool = False) -> None:
        self.require_active()
        if role not in ROLES:
            raise CatalogError("Choose a file role.")
        self.data.classify(pid, aid, role, archived)
