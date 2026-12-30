"""One source row per ledger effect, selected by business date, never by file timestamp."""

from collections.abc import Iterator
from datetime import date

from sqlalchemy import Connection, Row

from makerhub.domain.costing import Currency, UNITS
from makerhub.domain.job_costs import manual_cost
from makerhub.domain.reports import Event, Kind, Request, money


def _range(request: Request) -> tuple[str, str]:
    return (request.start or date.min).isoformat(), (request.end or date.max).isoformat()


def _notes(row: Row) -> tuple[str, str, str]:
    return row.reference or "", row.note or "", row.posting


def _sales(db: Connection, request: Request, currency: Currency) -> Iterator[Event]:
    # The return line already holds its exact share of the discounted price.
    for r in db.exec_driver_sql("""
        SELECT p.id posting,p.business_day,p.reference,p.note,m.delta,l.id origin,l.product_name,
               l.sale_id,l.line_no,l.unit_cost,l.cost_source,l.unit_price,l.discount,b.refund,
               i.number,a.name place
        FROM posting p JOIN stock_movement m ON m.posting_id=p.id
        LEFT JOIN sale_line direct ON direct.movement_id=m.id
        LEFT JOIN sale_return_line b ON b.movement_id=m.id
        JOIN sale_line l ON l.id=coalesce(direct.id,b.sale_line_id)
        JOIN product i ON i.id=l.product_id JOIN location a ON a.id=l.location_id
        WHERE p.kind IN ('sale','sale_return') AND p.business_day BETWEEN ? AND ?
        ORDER BY p.business_day DESC,p.posted_at DESC,p.id,m.line_no
    """, _range(request)):
        pieces = -r.delta
        value = pieces * r.unit_price
        revenue = value - r.discount if pieces > 0 else -r.refund
        cost = None if r.unit_cost is None else pieces * r.unit_cost
        margin = None if cost is None else revenue - cost
        yield Event(date.fromisoformat(r.business_day), "Sale" if pieces > 0 else "Return", r.product_name,
                    "pieces", (pieces, revenue, cost, margin),
                    (f"MH-{r.number:06d}", r.place, money(r.unit_price, currency), money(value-revenue, currency),
                     money(r.unit_cost, currency), r.cost_source, r.sale_id, r.line_no, *_notes(r)), r.origin)


def _jobs(db: Connection, request: Request, currency: Currency, tracking: bool) -> Iterator[Event]:
    for r in db.exec_driver_sql("""
        SELECT p.id posting,p.business_day,p.kind,p.reference,p.note,j.id job,j.planned,j.good,j.rejected,
               c.batch_total,c.unit_cost,j.cost_method,
               CASE WHEN a.id IS NULL THEN j.manual_total ELSE a.manual_total END manual,
               EXISTS(SELECT 1 FROM job_step w WHERE w.job_id=j.id AND w.machine_id IS NOT NULL
                      AND w.duration_s=0) missing_time,i.name,i.number,l.name place,s.name recipe,s.version,s.scope,
               o.job_id progress,coalesce(m.delta,0) delta,
               coalesce((SELECT sum(w.duration_s) FROM job_step w WHERE w.job_id=j.id),0) seconds
        FROM posting p LEFT JOIN job_output o ON o.posting_id=p.id
        JOIN production_job j ON j.id=coalesce(o.job_id,p.reverses,p.id)
        LEFT JOIN stock_movement m ON m.posting_id=p.id
        LEFT JOIN recipe s ON s.id=j.recipe_id JOIN product i ON i.id=j.product_id
        JOIN location l ON l.id=j.location_id
        LEFT JOIN job_cost a ON a.job_id=j.id AND a.revision=(
            SELECT max(b.revision) FROM job_cost b WHERE b.job_id=j.id)
        LEFT JOIN cost_sheet c ON c.id=coalesce(a.sheet_id,j.sheet_id)
        WHERE p.kind IN ('job','correction') AND p.business_day BETWEEN ? AND ?
        ORDER BY p.business_day DESC,p.posted_at DESC,p.id
    """, _range(request)):
        sign = 0 if r.progress else 1 if r.kind == "job" else -1
        cost = each = None
        source = ""
        if sign and tracking:
            if r.manual is not None:
                each = manual_cost(r.manual, r.good, currency).unit
                cost, source = sign * r.manual, "Manual"
            elif r.batch_total is not None and not r.missing_time:
                cost, each, source = sign * r.batch_total, r.unit_cost, "Calculated"
            else:
                source = "Unknown" if r.cost_method == "skip" else "Partial"
        title = f"{r.recipe} · v{r.version}" if r.recipe and not r.scope else r.recipe or "No recipe"
        action = ("Progress" if r.delta > 0 else "Correction") if not sign else (
            "Completed" if sign == 1 else "Reversed")
        yield Event(date.fromisoformat(r.business_day), action, r.name, "pieces",
                    (sign, r.delta, sign * (r.rejected or 0), cost, sign*r.seconds),
                    (f"MH-{r.number:06d}", r.place, title, sign*r.planned, r.job,
                     money(each, currency), source, *_notes(r)), r.job)


def _stock(db: Connection, request: Request) -> Iterator[Event]:
    for r in db.exec_driver_sql("""
        SELECT p.id posting,p.business_day,p.reference,p.note,p.kind,m.delta,m.reason,i.name,i.number,
               l.name place,original.reason prior
        FROM posting p JOIN stock_movement m ON m.posting_id=p.id
        JOIN product i ON i.id=m.product_id JOIN location l ON l.id=m.location_id
        LEFT JOIN stock_movement original ON original.id=m.reversal_of
        WHERE p.business_day BETWEEN ? AND ?
        ORDER BY p.business_day DESC,p.posted_at DESC,p.id,m.line_no
    """, _range(request)):
        action = r.reason.title()
        if r.prior:
            action = "Reverse " + r.prior
        elif r.kind == "manual" and r.reason in ("sale", "return"):
            action += " (stock only)"
        yield Event(date.fromisoformat(r.business_day), action, r.name, "pieces", (r.delta,),
                    (f"MH-{r.number:06d}", r.place, *_notes(r)))


_BASE = {dimension: code for code, (dimension, factor) in UNITS.items() if factor == 1}


def _materials(db: Connection, request: Request) -> Iterator[Event]:
    use = request.kind == Kind.USE
    for r in db.exec_driver_sql("""
        SELECT p.id posting,p.business_day,p.reference,p.note,m.delta,m.reversal_of,
               original.reason,mp.unit_code,t.name,l.name place,w.job_id,i.name product,s.name step
        FROM posting p JOIN material_movement m ON m.posting_id=p.id
        JOIN material_movement original ON original.id=coalesce(m.reversal_of,m.id)
        JOIN material_profile mp ON mp.material_id=m.material_id JOIN material t ON t.id=m.material_id
        JOIN location l ON l.id=m.location_id
        LEFT JOIN job_consumption part ON part.movement_id=original.id
        LEFT JOIN job_step w ON w.id=part.job_step_id LEFT JOIN recipe_step s ON s.id=w.step_id
        LEFT JOIN production_job j ON j.id=w.job_id LEFT JOIN product i ON i.id=j.product_id
        WHERE p.business_day BETWEEN ? AND ? AND (?=0 OR original.reason IN ('use','job'))
        ORDER BY p.business_day DESC,p.posted_at DESC,p.id,m.line_no
    """, (*_range(request), int(use))):
        action = "Reverse " + r.reason if r.reversal_of else r.reason.title()
        unit = _BASE[UNITS[r.unit_code][0]]
        details = (r.place, r.product or "", r.step or "", r.job_id or "") if use else (r.place,)
        yield Event(date.fromisoformat(r.business_day), action, r.name, unit, (-r.delta if use else r.delta,),
                    (*details, *_notes(r)))


def events(db: Connection, request: Request, currency: Currency, *, tracking: bool = True) -> Iterator[Event]:
    if request.kind == Kind.SALES:
        return _sales(db, request, currency)
    if request.kind == Kind.PRODUCTION:
        return _jobs(db, request, currency, tracking)
    if request.kind == Kind.STOCK_LOG:
        return _stock(db, request)
    return _materials(db, request)
