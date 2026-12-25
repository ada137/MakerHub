"""Plan without writing. Stage each group and publish it in one catalog transaction."""

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Protocol
from uuid import uuid4

from makerhub.domain.assets import MAX_COUNT, Asset, Batch, Cancelled, Meter, Payload, Update
from makerhub.domain.catalog import Candidate, CatalogError, Photo, Product
from makerhub.domain.imports import (
    RESERVE, Cleanup, Entry, Outcome, Plan, Proposal, Report, Target, propose,
)
from makerhub.domain.models import LibraryError
from makerhub.domain.previews import SUPPORTED, byte_limit
from makerhub.services.attachments import Attachments
from makerhub.services.gallery import Gallery


class Records(Protocol):
    def inspect(self, plan: Plan) -> Plan: ...
    def available(self) -> int: ...
    def completed(self, token: str) -> Product | None: ...
    def commit(self, group: Proposal, batch: Batch, image_op: str, photos: tuple[Photo, ...]) -> Product: ...


class _InputError(CatalogError):
    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path.name} · {reason}")
        self.path = path


def _reason(exc: Exception) -> str:
    if isinstance(exc, FileNotFoundError):
        return "File missing. Restore the original and review again."
    return str(exc) if isinstance(exc, (CatalogError, LibraryError)) else "Check sources and write access."


class Imports:
    def __init__(self, records: Records, files: Attachments, gallery: Gallery) -> None:
        self.records, self.files, self.gallery = records, files, gallery
        self.closed = False
        self.blocked = False

    def _active(self) -> None:
        self.files.require_active()
        if self.closed or self.blocked:
            raise CatalogError("Reopen the library before importing files.")

    def scan(self, paths: Sequence[Path], mode: str, cleanup: Cleanup = Cleanup(),
             target: Target | None = None, update: Update | None = None) -> Plan:
        self._active()
        if not paths or len(paths) > MAX_COUNT:
            raise CatalogError("Select between one and 10,000 files or folders.")
        snapshot = self.files.files.review(paths, Meter(update))
        return self.records.inspect(propose(snapshot, mode, cleanup, target))

    def inspect(self, plan: Plan) -> tuple[Plan, int]:
        self._active()
        return self.records.inspect(plan), self.records.available()

    def retry(self, report: Report, update: Update | None = None) -> Plan:
        """Refresh only failed or unstarted inputs. Never expand an old folder again."""
        self._active()
        groups = [g for g in report.unfinished if not self.records.completed(g.token)]
        paths = [i.source.path for g in groups for i in g.active]
        review = self.files.files.review(paths, Meter(update))
        fresh = {s.path: s for s in review.accepted}
        rejected = {Path(p): why for p, why in review.rejected}
        result = []
        for g in groups:
            items = []
            for item in g.items:
                s = fresh.get(item.source.path)
                if s and item.action != "skip":
                    changed = item.source.digest != s.digest
                    item = replace(item, source=replace(s, group=item.source.group),
                                   action="add" if changed else item.action,
                                   photo=item.photo and not changed, problem="")
                elif item.action != "skip":
                    item = replace(item, problem=rejected.get(item.source.path, "Unavailable"))
                items.append(item)
            result.append(replace(g, items=tuple(items), token=uuid4().hex))
        return self.records.inspect(Plan(tuple(result)))

    def thumbnail(self, item: Entry, update: Update) -> bytes | None:
        """Read only the selected source. No cache or pending files during review."""
        self._active()
        s = item.source
        if item.image:
            return self.gallery.sample(s)
        link = Asset("", "", item.role, s.group, s.path, s.path.name, s.size, s.digest, None, False, None)
        if link.kind not in SUPPORTED or not 0 < link.size <= byte_limit(link.kind):
            return None
        meter = Meter(update, 1, s.size)
        meter.tick()
        previews = self.files.previews
        raw = previews.store.read(link, meter)
        return previews.render(raw, link.kind, False, meter).image

    def _photos(self, group: Proposal, pid: str, meter: Meter) -> tuple[Candidate, ...]:
        items = []
        for entry in group.active:
            if entry.photo:
                meter.tick()
                s = entry.source
                try:
                    self.gallery.sample(s)
                except (CatalogError, LibraryError, OSError, ValueError) as exc:
                    reason = "Check this image or remove the gallery copy."
                    raise _InputError(s.path, reason) from exc
                photo = Photo(uuid4().hex, pid, s.path.name, s.size, s.digest)
                items.append(Candidate(s.path, photo, s.signature, False))
        return tuple(items)

    def _publish(self, group: Proposal, meter: Meter) -> Product:
        self._active()
        if group.required + RESERVE > self.records.available():
            raise CatalogError("Insufficient free space.")
        pid = group.target.id if group.target else uuid4().hex
        rows = group.active
        photos = self._photos(group, pid, meter)
        items = tuple(Payload(uuid4().hex, uuid4().hex if group.mode == "managed" else None,
                              row.source.size, row.source.digest) for row in rows)
        batch = Batch(group.token, pid, items)
        image_op = uuid4().hex
        depot, images = self.files.files, self.gallery.depot
        staged: set[str] = set()
        staged_images: set[str] = set()
        files_started = images_started = False
        try:
            depot.start(batch)
            files_started = True
            if photos:
                images.start(image_op, pid, tuple(i.photo for i in photos))
                images_started = True
            for item, entry in zip(items, rows, strict=True):
                meter.tick()
                try:
                    depot.stage(batch, item, entry.source, meter)
                except Cancelled:
                    raise
                except (CatalogError, LibraryError, OSError) as exc:
                    raise _InputError(entry.source.path, _reason(exc)) from exc
                if item.revision:
                    staged.add(item.revision)
            for image in photos:
                meter.tick()
                try:
                    images.stage(image_op, image)
                except (CatalogError, LibraryError, OSError) as exc:
                    raise _InputError(image.source, _reason(exc)) from exc
                staged_images.add(image.photo.id)
            for n, item in enumerate(items):
                meter.tick()
                depot.promote(batch, item, meter)
                if n + 1 < len(items):
                    meter.done += 1
            for image in photos:
                meter.tick()
                images.promote(image_op, image.photo)
            meter.tick()
            product = self.records.commit(group, batch, image_op, tuple(i.photo for i in photos))
        except Exception:
            try:
                if images_started:
                    self.gallery.rollback_batch(image_op, staged_images)
                if files_started and self.files.rollback_batch(batch, staged):
                    saved = self.records.completed(group.token)
                    if saved:
                        return saved
            except Exception:
                self.blocked = True
                raise CatalogError("Reopen the library to reconcile this group. Check its ID before retrying.")
            raise
        try:
            if photos:
                images.finish(image_op)
            depot.finish(batch)
        except (OSError, LibraryError, CatalogError):
            # Records are durable. Never retry a committed group as a new product.
            self.blocked = True
        return product

    def run(self, plan: Plan, *, confirm_images: bool = False, update: Update | None = None) -> Report:
        self._active()
        if not plan.groups or sum(len(g.items) for g in plan.groups) > MAX_COUNT:
            raise CatalogError("Review up to 10,000 files at a time.")
        if len({g.token for g in plan.groups}) != len(plan.groups):
            raise CatalogError("Each proposal must be unique.")
        if not confirm_images and any(i.photo for g in plan.groups for i in g.active):
            raise CatalogError("Confirm the extra managed gallery copies.")
        reviewed, free = self.inspect(plan)
        reviewed.validate()
        if reviewed.required > free:
            raise CatalogError("Insufficient free space for this selection.")
        meter = Meter(update, sum(len(g.active) for g in reviewed.groups),
                      sum(i.source.size * (2 if g.mode == "managed" else 1)
                          for g in reviewed.groups for i in g.active))
        results = []
        stopped = False
        for group in reviewed.groups:
            if not group.active:
                results.append(Outcome(group, "Skipped", "No files selected"))
                continue
            end = meter.done + len(group.active)
            if stopped or self.blocked:
                results.append(Outcome(group, "Pending", "Not started"))
                continue
            try:
                meter.tick()
                existing = self.records.completed(group.token)
                product = existing or self._publish(group, meter)
                state = "Already saved" if existing else "Updated" if group.target else "Created"
                message = product.display_id + (" · Reopen to finish cleanup" if self.blocked else "")
                results.append(Outcome(group, state, message, product))
            except Cancelled:
                results.append(Outcome(group, "Cancelled", "No changes saved for this group"))
                stopped = True
            except Exception as exc:
                message = _reason(exc)
                failed = exc.path if isinstance(exc, _InputError) else None
                results.append(Outcome(group, "Failed", message, failed_file=failed))
            meter.done = end
        return Report(tuple(results))
