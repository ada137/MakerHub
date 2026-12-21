"""Optional local measurement. Run explicitly with pytest -q -s tests/benchmark_catalog.py."""

from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from makerhub.domain.catalog import Query
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE, transaction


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
    print(f"Two pages, {len(ids)} results, 30 warmed runs. Median {median(warmed):.1f} ms, "
          f"p95 {warmed[28]:.1f} ms.")
