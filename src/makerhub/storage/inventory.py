"""Transactional ledger. All stock is derived from immutable movements."""

import time
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError, key
from makerhub.domain.inventory import Entry, Movement, Place, Stock, check_balance
from makerhub.storage.database import DATABASE, transaction

_ENTRIES = """
    SELECT m.id, m.product_id, m.location_id, m.reason, m.delta, p.business_day, p.note,
           p.reference, m.reversal_of, p.id, p.posted_at, c.id IS NOT NULL, l.name,
           (p.kind='job' OR EXISTS (SELECT 1 FROM posting parent WHERE parent.id=p.reverses AND parent.kind='job')),
           p.kind IN ('sale','sale_return')
    FROM stock_movement m JOIN posting p ON p.id=m.posting_id
    JOIN location l ON l.id=m.location_id
    LEFT JOIN stock_movement c ON c.reversal_of=m.id
"""


def entries(db: Connection, clause: str = "", args: tuple[str, ...] = ()) -> Iterator[Entry]:
    query = _ENTRIES + clause + " ORDER BY p.posted_at,p.id,m.line_no"
    for row in db.exec_driver_sql(query, args):
        command = Movement(*row[1:5], date.fromisoformat(row[5]), row[6] or "", row[7] or "", *row[8:10])
        yield Entry(row[0], command, row[10], bool(row[11]), row[12], bool(row[13]), bool(row[14]))


def touch(db: Connection, pid: str, now: int, *, correction: bool = False) -> int:
    stamp = db.exec_driver_sql("""
        UPDATE product SET updated_at=max(updated_at+1,?)
        WHERE id=? AND (archived_at IS NULL OR ?) RETURNING updated_at
    """, (now, pid, int(correction))).scalar()
    if stamp is None:
        raise CatalogError("Restore the product before making this change.")
    return stamp


def _location(db: Connection, name: str) -> str:
    value = key(name)
    old = db.exec_driver_sql("SELECT id FROM location WHERE name_key=?", (value,)).scalar()
    if old:
        db.exec_driver_sql("UPDATE location SET archived_at=NULL WHERE id=?", (old,))
        return old
    lid = uuid4().hex
    db.exec_driver_sql("INSERT INTO location VALUES (?,?,?,NULL)", (lid, name, value))
    return lid


def _place(db: Connection, lid: str) -> None:
    if not db.exec_driver_sql("SELECT 1 FROM location WHERE id=? AND archived_at IS NULL", (lid,)).first():
        raise CatalogError("Choose an active stock location.")


def _balances(db: Connection, pid: str) -> tuple[Place, ...]:
    return tuple(Place(*r) for r in db.exec_driver_sql("""
        SELECT l.id,l.name,coalesce((SELECT sum(delta) FROM stock_movement INDEXED BY stock_product
            WHERE product_id=? AND location_id=l.id),0)
        FROM location l WHERE l.archived_at IS NULL ORDER BY l.name_key
    """, (pid,)))


class Ledger:
    def __init__(self, root: Path, clock: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.clock = clock

    def stock(self, pid: str) -> Stock:
        with transaction(self.db) as db:
            if not db.exec_driver_sql("SELECT 1 FROM product WHERE id=?", (pid,)).first():
                raise CatalogError("Choose a product.")
            pref = db.exec_driver_sql(
                "SELECT default_location_id,reorder_threshold FROM product_stock WHERE product_id=?", (pid,)
            ).first()
            places = _balances(db, pid)
            default = next(p.id for p in places if key(p.name) == "default")
            return Stock(places, pref[0] if pref else default, pref[1] if pref else None,
                         tuple(entries(db, " WHERE m.product_id=?", (pid,))))

    def location(self, name: str) -> str:
        with transaction(self.db, write=True) as db:
            return _location(db, name)

    def archive_location(self, lid: str) -> None:
        with transaction(self.db, write=True) as db:
            _place(db, lid)
            if db.exec_driver_sql("""
                SELECT 1 FROM location WHERE id=? AND (name_key='default'
                OR EXISTS (SELECT 1 FROM product_stock WHERE default_location_id=location.id)
                OR EXISTS (SELECT 1 FROM material_profile WHERE location_id=location.id)
                OR EXISTS (SELECT 1 FROM material_movement WHERE location_id=location.id
                           GROUP BY material_id HAVING sum(delta)<>0)
                OR EXISTS (SELECT 1 FROM production_job WHERE location_id=location.id AND posting_id IS NULL)
                OR EXISTS (SELECT 1 FROM stock_movement WHERE location_id=location.id
                           GROUP BY product_id HAVING sum(delta)<>0))
            """, (lid,)).first():
                raise CatalogError("Keep locations that hold stock, serve as a default or have planned jobs.")
            db.exec_driver_sql("UPDATE location SET archived_at=? WHERE id=?", (self.clock() // 1000, lid))

    def configure(self, pid: str, lid: str, threshold: int | None, *, by_name: bool = False) -> None:
        with transaction(self.db, write=True) as db:
            if by_name:
                lid = _location(db, lid)
            _place(db, lid)
            touch(db, pid, self.clock() // 1000)
            db.exec_driver_sql("""
                INSERT INTO product_stock VALUES (?,?,?) ON CONFLICT(product_id) DO UPDATE SET
                default_location_id=excluded.default_location_id, reorder_threshold=excluded.reorder_threshold
            """, (pid, lid, threshold))

    def post(self, move: Movement) -> str:
        with transaction(self.db, write=True) as db:
            old = next(entries(db, " WHERE p.id=?", (move.operation,)), None)
            if old:
                if old.production or old.sale or old.movement != move:
                    raise CatalogError("This operation was already used for a different movement.")
                return old.id
            if db.exec_driver_sql("SELECT 1 FROM posting WHERE id=?", (move.operation,)).first():
                raise CatalogError("This operation belongs to a different posting.")
            _place(db, move.location)
            original = None
            if move.reversal_of:
                original = next(entries(db, " WHERE m.id=?", (move.reversal_of,)), None)
                if (not original or original.production or original.sale
                        or original.reversed or original.movement.reversal_of
                        or original.movement.product != move.product or original.movement.location != move.location
                        or original.movement.delta != -move.delta):
                    raise CatalogError("Only a matching original movement can be reversed once.")
            if move.reason == "opening" and db.exec_driver_sql(
                "SELECT 1 FROM stock_movement WHERE product_id=? AND location_id=? LIMIT 1",
                (move.product, move.location),
            ).first():
                raise CatalogError("Opening must be first at this location. Use an adjustment.")
            balances = _balances(db, move.product)
            check_balance(next(p.balance for p in balances if p.id == move.location), move.delta)
            check_balance(sum(p.balance for p in balances), move.delta)
            last = db.exec_driver_sql("SELECT coalesce(max(posted_at),-1) FROM posting").scalar_one()
            stamp = touch(db, move.product, max(last + 1, self.clock() // 1000), correction=bool(original))
            db.exec_driver_sql("INSERT INTO posting VALUES (?,?,?,?,?,?,?)", (
                move.operation, "correction" if original else "manual", move.day.isoformat(), stamp,
                move.reference or None, move.note or None, original.movement.operation if original else None,
            ))
            mid = uuid4().hex
            db.exec_driver_sql("INSERT INTO stock_movement VALUES (?,?,1,?,?,?,?,?)", (
                mid, move.operation, move.product, move.location, move.delta, move.reason, move.reversal_of,
            ))
            return mid
