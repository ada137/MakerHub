"""File metadata and revision transactions for a locked library."""

import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from sqlalchemy import Connection

from makerhub.domain.assets import Asset, Batch, Payload, Revision, Source, managed_path
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError, Problem
from makerhub.storage.database import DATABASE, check_pointers, transaction

_SELECT = """
    SELECT a.*,r.id AS rid,r.revision_no,r.original_name,r.bytes,r.sha256,r.note,
           r.created_at AS revision_created,r.relative_path
    FROM asset a LEFT JOIN asset_current c ON c.asset_id=a.id
    LEFT JOIN asset_revision r ON r.asset_id=a.id AND r.id=c.revision_id
"""


def _revision(row: Mapping[str, Any]) -> Revision:
    return Revision(row["rid"], row["revision_no"], row["original_name"], row["bytes"],
                    row["sha256"], row["note"] or "", row["revision_created"])


def _asset(row: Mapping[str, Any]) -> Asset:
    if row["mode"] == "link":
        path = Path(row["external_path"])
        name, size, digest, current = path.name, row["observed_bytes"], row["observed_sha256"], None
    else:
        current = _revision(row)
        if row["relative_path"] != managed_path(row["product_id"], row["id"], current.id):
            raise LibraryError(Problem.DAMAGED)
        path, name, size, digest = None, current.name, current.size, current.digest
    return Asset(row["id"], row["product_id"], row["role"], row["group_path"] or "", path,
                 name, size, digest, current, row["archived_at"] is not None, row["snapshot_of"])


def _require(db: Connection, pid: str, aid: str, mode: str | None = None, *,
             allow_archived: bool = False) -> Asset:
    row = db.exec_driver_sql(_SELECT + " WHERE a.product_id=? AND a.id=?", (pid, aid)).mappings().first()
    if not row or (mode and row["mode"] != mode) or (row["archived_at"] is not None and not allow_archived):
        raise CatalogError("Choose an available file from this product.")
    return _asset(row)


def _insert_revision(db: Connection, batch: Batch, item: Payload, source: Source, note: str, now: int) -> None:
    assert item.revision is not None
    relative = managed_path(batch.product, item.asset, item.revision)
    db.exec_driver_sql("""
        INSERT INTO asset_revision(id,asset_id,commit_id,revision_no,original_name,relative_path,
                                   bytes,sha256,note,created_at)
        SELECT ?,?,?,coalesce(max(revision_no),0)+1,?,?,?,?,?,?
        FROM asset_revision WHERE asset_id=?
    """, (item.revision, item.asset, batch.operation, source.path.name, relative, item.size,
          item.digest, note or None, now, item.asset))
    db.exec_driver_sql("""
        INSERT INTO asset_current VALUES (?,?)
        ON CONFLICT(asset_id) DO UPDATE SET revision_id=excluded.revision_id
    """, (item.asset, item.revision))


class AssetRecords:
    def __init__(self, root: Path, now_ns: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.now_ns = now_ns

    def _touch(self, db: Connection, pid: str) -> int:
        now = db.exec_driver_sql("""
            UPDATE product SET updated_at=max(updated_at+1,?) WHERE id=? AND archived_at IS NULL
            RETURNING updated_at
        """, (self.now_ns() // 1000, pid)).scalar()
        if now is None:
            raise CatalogError("Restore the product before changing its files.")
        return now

    def list(self, pid: str) -> tuple[Asset, ...]:
        with transaction(self.db) as db:
            rows = db.exec_driver_sql(_SELECT + """
                WHERE a.product_id=? ORDER BY a.archived_at IS NOT NULL,a.created_at,a.group_path,
                coalesce(r.original_name,a.external_path),a.id
            """, (pid,)).mappings()
            return tuple(_asset(row) for row in rows)

    def get(self, pid: str, aid: str) -> Asset:
        with transaction(self.db) as db:
            return _require(db, pid, aid)

    def revisions(self, pid: str, aid: str) -> tuple[Revision, ...]:
        with transaction(self.db) as db:
            _require(db, pid, aid, "managed")
            rows = db.exec_driver_sql("""
                SELECT *,id AS rid,created_at AS revision_created FROM asset_revision
                WHERE asset_id=? ORDER BY revision_no DESC
            """, (aid,)).mappings()
            return tuple(_revision(row) for row in rows)

    def duplicates(self, digests: set[bytes]) -> set[bytes]:
        with transaction(self.db) as db:
            return {d for d in digests if db.exec_driver_sql("""
                SELECT 1 FROM asset_revision WHERE sha256=?
                UNION ALL SELECT 1 FROM asset WHERE observed_sha256=?
                UNION ALL SELECT 1 FROM product_image WHERE sha256=? LIMIT 1
            """, (d, d, d)).first()}

    def link_paths(self) -> frozenset[Path]:
        with transaction(self.db) as db:
            rows = db.exec_driver_sql("SELECT external_path FROM asset WHERE mode='link'")
            return frozenset(Path(row[0]) for row in rows)

    def commit(self, batch: Batch, sources: tuple[Source, ...], role: str, note: str,
               revision_of: str | None, snapshot_of: str | None) -> None:
        with transaction(self.db, write=True) as db:
            self.commit_in(db, batch, sources, (role,) * len(sources), note, revision_of, snapshot_of)

    def commit_in(self, db: Connection, batch: Batch, sources: tuple[Source, ...],
                  roles: tuple[str, ...], note: str = "", revision_of: str | None = None,
                  snapshot_of: str | None = None) -> None:
        pid = batch.product
        now = self._touch(db, pid)
        if revision_of:
            _require(db, pid, revision_of, "managed")
        if snapshot_of:
            linked = _require(db, pid, snapshot_of, "link")
            if linked.path != sources[0].path or linked.digest != sources[0].digest:
                raise CatalogError("Review and accept the linked file change before taking a snapshot.")
        db.exec_driver_sql("INSERT INTO file_commit VALUES (?,'asset',?,?)",
                           (batch.operation, len(batch.items), now))
        for item, source, role in zip(batch.items, sources, roles, strict=True):
            if not revision_of:
                external = ((str(source.path), item.size, item.digest, now) if not item.revision
                            else (None, None, None, None))
                db.exec_driver_sql("""
                    INSERT INTO asset(id,product_id,commit_id,role,mode,group_path,external_path,
                                      observed_bytes,observed_sha256,observed_at,snapshot_of,created_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                """, (item.asset, pid, batch.operation, role, "managed" if item.revision else "link",
                      source.group or None, *external, snapshot_of, now))
            if item.revision:
                _insert_revision(db, batch, item, source, note, now)
        check_pointers(db)

    def committed(self, batch: Batch) -> bool:
        with transaction(self.db) as db:
            check_pointers(db)
            commit = db.exec_driver_sql(
                "SELECT kind,item_count FROM file_commit WHERE id=?", (batch.operation,)
            ).first()
            if not commit:
                for item in batch.items:
                    if item.revision:
                        path = managed_path(batch.product, item.asset, item.revision)
                        found = db.exec_driver_sql("SELECT 1 FROM asset_revision WHERE id=? OR relative_path=?",
                                                   (item.revision, path)).first()
                    else:
                        found = db.exec_driver_sql("SELECT 1 FROM asset WHERE id=?", (item.asset,)).first()
                    if found:
                        raise LibraryError(Problem.RECOVERY)
                return False
            actual = set(db.exec_driver_sql("""
                SELECT a.product_id,a.id,r.id,r.bytes,r.sha256,r.relative_path
                FROM asset_revision r JOIN asset a ON a.id=r.asset_id WHERE r.commit_id=?
                UNION ALL
                SELECT product_id,id,NULL,observed_bytes,observed_sha256,NULL
                FROM asset WHERE mode='link' AND commit_id=?
            """, (batch.operation, batch.operation)))
            expected = {(batch.product, p.asset, p.revision, p.size, p.digest,
                         managed_path(batch.product, p.asset, p.revision) if p.revision else None)
                        for p in batch.items}
            if commit != ("asset", len(batch.items)) or actual != expected:
                raise LibraryError(Problem.RECOVERY)
            return True

    def select(self, pid: str, aid: str, rid: str) -> None:
        with transaction(self.db, write=True) as db:
            self._touch(db, pid)
            _require(db, pid, aid, "managed")
            changed = db.exec_driver_sql("""
                UPDATE asset_current SET revision_id=? WHERE asset_id=?
                AND EXISTS (SELECT 1 FROM asset_revision WHERE asset_id=? AND id=?)
            """, (rid, aid, aid, rid))
            if changed.rowcount != 1:
                raise CatalogError("The selected revision belongs to a different file.")
            check_pointers(db)

    def relink(self, pid: str, aid: str, source: Source, accept_changed: bool) -> None:
        with transaction(self.db, write=True) as db:
            now = self._touch(db, pid)
            old = _require(db, pid, aid, "link")
            if old.digest != source.digest and not accept_changed:
                raise CatalogError("Content differs. Confirm the new file before relinking.")
            db.exec_driver_sql("""
                UPDATE asset SET external_path=?,observed_bytes=?,observed_sha256=?,observed_at=? WHERE id=?
            """, (str(source.path), source.size, source.digest, now, aid))

    def classify(self, pid: str, aid: str, role: str, archived: bool) -> None:
        with transaction(self.db, write=True) as db:
            now = self._touch(db, pid)
            _require(db, pid, aid, allow_archived=True)
            db.exec_driver_sql("UPDATE asset SET role=?,archived_at=? WHERE id=?",
                               (role, now if archived else None, aid))
