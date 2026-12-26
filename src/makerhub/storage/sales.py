"""Receipt queries and atomically posted sales and returns for a locked library."""

import time
from collections import Counter
from collections.abc import Callable
from datetime import date
from itertools import groupby
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError
from makerhub.domain.inventory import check_balance
from makerhub.domain.sales import Change, Receipt, Return, ReturnLine, Review, Sale, SaleLine, Sold
from makerhub.storage.costing import currency
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.inventory import _balances, touch
from makerhub.storage.resources import lock_currency, stamp


def records(db: Connection, product: str | None = None, sale: str | None = None) -> tuple[Receipt, ...]:
    """Two ordered queries include the entire basket even when filtering by one product."""
    where = ""
    args = ()
    if sale is not None:
        where, args = " WHERE s.id=?", (sale,)
    elif product is not None:
        where = " WHERE s.id IN (SELECT sale_id FROM sale_line WHERE product_id=?)"
        args = (product,)
    unit = currency(db)[0]
    sales = {}
    rows = db.exec_driver_sql("""
        SELECT s.id,p.business_day,p.reference,p.note,s.currency,l.product_id,l.location_id,l.quantity,
               l.unit_price,l.discount,l.product_name,i.number,a.name,l.cost_source,l.unit_cost
        FROM sale s JOIN posting p ON s.id=p.id JOIN sale_line l ON l.sale_id=s.id
        JOIN product i ON i.id=l.product_id JOIN location a ON a.id=l.location_id
    """ + where + " ORDER BY p.posted_at DESC,s.id,l.line_no", args)
    for token, group in groupby(rows, key=lambda row: row[0]):
        lines = list(group)
        _, day, ref, note, code = lines[0][:5]
        if code != unit.code:
            raise CatalogError("Sale currency does not match the library.")
        items = tuple(Sold(SaleLine(*r[5:10]), *r[10:]) for r in lines)
        request = Sale(tuple(x.line for x in items), date.fromisoformat(day), ref or "", note or "", token)
        request.validate()
        sales[token] = Receipt(request, unit, items)
    rows = db.exec_driver_sql("""
        SELECT r.id,r.sale_id,p.business_day,p.reference,p.note,l.line_no,c.quantity,c.refund
        FROM sale_return r JOIN sale s ON s.id=r.sale_id JOIN posting p ON r.id=p.id
        JOIN sale_return_line c ON c.return_id=r.id JOIN sale_line l ON c.sale_line_id=l.id
        JOIN stock_movement m ON m.id=c.movement_id
    """ + where + " ORDER BY p.posted_at,r.id,m.line_no", args)
    for token, group in groupby(rows, key=lambda row: row[0]):
        lines = list(group)
        _, sid, day, ref, note = lines[0][:5]
        parts = tuple(ReturnLine(*r[5:7]) for r in lines)
        req = Return(sid, parts, date.fromisoformat(day), ref or "", note or "", token)
        receipt = sales[sid]
        credit = receipt.refund(req)
        if credit.amounts != tuple(r[7] for r in lines):
            raise CatalogError("Return amounts do not match the original sale.")
        sales[sid] = receipt.with_refund(credit)
    return tuple(sales.values())


def _get(db: Connection, sid: str) -> Receipt:
    matches = records(db, sale=sid)
    if not matches:
        raise CatalogError("Choose an existing sale.")
    return matches[0]


def _snapshot(db: Connection, line: SaleLine) -> Sold:
    row = db.exec_driver_sql("""
        SELECT p.name,p.number,l.name,c.mode,
            CASE WHEN c.mode='manual' THEN c.manual ELSE s.unit_cost END
        FROM product p JOIN location l ON l.id=? LEFT JOIN product_cost c ON c.product_id=p.id
        LEFT JOIN cost_sheet s ON s.id=c.sheet_id
        WHERE p.id=? AND p.archived_at IS NULL AND l.archived_at IS NULL
    """, (line.location, line.product)).first()
    if not row:
        raise CatalogError("Choose an active product and stock location. Restore archived items first.")
    return Sold(line, *row[:3], row[3] if row[4] is not None else "unknown", row[4])


def _review(db: Connection, request: Sale | Return) -> Review:
    request.validate()
    deltas: Counter[tuple[str, str]] = Counter()
    refund = None
    if isinstance(request, Sale):
        items = tuple(_snapshot(db, x) for x in request.lines)
        receipt = Receipt(request, currency(db)[0], items)
        receipt.validate_totals()
        for line in request.lines:
            deltas[line.product, line.location] -= line.quantity
    else:
        receipt = _get(db, request.sale)
        refund = receipt.refund(request)
        for part in request.lines:
            original = receipt.items[part.number - 1].line
            deltas[original.product, original.location] += part.quantity

    changes = []
    names = {i.line.product: i.name for i in receipt.items}
    locations, totals = {}, {}
    for (pid, lid), delta in deltas.items():
        if pid not in locations:
            locations[pid] = {p.id: p for p in _balances(db, pid)}
            totals[pid] = sum(p.balance for p in locations[pid].values())
        place = locations[pid].get(lid)
        if not place:
            raise CatalogError("Restore the original stock location before returning items.")
        if place.balance + delta < 0:
            raise CatalogError(f"{names[pid]} at {place.name} has {place.balance:,} available. "
                               f"The sale requires {-delta:,}.")
        after = check_balance(place.balance, delta)
        totals[pid] = check_balance(totals[pid], delta)
        changes.append(Change(names[pid], place.name, place.balance, after))
    return Review(receipt, tuple(changes), refund)


def _line(db: Connection, token: str, index: int, line: SaleLine, delta: int, reason: str) -> str:
    ident = uuid4().hex
    db.exec_driver_sql("INSERT INTO stock_movement VALUES (?,?,?,?,?,?,?,NULL)",
                       (ident, token, index, line.product, line.location, delta, reason))
    return ident


def _write(db: Connection, review: Review, now: int) -> None:
    receipt, credit = review.receipt, review.refund
    req = credit.request if credit else receipt.sale
    operation = req.operation
    lock_currency(db, now)
    db.exec_driver_sql("INSERT INTO posting VALUES (?,?,?,?,?,?,NULL)", (
        operation, "sale_return" if credit else "sale", req.day.isoformat(), now,
        req.reference or None, req.note or None,
    ))
    if credit:
        db.exec_driver_sql("INSERT INTO sale_return VALUES (?,?,?)", (operation, receipt.id, operation))
        ids = dict(db.exec_driver_sql("SELECT line_no,id FROM sale_line WHERE sale_id=?", (receipt.id,)).all())
        for n, part in enumerate(credit.request.lines, 1):
            line = receipt.items[part.number - 1].line
            touch(db, line.product, now, correction=True)
            mid = _line(db, operation, n, line, part.quantity, "return")
            db.exec_driver_sql("INSERT INTO sale_return_line VALUES (?,?,?,?,?)", (
                operation, ids[part.number], part.quantity, credit.amounts[n-1], mid,
            ))
    else:
        db.exec_driver_sql("INSERT INTO sale VALUES (?,?,?)", (operation, operation, receipt.currency.code))
        for n, item in enumerate(receipt.items, 1):
            line = item.line
            touch(db, line.product, now)
            mid = _line(db, operation, n, line, -line.quantity, "sale")
            db.exec_driver_sql("INSERT INTO sale_line VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (
                uuid4().hex, operation, n, line.product, line.location, item.name, line.quantity,
                line.unit_price, line.discount, item.source, item.unit_cost, mid,
            ))


class SalesRecords:
    def __init__(self, root: Path, clock: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.clock = clock

    def history(self, product: str | None) -> tuple[Receipt, ...]:
        with transaction(self.db) as db:
            return records(db, product)

    def receipt(self, sid: str) -> Receipt:
        with transaction(self.db) as db:
            return _get(db, sid)

    def preview(self, request: Sale | Return) -> Review:
        with transaction(self.db) as db:
            return _review(db, request)

    def post(self, request: Sale | Return, expected: Review | None) -> Receipt:
        request.validate()
        sid = request.operation if isinstance(request, Sale) else request.sale
        with transaction(self.db, write=True) as db:
            if db.exec_driver_sql("SELECT 1 FROM posting WHERE id=?", (request.operation,)).first():
                saved = _get(db, sid)
                if request == saved.sale or any(request == r.request for r in saved.returns):
                    return saved
                raise CatalogError("This operation was already used. Check the original sale.")
            review = _review(db, request)
            if expected is not None and review != expected:
                raise CatalogError("Stock, costs or returns changed. Review the transaction again.")
            _write(db, review, stamp(db, self.clock() // 1000))
            return _get(db, sid)
