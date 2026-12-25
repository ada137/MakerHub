"""Database side of gallery operations. Only committed rows are visible."""

import json
import time
from collections.abc import Callable
from pathlib import Path

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError, Photo
from makerhub.domain.models import LibraryError, Problem
from makerhub.storage.database import DATABASE, transaction


def _check_product(db: Connection, pid: str, now: int) -> int:
    result = db.exec_driver_sql("""
        UPDATE product SET updated_at=max(updated_at+1,?) WHERE id=? AND archived_at IS NULL
        RETURNING updated_at
    """, (now, pid)).first()
    if not result:
        raise CatalogError("Restore the product before changing its photos.")
    return result[0]


def _photos(db: Connection, pid: str) -> tuple[Photo, ...]:
    rows = db.exec_driver_sql("""
        SELECT id, original_name, bytes, sha256, is_cover FROM product_image
        WHERE product_id=? AND removed_at IS NULL ORDER BY position
    """, (pid,))
    return tuple(Photo(row[0], pid, row[1], row[2], row[3], bool(row[4])) for row in rows)


class PhotoRecords:
    def __init__(self, root: Path, now_ns: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.now_ns = now_ns

    def list(self, pid: str) -> tuple[Photo, ...]:
        with transaction(self.db) as db:
            return _photos(db, pid)

    def validate_import(self, pid: str, photos: tuple[Photo, ...]) -> None:
        with transaction(self.db) as db:
            if not db.exec_driver_sql(
                "SELECT 1 FROM product WHERE id=? AND archived_at IS NULL", (pid,)
            ).first():
                raise CatalogError("Choose a current product before importing photos.")
            if db.exec_driver_sql(
                "SELECT 1 FROM product_image WHERE id IN (SELECT value FROM json_each(?)) LIMIT 1",
                (json.dumps([photo.id for photo in photos]),),
            ).first():
                raise CatalogError("This selection has already been imported. Review the files again.")

    def duplicates(self, digests: set[bytes]) -> set[bytes]:
        with transaction(self.db) as db:
            return {digest for digest in digests if db.exec_driver_sql(
                "SELECT 1 FROM product_image WHERE sha256=? LIMIT 1", (digest,)
            ).first()}

    def commit(self, op: str, pid: str, photos: tuple[Photo, ...]) -> None:
        with transaction(self.db, write=True) as db:
            self.commit_in(db, op, pid, photos)

    def commit_in(self, db: Connection, op: str, pid: str, photos: tuple[Photo, ...]) -> None:
        now = _check_product(db, pid, self.now_ns() // 1000)
        start = db.exec_driver_sql("""
            SELECT coalesce(max(position),-1)+1 FROM product_image
            WHERE product_id=? AND removed_at IS NULL
        """, (pid,)).scalar_one()
        db.exec_driver_sql("INSERT INTO file_commit VALUES (?,'image',?,?)", (op, len(photos), now))
        db.exec_driver_sql("""
            INSERT INTO product_image
            (id,product_id,commit_id,original_name,relative_path,bytes,sha256,position,created_at)
            VALUES (?,?,?,?,?,?,?,?,?)
        """, [(p.id, pid, op, p.name, p.relative_path, p.size, p.digest, start+i, now)
              for i, p in enumerate(photos)])

    def committed(self, op: str, pid: str, photos: tuple[Photo, ...]) -> bool:
        with transaction(self.db) as db:
            commit = db.exec_driver_sql("SELECT kind,item_count FROM file_commit WHERE id=?", (op,)).first()
            if not commit:
                for photo in photos:
                    if db.exec_driver_sql("SELECT 1 FROM product_image WHERE id=? OR relative_path=?",
                                          (photo.id, photo.relative_path)).first():
                        raise LibraryError(Problem.RECOVERY)
                return False
            actual = set(db.exec_driver_sql(
                "SELECT id,product_id,bytes,sha256 FROM product_image WHERE commit_id=?", (op,)
            ))
            if commit != ("image", len(photos)) or actual != {(p.id, pid, p.size, p.digest) for p in photos}:
                raise LibraryError(Problem.RECOVERY)
            return True

    def change(self, pid: str, photo_id: str, action: str) -> tuple[Photo, ...]:
        with transaction(self.db, write=True) as db:
            now = _check_product(db, pid, self.now_ns() // 1000)
            ids = [p.id for p in _photos(db, pid)]
            if photo_id not in ids:
                raise CatalogError("Select an available photo in this gallery.")
            if action == "cover":
                db.exec_driver_sql("UPDATE product_image SET is_cover=0 WHERE product_id=?", (pid,))
                db.exec_driver_sql("UPDATE product_image SET is_cover=1 WHERE id=?", (photo_id,))
            elif action == "remove":
                db.exec_driver_sql("UPDATE product_image SET removed_at=?,is_cover=0 WHERE id=?", (now, photo_id))
            elif action in {"earlier", "later"}:
                current = ids.index(photo_id)
                target = current + (-1 if action == "earlier" else 1)
                if not 0 <= target < len(ids):
                    raise CatalogError("This photo is already at the end of the gallery.")
                ids[current], ids[target] = ids[target], ids[current]
                offset = db.exec_driver_sql(
                    "SELECT max(position)+1 FROM product_image WHERE product_id=?", (pid,)
                ).scalar_one()
                db.exec_driver_sql("""
                    UPDATE product_image SET position=position+? WHERE product_id=? AND removed_at IS NULL
                """, (offset, pid))
                db.exec_driver_sql("UPDATE product_image SET position=? WHERE id=?", list(enumerate(ids)))
            else:
                raise CatalogError("Unknown gallery action.")
            return _photos(db, pid)
