"""Read consistent dashboard and report snapshots on the active library queue."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from itertools import groupby
from pathlib import Path

from sqlalchemy import Connection
from sqlalchemy.exc import OperationalError

from makerhub.domain.assets import Cancelled
from makerhub.domain.reports import (
    Dashboard, Kind, Level, Report, Request, Table, event_report, levels_report, without_production_costs,
)
from makerhub.storage.costing import currency
from makerhub.storage.recipes import settings
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.report_events import events


_PRODUCTS = """
    WITH balances AS (
        SELECT product_id,location_id,sum(delta) qty FROM stock_movement
        GROUP BY product_id,location_id HAVING sum(delta)<>0
    )
    SELECT i.id,i.name,printf('MH-%06d',i.number),'pieces',s.reorder_threshold,i.archived_at,
           l.name,coalesce(b.qty,0)
    FROM product i LEFT JOIN balances b ON b.product_id=i.id
    LEFT JOIN product_stock s ON s.product_id=i.id
    JOIN location l ON l.id=coalesce(b.location_id,s.default_location_id,
                                      (SELECT id FROM location WHERE name_key='default'))
    ORDER BY i.name_key,i.id,l.name_key
"""
_MATERIALS = """
    WITH balances AS (
        SELECT material_id,location_id,sum(delta) qty FROM material_movement
        GROUP BY material_id,location_id HAVING sum(delta)<>0
    )
    SELECT m.id,m.name,p.type,p.unit_code,p.threshold,m.archived_at,l.name,coalesce(b.qty,0)
    FROM material_profile p JOIN material m ON m.id=p.material_id
    LEFT JOIN balances b ON b.material_id=m.id
    JOIN location l ON l.id=coalesce(b.location_id,p.location_id)
    ORDER BY m.name_key,m.id,l.name_key
"""


def _levels(db: Connection, kind: Kind) -> Iterator[Level]:
    rows = db.exec_driver_sql(_PRODUCTS if kind == Kind.STOCK else _MATERIALS)
    for _, group in groupby(rows, key=lambda row: row[0]):
        first = next(group)
        locations = (first[6:8], *(r[6:8] for r in group))
        yield Level(*first[1:5], locations, first[5] is not None)


def _low(products: tuple[Level, ...], materials: tuple[Level, ...]) -> Table:
    rows = []
    for category, items in (("Product", products), ("Material", materials)):
        for item in items:
            if item.low:
                rows.append((item.name, category, item.value(item.total), item.unit,
                             item.value(item.threshold), item.code))
    return Table(("Item", "Type", "On hand", "Unit", "Low at", "ID or type"), tuple(rows))


def _recent(db: Connection) -> Table:
    # Select postings first so that a multi-line sale or job gets one activity row.
    rows = []
    for r in db.exec_driver_sql("""
        WITH latest AS (SELECT * FROM posting ORDER BY posted_at DESC,id DESC LIMIT 12)
        SELECT p.business_day,p.kind,p.reference,p.note,p.id,j.id completed,
               coalesce(parent.kind,p.kind) original,m.reason stock_reason,t.reason material_reason,
               coalesce(line.product_name,returned.product_name,i.name,a.name,'') item
        FROM latest p LEFT JOIN posting parent ON parent.id=p.reverses
        LEFT JOIN stock_movement m ON m.posting_id=p.id AND m.line_no=1
        LEFT JOIN material_movement t ON t.posting_id=p.id AND t.line_no=1
        LEFT JOIN production_job j ON j.posting_id=coalesce(p.reverses,p.id)
        LEFT JOIN product i ON i.id=coalesce(m.product_id,j.product_id)
        LEFT JOIN material a ON a.id=t.material_id
        LEFT JOIN sale_line line ON line.movement_id=m.id
        LEFT JOIN sale_return_line part ON part.movement_id=m.id
        LEFT JOIN sale_line returned ON returned.id=part.sale_line_id
        ORDER BY p.posted_at DESC,p.id DESC
    """):
        if r.kind == "correction":
            action = {"job": "Job reversed", "material": "Material correction"}.get(r.original, "Stock correction")
        elif r.kind == "job" and not r.completed:
            action = "Progress" if r.stock_reason == "production" else "Output correction"
        elif r.kind == "manual":
            action = f"Stock · {r.stock_reason}"
        elif r.kind == "material":
            action = f"Material · {r.material_reason}"
        else:
            action = {"job": "Production", "sale": "Sale", "sale_return": "Return"}[r.kind]
        rows.append((date.fromisoformat(r.business_day), action, r.item, r.reference or r.note or "—"))
    return Table(("Business date", "Activity", "First item", "Reference or note"), tuple(rows))


class ReportRecords:
    def __init__(self, root: Path) -> None:
        self.db = root / DATABASE

    @contextmanager
    def _snapshot(self, stop: Callable[[], bool]) -> Iterator[Connection]:
        if stop():
            raise Cancelled("Report cancelled.")
        with transaction(self.db) as db:
            raw = db.connection.driver_connection
            raw.set_progress_handler(stop, 10_000)
            try:
                yield db
                if stop():
                    raise Cancelled("Report cancelled.")
            except OperationalError as error:
                if stop():
                    raise Cancelled("Report cancelled.") from error
                raise
            finally:
                raw.set_progress_handler(None, 0)

    def dashboard(self, stop: Callable[[], bool]) -> Dashboard:
        with self._snapshot(stop) as db:
            products = tuple(_levels(db, Kind.STOCK))
            materials = tuple(_levels(db, Kind.MATERIALS))
            low = _low(products, materials)
            planned, started = db.exec_driver_sql("""
                SELECT count(*) FILTER(WHERE NOT started),count(*) FILTER(WHERE started)
                FROM production_job WHERE posting_id IS NULL AND NOT cancelled AND NOT archived
            """).one()
            counts = (("Unarchived products", f"{sum(not p.archived for p in products):,}"),
                      ("Pieces on hand", f"{sum(p.total for p in products):,}"),
                      ("Planned jobs", f"{planned:,}"), ("In progress", f"{started:,}"),
                      ("Low stock", f"{len(low.rows):,}"))
            return Dashboard(counts, low, _recent(db))

    def report(self, request: Request, stop: Callable[[], bool]) -> Report:
        with self._snapshot(stop) as db:
            unit = currency(db)[0]
            if request.kind.current:
                return levels_report(request, tuple(_levels(db, request.kind)), unit)
            tracking = request.kind != Kind.PRODUCTION or settings(db).track_costs
            result = event_report(request, events(db, request, unit, tracking=tracking), unit)
            return result if tracking else without_production_costs(result)
