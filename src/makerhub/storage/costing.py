"""Immutable input snapshots and the separately editable effective price selection."""

import time
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Batch, Costs, Currency, Estimate, Machine, Material
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.inventory import touch


def currency(db: Connection) -> tuple[Currency, bool]:
    code, digits, locked = db.exec_driver_sql(
        "SELECT code,minor_digits,locked_at IS NOT NULL FROM library_currency WHERE singleton=1"
    ).one()
    return Currency(code, digits), bool(locked)


def read_batch(db: Connection, sid: str) -> Batch:
    good, labor, consumables, other = db.exec_driver_sql(
        "SELECT good_units,labor,consumables,other FROM cost_sheet WHERE id=?", (sid,)
    ).one()
    materials = tuple(Material(*r) for r in db.exec_driver_sql("""
        SELECT label,quantity,price_unit,price_rate FROM cost_material WHERE sheet_id=? ORDER BY line_no
    """, (sid,)))
    machines = tuple(Machine(r[0], r[1], r[2], bool(r[3]), r[4], r[5]) for r in db.exec_driver_sql("""
        SELECT label,duration_s,hourly,includes_energy,power_w,kwh_rate
        FROM cost_machine WHERE sheet_id=? ORDER BY line_no
    """, (sid,)))
    return Batch(good, materials, machines, labor, consumables, other)


def insert_batch(db: Connection, pid: str, now: int, code: str, batch: Batch, result: Estimate) -> str:
    sid = uuid4().hex
    db.exec_driver_sql("INSERT INTO cost_sheet VALUES (?,?,?,?,?,?,?,?,?,?)", (
        sid, pid, code, batch.good, batch.labor, batch.consumables, batch.other, result.total, result.unit, now,
    ))
    for i, part in enumerate(batch.materials, 1):
        db.exec_driver_sql("INSERT INTO cost_material VALUES (?,?,?,?,?,?)",
                           (sid, i, part.label, part.quantity, part.price_unit, part.rate))
    for i, machine in enumerate(batch.machines, 1):
        db.exec_driver_sql("INSERT INTO cost_machine VALUES (?,?,?,?,?,?,?,?)", (
            sid, i, machine.label, machine.seconds, machine.hourly, int(machine.includes_energy),
            machine.watts, machine.kwh_rate,
        ))
    return sid


class CostRecords:
    def __init__(self, root: Path, clock: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.clock = clock

    def currency(self) -> tuple[Currency, bool]:
        with transaction(self.db) as db:
            return currency(db)

    def set_currency(self, unit: Currency) -> None:
        with transaction(self.db, write=True) as db:
            if currency(db)[1]:
                raise CatalogError("Currency is locked after the first monetary entry.")
            db.exec_driver_sql("UPDATE library_currency SET code=?, minor_digits=?", (unit.code, unit.digits))

    def costs(self, pid: str) -> Costs:
        with transaction(self.db) as db:
            unit = currency(db)[0]
            row = db.exec_driver_sql("""
                SELECT mode,manual,sale_price,sheet_id FROM product_cost WHERE product_id=?
            """, (pid,)).first()
            return Costs(unit, *row[:3], read_batch(db, row[3]) if row[3] else None) if row else Costs(unit)

    def save_costs(self, pid: str, costs: Costs) -> None:
        with transaction(self.db, write=True) as db:
            unit, locked = currency(db)
            if unit != costs.currency:
                raise CatalogError("Library currency changed. Reopen this product.")
            now = touch(db, pid, self.clock() // 1000)
            sid = db.exec_driver_sql("SELECT sheet_id FROM product_cost WHERE product_id=?", (pid,)).scalar()
            if sid and costs.batch is None:
                raise CatalogError("Keep the saved estimate when choosing a manual cost.")
            result = costs.validate()
            if costs.monetary and not locked:
                db.exec_driver_sql("UPDATE library_currency SET locked_at=?", (now,))
            if result and costs.batch and (not sid or read_batch(db, sid) != costs.batch):
                sid = insert_batch(db, pid, now, unit.code, costs.batch, result)
            db.exec_driver_sql("""
                INSERT INTO product_cost VALUES (?,?,?,?,?,?) ON CONFLICT(product_id) DO UPDATE SET
                mode=excluded.mode, manual=excluded.manual, sale_price=excluded.sale_price,
                sheet_id=excluded.sheet_id, updated_at=excluded.updated_at
            """, (pid, costs.mode, costs.manual, costs.sale, sid, now))
