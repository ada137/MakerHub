"""Optional offline measurement with real SQLite queries and temporary export files."""

from datetime import date
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from makerhub.domain.reports import Kind, Request
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE, transaction


def test_workshop_reports(catalog: Catalog, tmp_path: Path) -> None:
    products = [uuid4().hex for _ in range(10000)]
    with transaction(tmp_path / "Catalog" / DATABASE, write=True) as db:
        location = db.exec_driver_sql("SELECT id FROM location WHERE name_key='default'").scalar_one()
        db.exec_driver_sql("""
            INSERT INTO product(id,number,name,name_key,status,description,created_at,updated_at)
            VALUES(?,?,?,?,'active','Fixture',1,1)
        """, [(pid, i, f"Clamp {i}", f"clamp {i}") for i, pid in enumerate(products, 1)])
        for day in range(1, 6):
            postings = [uuid4().hex for _ in products]
            db.exec_driver_sql("""
                INSERT INTO posting VALUES (?,'manual',?,?,NULL,NULL,NULL)
            """, [(pid, date(2026, 1, day).isoformat(), i + day*10000) for i, pid in enumerate(postings)])
            db.exec_driver_sql("""
                INSERT INTO stock_movement VALUES (?,?,1,?,?,1,'production',NULL)
            """, [(uuid4().hex, posting, pid, location) for pid, posting in zip(products, postings, strict=True)])

    start = perf_counter()
    dash = catalog.reports.dashboard()
    print(f"Dashboard {perf_counter()-start:.3f}s")
    assert dict(dash.counts)["Pieces on hand"] == "50,000" and len(dash.recent.rows) == 12
    for request, count in ((Request(Kind.STOCK), 10000), (Request(Kind.STOCK_LOG, daily=True), 5),
                           (Request(Kind.STOCK_LOG, date(2026, 1, 5)), 10000), (Request(Kind.STOCK_LOG), 50000)):
        start = perf_counter()
        report = catalog.reports.run(request)
        print(f"{request.kind} / {count} rows {perf_counter()-start:.3f}s")
        assert len(report.table.rows) == count
        if request.daily:
            assert all(row[2] == 10000 for row in report.table.rows)
        if request.kind.current or count == 50000:
            path = tmp_path / ("current.xlsx" if request.kind.current else "changes.csv")
            start = perf_counter()
            catalog.files.exports.report(path, report)
            print(f"{path.suffix} {perf_counter()-start:.3f}s / {path.stat().st_size:,} bytes")
