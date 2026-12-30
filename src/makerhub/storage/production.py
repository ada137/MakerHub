"""Review and commit only unsaved output and actual material consumption."""

from collections import Counter
from dataclasses import replace
from datetime import date
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import estimate
from makerhub.domain.job_costs import UNKNOWN, inputs, normalize, priced_cost
from makerhub.domain.inventory import check_balance, whole
from makerhub.domain.production import (
    Actuals, Balance, CostReview, Job, JobRecord, Plan, Progress, Quote, Resources, Use, Work, check_day, check_text,
    operation_id,
)
from makerhub.storage.costing import currency, insert_batch, read_batch
from makerhub.storage.database import transaction
from makerhub.storage.inventory import _balances, _place, touch
from makerhub.storage.job_costs import adoption_sheet, append_cost, history, require_tracking, review_cost
from makerhub.storage.recipes import Recipes, check_plan, insert_plan, read_job, read_recipe, settings
from makerhub.storage.resources import available, lock_currency, resources, stamp


def output_balance(db: Connection, job: Job, delta: int) -> Balance:
    _place(db, job.location)
    places = _balances(db, job.product)
    output = next(p for p in places if p.id == job.location)
    after = check_balance(output.balance, delta)
    check_balance(sum(p.balance for p in places), delta)
    return Balance(job.product_name, output.name, "finished", output.balance, after)


def post_output(db: Connection, job: Job, operation: str, delta: int) -> None:
    if delta:
        db.exec_driver_sql("INSERT INTO stock_movement VALUES (?,?,1,?,?,?,?,NULL)",
                           (uuid4().hex, operation, job.product, job.location, delta,
                            "production" if delta > 0 else "adjustment"))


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
    delta = -actual.good if undo else job.difference(actual.good, actual.rejected, actual.note)
    if delta:
        changes.append(output_balance(db, job, delta))
    return tuple(changes)


def draft(db: Connection, plan: Plan, jid: str) -> Job:
    operation_id(jid)
    check_plan(db, plan, direct=True)
    name = db.exec_driver_sql("SELECT name FROM product WHERE id=? AND archived_at IS NULL", (plan.product,)).scalar()
    if name is None:
        raise CatalogError("Choose an unarchived product.")
    title = read_recipe(db, plan.recipe).title if plan.recipe else "No recipe"
    place = db.exec_driver_sql("SELECT name FROM location WHERE id=?", (plan.location,)).scalar_one()
    return Job(jid, plan.product, name, plan.recipe, title, plan.day, plan.planned, plan.location,
               place, None, None, None, False, notes=plan.notes)


def quote(db: Connection, job: Job, actual: Actuals, *, direct: bool = False,
          day: date | None = None) -> Quote:
    if day is not None:
        check_day(day)
    job.require_active()
    if not db.exec_driver_sql("SELECT 1 FROM product WHERE id=? AND archived_at IS NULL", (job.product,)).first():
        raise CatalogError("Restore this product before completing the job.")
    rules = settings(db)
    if direct and not rules.allow_direct:
        raise CatalogError("Recording without planning is disabled in Production settings.")
    actual = normalize(actual, rules.track_costs)
    actual.validate(job, read_recipe(db, job.recipe) if job.recipe else None, rules)
    catalog = resources(db)
    batch = inputs(catalog, actual)
    return Quote(job, actual, batch, catalog.currency, priced_cost(actual, batch, catalog.currency),
                 balances(db, catalog, job, actual, undo=False), day or job.day, rules.track_costs, direct)


def record(db: Connection, job: Job) -> JobRecord:
    if not job.closed:
        raise CatalogError("Complete the job to view its record.")
    unit = currency(db)[0]
    batch = read_batch(db, job.sheet) if job.sheet else None
    work = []
    for wid, sid, machine, seconds, instructions, line in db.exec_driver_sql("""
        SELECT w.id,w.step_id,w.machine_id,w.duration_s,w.settings,w.cost_line
        FROM job_step w LEFT JOIN recipe_step s ON s.id=w.step_id WHERE w.job_id=? ORDER BY s.ordinal
    """, (job.id,)):
        uses = tuple(Use(*row) for row in db.exec_driver_sql("""
            SELECT material_id,location_id,quantity FROM job_consumption WHERE job_step_id=? ORDER BY line_no
        """, (wid,)))
        rate = batch.machines[line-1].kwh_rate if line else None
        work.append(Work(sid or "", machine, seconds, instructions or "", uses, rate))
    day, note, reversal = db.exec_driver_sql("""
        SELECT p.business_day,p.note,c.business_day || ' · ' || c.note FROM posting p LEFT JOIN posting c ON c.reverses=p.id
        WHERE p.id=?
    """, (job.id,)).one()
    extras = (batch.labor, batch.consumables, batch.other) if batch else (None, None, None)
    method = "calculate" if job.cost_method == "legacy" else job.cost_method
    actual = Actuals(job.good, job.rejected, tuple(work), *extras, note or "", method, job.manual_total)
    batch = batch or inputs(resources(db), actual, historical=True)
    tracking = settings(db).track_costs
    original = priced_cost(actual, batch, unit) if tracking else UNKNOWN
    revisions = history(db, job, unit) if tracking else ()
    effective = revisions[-1].estimate if revisions else original
    recipe = read_recipe(db, job.recipe) if job.recipe else None
    return JobRecord(job, recipe, actual, batch, unit, effective, reversal or "", date.fromisoformat(day),
                     revisions, original)


def _publish_steps(db: Connection, job: Job, actual: Actuals) -> None:
    material_line = machine_line = 0
    for step in actual.steps:
        wid = uuid4().hex
        timed = step.machine and step.seconds and actual.method != "skip"
        if timed:
            machine_line += 1
        db.exec_driver_sql("INSERT INTO job_step VALUES (?,?,?,?,?,?,?)", (
            wid, job.id, step.step or None, step.machine, step.seconds, step.settings or None,
            machine_line if timed else None,
        ))
        for n, use in enumerate(step.uses, 1):
            material_line += 1
            movement = uuid4().hex
            db.exec_driver_sql("INSERT INTO material_movement VALUES (?,?,?,?,?,?,'job',NULL)",
                               (movement, job.id, material_line, use.material, use.location, -use.quantity))
            db.exec_driver_sql("INSERT INTO job_consumption VALUES (?,?,?,?,?,?,?)",
                               (wid, n, use.material, use.location, use.quantity, material_line, movement))


def _reverse_preview(db: Connection, job: Job) -> tuple[Balance, ...]:
    if not job.closed or job.reversed:
        raise CatalogError("Only a completed job can be reversed once.")
    return balances(db, resources(db), job, record(db, job).actuals, undo=True)


class ProductionRecords(Recipes):
    def save_progress(self, progress: Progress) -> Job:
        delta = progress.delta
        with transaction(self.db, write=True) as db:
            job = read_job(db, progress.job.id)
            job.require_active()
            target = replace(progress.job, good=progress.accepted, rejected=progress.rejected,
                             started=progress.job.started or progress.accepted > 0,
                             revision=progress.job.revision + 1, posted=progress.job.posted or bool(delta))
            if job == target:
                if delta:
                    original = db.exec_driver_sql("""
                        SELECT p.business_day,coalesce(p.note,'') FROM job_output o
                        JOIN posting p ON p.id=o.posting_id WHERE o.job_id=? AND o.revision=?
                    """, (job.id, job.revision)).first()
                    if original != (progress.day.isoformat(), progress.reason):
                        raise CatalogError("This job changed. Reload and review it again.")
                return job  # Exact replay, including after a restart.
            if job != progress.job:
                raise CatalogError("This job changed. Reload and review it again.")
            if (job.good, job.rejected) == (target.good, target.rejected):
                return job
            now = touch(db, job.product, stamp(db, self.clock() // 1000))
            if delta:
                output_balance(db, job, delta)
                operation = uuid4().hex
                db.exec_driver_sql("INSERT INTO posting VALUES (?,'job',?,?,?,?,NULL)",
                                   (operation, progress.day.isoformat(), now, f"Progress {job.id[:8]}",
                                    progress.reason or None))
                post_output(db, job, operation, delta)
                db.exec_driver_sql("INSERT INTO job_output VALUES (?,?,?,?,?)",
                                   (operation, job.id, target.revision, target.good, target.rejected))
            db.exec_driver_sql("""
                UPDATE production_job SET revision=revision+1,started=?,good=?,rejected=? WHERE id=?
            """, (int(target.started), target.good, target.rejected, job.id))
            return read_job(db, job.id)

    def direct(self, plan: Plan, jid: str, actual: Actuals) -> Quote:
        with transaction(self.db) as db:
            return quote(db, draft(db, plan, jid), actual, direct=True)

    def preview(self, jid: str, actual: Actuals, day: date | None) -> Quote:
        with transaction(self.db) as db:
            return quote(db, read_job(db, jid), actual, day=day)

    def complete(self, jid: str, actual: Actuals, expected: Quote | None) -> JobRecord:
        with transaction(self.db, write=True) as db:
            direct = bool(expected and expected.direct)
            if direct:
                if expected.job.id != jid:
                    raise CatalogError("Check the direct recording operation.")
                job = insert_plan(db, Plan.from_job(expected.job), jid, self.clock() // 1000, direct=True)
            else:
                job = read_job(db, jid)
            if job.closed:
                saved = record(db, job)
                if (job.reversed or (expected and expected.day != saved.day)
                        or saved.actuals != normalize(actual, job.cost_method != "skip")):
                    raise CatalogError("This job was already completed. Check its record.")
                return saved
            review = quote(db, job, actual, direct=direct, day=expected.day if expected else None)
            if expected is not None and review != expected:
                raise CatalogError("Rates or balances changed. Review the job again.")
            now = touch(db, job.product, stamp(db, self.clock() // 1000))
            actual = review.actuals
            sid = None
            if actual.method != "skip":
                lock_currency(db, now)
                sid = insert_batch(db, job.product, now, review.currency.code, review.batch,
                                   estimate(review.batch, review.currency))
            db.exec_driver_sql("INSERT INTO posting VALUES (?,'job',?,?,?,?,NULL)",
                               (jid, review.day.isoformat(), now, f"Job {jid[:8]}", actual.note or None))
            _publish_steps(db, job, actual)
            post_output(db, job, jid, actual.good - job.accepted)
            if db.exec_driver_sql("""
                UPDATE production_job SET good=?,rejected=?,sheet_id=?,posting_id=?,
                       revision=revision+1,started=1,cost_method=?,manual_total=?
                WHERE id=? AND posting_id IS NULL
            """, (actual.good, actual.rejected, sid, jid, actual.method, actual.manual_total, jid)).rowcount != 1:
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
                if table == "stock_movement" and job.posted:
                    # One net debit for all progress, downward corrections and final output.
                    post_output(db, job, operation, -job.accepted)
                    continue
                for original, line, item, location, delta in db.exec_driver_sql(
                    f"SELECT id,line_no,{field},location_id,delta FROM {table} WHERE posting_id=?", (jid,)
                ).all():
                    db.exec_driver_sql(f"INSERT INTO {table} VALUES (?,?,?,?,?,?,'reversal',?)",
                                       (uuid4().hex, operation, line, item, location, -delta, original))
            return record(db, read_job(db, jid))

    def preview_cost(self, jid: str, total: int | None, reason: str, day: date, operation: str) -> CostReview:
        with transaction(self.db) as db:
            return review_cost(db, record(db, read_job(db, jid)), total, reason, day, operation)

    def adjust_cost(self, review: CostReview) -> JobRecord:
        with transaction(self.db, write=True) as db:
            require_tracking(db)
            job = read_job(db, review.previous.job.id)
            saved = record(db, job)
            if job.reversed:
                raise CatalogError("Reversed jobs are read-only.")
            old = db.exec_driver_sql("SELECT job_id,revision,manual_total FROM job_cost WHERE id=?", (review.operation,)).first()
            if old:
                if (old.job_id == job.id and old.revision == len(review.previous.history) + 1
                        and old.manual_total == review.total):
                    change = saved.history[old.revision - 1]
                    if (change.day, change.reason, change.estimate) == (review.day, review.reason, review.result):
                        return saved
                raise CatalogError("That operation was used for another adjustment.")
            append_cost(db, saved, review, self.clock() // 1000)
            return record(db, job)

    def use_estimate(self, jid: str, expected: JobRecord | None) -> None:
        with transaction(self.db, write=True) as db:
            job = read_job(db, jid)
            saved = record(db, job)
            if expected and saved != expected:
                raise CatalogError("Costs changed. Review the estimate again.")
            now = touch(db, job.product, self.clock() // 1000)
            sid = adoption_sheet(db, saved, now)
            db.exec_driver_sql("""
                INSERT INTO product_cost(product_id,mode,sheet_id,updated_at) VALUES (?,'estimate',?,?)
                ON CONFLICT(product_id) DO UPDATE SET mode='estimate',sheet_id=excluded.sheet_id,
                    updated_at=excluded.updated_at
            """, (job.product, sid, now))
