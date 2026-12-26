"""One confirmation, one posting and one cost sheet per job, including zero-yield runs."""

from collections import Counter
from datetime import date
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Batch, Machine, Material, estimate
from makerhub.domain.inventory import check_balance, whole
from makerhub.domain.production import (
    Actuals, Balance, Job, JobRecord, Quote, Resources, Use, Work, check_day, check_text, checked,
)
from makerhub.storage.costing import currency, insert_batch, read_batch
from makerhub.storage.database import transaction
from makerhub.storage.inventory import _balances, _place, touch
from makerhub.storage.recipes import Recipes, read_job, read_recipe
from makerhub.storage.resources import available, lock_currency, resources, stamp


def balances(db: Connection, catalog: Resources, job: Job, actual: Actuals, *, undo: bool) -> tuple[Balance, ...]:
    direction = -1 if undo else 1
    totals: Counter[tuple[str, str]] = Counter()
    for step in actual.steps:
        for use in step.uses:
            totals[use.material, use.location] += use.quantity
    changes = []
    remaining = {}
    for (mid, lid), count in totals.items():
        supply = catalog.supply(mid)
        change = -direction * count
        location = available(supply, lid, change)
        remaining[mid] = whole(remaining.get(mid, supply.total) + change, "Material total")
        changes.append(Balance(supply.profile.name, location.name, supply.profile.unit,
                               location.balance, location.balance + change))
    if actual.good:
        _place(db, job.location)
        places = _balances(db, job.product)
        output = next(p for p in places if p.id == job.location)
        after = check_balance(output.balance, direction * actual.good)
        check_balance(sum(p.balance for p in places), direction * actual.good)
        changes.append(Balance(job.product_name, output.name, "finished", output.balance, after))
    return tuple(changes)


def quote(db: Connection, job: Job, actual: Actuals) -> Quote:
    if job.sheet:
        raise CatalogError("This job is already complete.")
    if not db.exec_driver_sql("SELECT 1 FROM product WHERE id=? AND archived_at IS NULL", (job.product,)).first():
        raise CatalogError("Restore this product before completing the job.")
    actual.validate(job, read_recipe(db, job.recipe))
    catalog = resources(db)
    materials, machines = [], []
    for step in actual.steps:
        for use in step.uses:
            part = catalog.supply(use.material).profile
            materials.append(Material(part.name, checked(use.quantity, part.unit), part.unit, part.rate))
        if step.machine is not None:
            machine = catalog.machine(step.machine)
            whole(step.seconds, "Machine time in seconds", 1)
            machines.append(Machine(machine.name, step.seconds, machine.hourly, machine.inclusive,
                                    None if machine.inclusive else machine.watts, step.kwh_rate))
        elif step.kwh_rate is not None:
            raise CatalogError("Remove electricity charges from manual steps.")
    batch = Batch(actual.good, tuple(materials), tuple(machines), actual.labor, actual.consumables, actual.other)
    return Quote(job, actual, batch, catalog.currency, estimate(batch, catalog.currency),
                 balances(db, catalog, job, actual, undo=False))


def record(db: Connection, job: Job) -> JobRecord:
    if not job.sheet:
        raise CatalogError("Complete the job to view its record.")
    unit = currency(db)[0]
    batch = read_batch(db, job.sheet)
    work = []
    for wid, sid, machine, seconds, settings, line in db.exec_driver_sql("""
        SELECT w.id,w.step_id,w.machine_id,w.duration_s,w.settings,w.cost_line
        FROM job_step w JOIN recipe_step s ON s.id=w.step_id WHERE w.job_id=? ORDER BY s.ordinal
    """, (job.id,)):
        uses = tuple(Use(*row) for row in db.exec_driver_sql("""
            SELECT material_id,location_id,quantity FROM job_consumption WHERE job_step_id=? ORDER BY line_no
        """, (wid,)))
        rate = batch.machines[line-1].kwh_rate if line else None
        work.append(Work(sid, machine, seconds, settings or "", uses, rate))
    note, reversal = db.exec_driver_sql("""
        SELECT p.note,c.business_day || ' · ' || c.note FROM posting p LEFT JOIN posting c ON c.reverses=p.id
        WHERE p.id=?
    """, (job.id,)).one()
    actual = Actuals(job.good, job.rejected, tuple(work), batch.labor, batch.consumables, batch.other, note or "")
    return JobRecord(job, read_recipe(db, job.recipe), actual, batch, unit, estimate(batch, unit), reversal or "")


def _publish_steps(db: Connection, job: Job, actual: Actuals) -> None:
    material_line = machine_line = 0
    for step in actual.steps:
        wid = uuid4().hex
        if step.machine:
            machine_line += 1
        db.exec_driver_sql("INSERT INTO job_step VALUES (?,?,?,?,?,?,?)", (
            wid, job.id, step.step, step.machine, step.seconds, step.settings or None,
            machine_line if step.machine else None,
        ))
        for n, use in enumerate(step.uses, 1):
            material_line += 1
            movement = uuid4().hex
            db.exec_driver_sql("INSERT INTO material_movement VALUES (?,?,?,?,?,?,'job',NULL)",
                               (movement, job.id, material_line, use.material, use.location, -use.quantity))
            db.exec_driver_sql("INSERT INTO job_consumption VALUES (?,?,?,?,?,?,?)",
                               (wid, n, use.material, use.location, use.quantity, material_line, movement))


def _reverse_preview(db: Connection, job: Job) -> tuple[Balance, ...]:
    if not job.sheet or job.reversed:
        raise CatalogError("Only a completed job can be reversed once.")
    return balances(db, resources(db), job, record(db, job).actuals, undo=True)


class ProductionRecords(Recipes):
    def preview(self, jid: str, actual: Actuals) -> Quote:
        with transaction(self.db) as db:
            return quote(db, read_job(db, jid), actual)

    def complete(self, jid: str, actual: Actuals, expected: Quote | None) -> JobRecord:
        with transaction(self.db, write=True) as db:
            job = read_job(db, jid)
            if job.sheet:
                saved = record(db, job)
                if job.reversed or saved.actuals != actual:
                    raise CatalogError("This job was already completed. Check its record.")
                return saved
            review = quote(db, job, actual)
            if expected is not None and review != expected:
                raise CatalogError("Rates or balances changed. Review the job again.")
            now = touch(db, job.product, stamp(db, self.clock() // 1000))
            lock_currency(db, now)
            sid = insert_batch(db, job.product, now, review.currency.code, review.batch, review.estimate)
            db.exec_driver_sql("INSERT INTO posting VALUES (?,'job',?,?,?,?,NULL)",
                               (jid, job.day.isoformat(), now, f"Job {jid[:8]}", actual.note or None))
            _publish_steps(db, job, actual)
            if actual.good:
                db.exec_driver_sql("INSERT INTO stock_movement VALUES (?,?,1,?,?,?,'production',NULL)",
                                   (uuid4().hex, jid, job.product, job.location, actual.good))
            if db.exec_driver_sql("""
                UPDATE production_job SET good=?,rejected=?,sheet_id=?,posting_id=?
                WHERE id=? AND posting_id IS NULL
            """, (actual.good, actual.rejected, sid, jid, jid)).rowcount != 1:
                raise CatalogError("Already completed. Check the job record.")
            return record(db, read_job(db, jid))

    def record(self, jid: str) -> JobRecord:
        with transaction(self.db) as db:
            return record(db, read_job(db, jid))

    def reverse_preview(self, jid: str) -> tuple[Balance, ...]:
        with transaction(self.db) as db:
            return _reverse_preview(db, read_job(db, jid))

    def reverse(self, jid: str, note: str, day: date, expected: tuple[Balance, ...] | None) -> JobRecord:
        check_day(day)
        if not check_text(note).strip():
            raise CatalogError("Explain why the job is being reversed.")
        with transaction(self.db, write=True) as db:
            job = read_job(db, jid)
            current = _reverse_preview(db, job)
            if expected is not None and current != expected:
                raise CatalogError("Stock changed. Review the reversal again.")
            now = touch(db, job.product, stamp(db, self.clock() // 1000), correction=True)
            operation = uuid4().hex
            db.exec_driver_sql("INSERT INTO posting VALUES (?,'correction',?,?,?,?,?)",
                               (operation, day.isoformat(), now, f"Reverse job {jid[:8]}", note, jid))
            for table, field in (("material_movement", "material_id"), ("stock_movement", "product_id")):
                for original, line, item, location, delta in db.exec_driver_sql(
                    f"SELECT id,line_no,{field},location_id,delta FROM {table} WHERE posting_id=?", (jid,)
                ).all():
                    db.exec_driver_sql(f"INSERT INTO {table} VALUES (?,?,?,?,?,?,'reversal',?)",
                                       (uuid4().hex, operation, line, item, location, -delta, original))
            return record(db, read_job(db, jid))

    def use_estimate(self, jid: str) -> None:
        with transaction(self.db, write=True) as db:
            job = read_job(db, jid)
            if job.reversed or not job.good or record(db, job).estimate.unit is None:
                raise CatalogError("Choose a completed job with a known cost per good piece.")
            now = touch(db, job.product, self.clock() // 1000)
            db.exec_driver_sql("""
                INSERT INTO product_cost(product_id,mode,sheet_id,updated_at) VALUES (?,'estimate',?,?)
                ON CONFLICT(product_id) DO UPDATE SET mode='estimate',sheet_id=excluded.sheet_id,
                    updated_at=excluded.updated_at
            """, (job.product, job.sheet, now))
