"""Append-only adjustments. Only explicit adoption touches the selected product estimate."""

from dataclasses import replace
from datetime import date

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Batch, Currency, estimate
from makerhub.domain.job_costs import inputs, manual_cost, priced_cost
from makerhub.domain.production import CostReview, CostRevision, Job, JobRecord, check_day, check_text, operation_id
from makerhub.storage.costing import insert_batch, read_batch
from makerhub.storage.recipes import settings
from makerhub.storage.resources import lock_currency, resources


def history(db: Connection, job: Job, unit: Currency) -> tuple[CostRevision, ...]:
    revisions = []
    for day, reason, total, sid in db.exec_driver_sql("""
        SELECT business_day,reason,manual_total,sheet_id FROM job_cost WHERE job_id=? ORDER BY revision
    """, (job.id,)):
        result = estimate(read_batch(db, sid), unit) if sid else manual_cost(total, job.accepted, unit)
        revisions.append(CostRevision(date.fromisoformat(day), reason, "Calculated" if sid else "Manual",
                                      result, sid))
    return tuple(revisions)


def require_tracking(db: Connection) -> None:
    if not settings(db).track_costs:
        raise CatalogError("Enable production cost tracking in Settings first.")


def review_cost(db: Connection, saved: JobRecord, total: int | None, reason: str, day: date,
                operation: str) -> CostReview:
    require_tracking(db)
    operation_id(operation)
    check_day(day)
    if saved.job.reversed:
        raise CatalogError("Reversed jobs are read-only.")
    if not check_text(reason).strip():
        raise CatalogError("Enter a reason for the new cost.")
    batch = None
    if total is not None:
        result = manual_cost(total, saved.job.accepted, saved.currency)
    else:
        actual = replace(saved.actuals, method="calculate", manual_total=None)
        if not (any(w.machine or w.uses for w in actual.steps)
                or actual.labor or actual.consumables or actual.other):
            raise CatalogError("No priced inputs recorded. Enter a batch cost.")
        if saved.actuals.method == "skip":
            actual = replace(actual, labor=0, consumables=0, other=0)
        batch = inputs(resources(db), actual, historical=True)
        result = priced_cost(actual, batch, saved.currency)
        if result.total is None:
            raise CatalogError("Incomplete pricing. Enter a batch cost or update missing rates.")
    return CostReview(saved, total, batch, result, day, reason, operation)


def append_cost(db: Connection, saved: JobRecord, review: CostReview, now: int) -> None:
    request = review_cost(db, saved, review.total, review.reason, review.day, review.operation)
    if request != review:
        raise CatalogError("Costs changed. Review the adjustment again.")
    lock_currency(db, now)
    sid = (insert_batch(db, saved.job.product, now, saved.currency.code, request.batch, request.result)
           if request.batch else None)
    db.exec_driver_sql("INSERT INTO job_cost VALUES (?,?,?,?,?,?,?)", (
        request.operation, saved.job.id, len(saved.history)+1, request.day.isoformat(),
        request.reason, request.total, sid))


def adoption_sheet(db: Connection, saved: JobRecord, now: int) -> str:
    require_tracking(db)
    job = saved.job
    if job.reversed or not job.accepted or saved.estimate.unit is None:
        raise CatalogError("Choose a completed job with a known cost per accepted piece.")
    if saved.source == "Manual":
        # A standalone estimate sheet contains just the chosen override, never the inputs twice.
        batch = Batch(job.accepted, labor=0, consumables=0, other=saved.estimate.total)
        return insert_batch(db, job.product, now, saved.currency.code, batch, saved.estimate)
    return saved.history[-1].sheet if saved.history else job.sheet
