"""Optional local measurement. Run explicitly with pytest -q -s tests/benchmark_catalog.py."""

from collections.abc import Callable
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from PySide6.QtCore import QTimer
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata, Query
from makerhub.services.catalog import Catalog
from makerhub.services.library import Request
from makerhub.storage.database import DATABASE, transaction
from makerhub.ui.window import MainWindow


def test_filtered_catalog(catalog: Catalog, tmp_path: Path) -> None:
    """Check two full result pages without making test success depend on machine speed."""
    with transaction(tmp_path / "Catalog" / DATABASE, write=True) as db:
        db.exec_driver_sql("""
            INSERT INTO product(id,number,name,name_key,status,description,created_at,updated_at)
            VALUES(?,?,?,?,'active','Fixture for a workshop bench',1,1)
        """, [(uuid4().hex, i, f"Clamp {i}", f"clamp {i}") for i in range(1, 10_001)])
        db.exec_driver_sql("""
            INSERT INTO product_technology SELECT product.id,technology.id FROM product,technology
            WHERE product.number % 2 = 0 AND technology.name_key='cnc'
        """)
        db.exec_driver_sql("INSERT INTO tag(id,name,name_key) VALUES(?,'Dílna','dílna')", (uuid4().hex,))
        db.exec_driver_sql("""
            INSERT INTO product_tag SELECT product.id,tag.id FROM product,tag WHERE product.number % 5 = 0
        """)
        # A query-only fixture. The separate copy measurement uses real managed bytes.
        assets = [(uuid4().hex, row.id, uuid4().hex) for row in db.exec_driver_sql("SELECT id FROM product")]
        db.exec_driver_sql("INSERT INTO file_commit VALUES(?,'asset',1,1)", [(c,) for _, _, c in assets])
        db.exec_driver_sql("""
            INSERT INTO asset(id, product_id, commit_id, role, mode, created_at)
            VALUES(?,?,?,'source','managed',1)
        """, assets)
        for number in range(1, 6):
            batch = [(uuid4().hex, aid, c if number == 1 else uuid4().hex, pid) for aid, pid, c in assets]
            if number > 1:
                db.exec_driver_sql("INSERT INTO file_commit VALUES(?,'asset',1,1)",
                                   [(c,) for _, _, c, _ in batch])
            db.exec_driver_sql("""
                INSERT INTO asset_revision(id,asset_id,commit_id,revision_no,original_name,
                                           relative_path,bytes,sha256,created_at)
                VALUES(?,?,?,?,'part.stl',?,0,?,1)
            """, [(rid, aid, cid, number, f"assets/{pid}/{aid}/{rid}/original", sha256(b"").digest())
                  for rid, aid, cid, pid in batch])
        db.exec_driver_sql("INSERT INTO asset_current VALUES(?,?)", [(a, r) for r, a, _, _ in batch])
        assert db.exec_driver_sql("SELECT count(*) FROM asset_revision").scalar_one() == 50_000
        assert not db.exec_driver_sql("PRAGMA foreign_key_check").first()
    filters = (("technology", ("CNC",)), ("status", ("active",)))
    query = Query("clamp DÍLNA", filters)
    times = []
    for _ in range(31):
        start = perf_counter()
        first = catalog.browse(query)
        second = catalog.browse(query, after=first.next_cursor)
        times.append((perf_counter() - start) * 1000)
        assert first.count == second.count == 1_000
        ids = [row.id for row in (*first.rows, *second.rows)]
        assert len(set(ids)) == len(ids) >= 100
    warmed = sorted(times[1:])
    print(f"10,000 products, 50,000 revisions, {len(ids)} results, 30 warmed runs. Median {median(warmed):.1f} ms, "
          f"p95 {warmed[28]:.1f} ms.")


def test_large_copy(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "LargeCopy"))
    qtbot.waitUntil(lambda: ui.current is not None and not ui.busy and not ui.browser.loading)
    cat = ui.manager.catalog
    source = tmp_path / "large.stl"
    with source.open("xb") as stream:
        block = bytes(range(256)) * 4096
        for _ in range(256):
            stream.write(block)
    product = cat.create(Metadata("Fixture"))
    files = cat.files
    item, = files.import_files(product.id, files.review([source]).accepted)
    out = tmp_path / "out"
    out.mkdir()
    plan = files.exports.plan(product, out, [item.id])
    pulse = QTimer(ui, interval=10)
    ticks = [perf_counter()]
    pulse.timeout.connect(lambda: ticks.append(perf_counter()))
    pulse.start()
    try:
        result, = ui.jobs.transfer(ui, "Copying files…", lambda update: files.exports.copy(plan, update=update))
    finally:
        pulse.stop()
        ticks.append(perf_counter())
    assert result.state == "Copied" and (out / source.name).stat().st_size == source.stat().st_size
    longest = max(b - a for a, b in zip(ticks, ticks[1:]))
    print(f"256 MiB managed copy in {ticks[-1] - ticks[0]:.2f}s. "
          f"{len(ticks) - 2} callbacks, largest gap {longest * 1000:.1f} ms.")
