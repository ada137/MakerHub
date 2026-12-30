from dataclasses import replace
from datetime import date
from pathlib import Path
import shutil

import pytest
from sqlalchemy.exc import IntegrityError

from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import Batch, Costs, Currency, Machine, Material, SCALE, estimate, parse
from makerhub.domain.inventory import MAX_INT, Movement
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE, MIGRATIONS, Schema, transaction
from makerhub.storage.libraries import LibraryStore

CZK = Currency()


def example() -> Batch:
    return Batch(4, (Material.from_units("PLA", 150 * SCALE, "g", "kg", 400 * SCALE),),
                 (Machine("Printer", 5400, 12 * SCALE, False, 200, 5 * SCALE),), 3000, 500, 0)


def test_stock_by_location_retry_and_correction(catalog: Catalog, tmp_path: Path) -> None:
    pid = catalog.create(Metadata("Fixture")).id
    shop = catalog.workshop
    a, b = shop.location("Bench"), shop.location("Shelf")
    assert a == shop.location(" BENCH ")
    shop.configure(pid, a, 3)
    opening = Movement(pid, a, "opening", 5)
    mid = shop.post(opening)
    assert shop.post(opening) == mid
    shop.post(Movement(pid, a, "use", -2, date(2000, 1, 1), reference="R"))
    state = shop.stock(pid)
    assert state.total == 3 and state.low and state.default == a
    first, second = state.entries
    assert second.posted > first.posted and second.movement.day < first.movement.day
    for bad in (replace(opening, delta=6), Movement(pid, b, "use", -1), Movement(pid, a, "damage", -4),
                Movement(pid, a, "opening", 2), Movement(pid, a, "adjustment", 3), first.correction(),
                Movement(pid, a, "gift", 1), Movement(pid, a, "sale", 0), Movement(pid, b, "return", MAX_INT),
                replace(second.correction(), location=b), replace(second.correction(), delta=1)):
        with pytest.raises(CatalogError):
            shop.post(bad)
    assert shop.stock(pid) == state
    with pytest.raises(CatalogError):
        shop.archive_location(a)
    shop.archive_location(b)
    assert b == shop.location("Shelf")
    reverse = second.correction()
    assert shop.post(reverse) == shop.post(reverse)
    assert shop.stock(pid).total == 5 and not shop.stock(pid).low
    with pytest.raises(CatalogError):
        shop.post(second.correction())
    with pytest.raises(CatalogError):
        shop.stock(pid).entries[-1].correction()
    with pytest.raises(IntegrityError), transaction(tmp_path / "Catalog" / DATABASE, write=True) as db:
        db.exec_driver_sql("UPDATE stock_movement SET delta=1")
    catalog.archive(pid, True)
    with pytest.raises(CatalogError):
        shop.post(Movement(pid, a, "production", 1))
    with pytest.raises(CatalogError):
        shop.configure(pid, "Do not create", 2, by_name=True)
    assert all(p.name != "Do not create" for p in shop.stock(pid).locations)
    shop.post(first.correction())
    assert shop.stock(pid).total == 0


def test_reasons_and_zero_threshold(catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Hinge")).id
    shop = catalog.workshop
    location = shop.stock(pid).default
    assert not shop.stock(pid).low
    shop.configure(pid, location, 0)
    assert shop.stock(pid).low
    for reason, delta in (("production", 3), ("gift", -1), ("sale", -2), ("return", 1),
                          ("adjustment", 1), ("damage", -2)):
        shop.post(Movement(pid, location, reason, delta, note="Counted"))
    assert shop.stock(pid).low and shop.stock(pid).total == 0
    with pytest.raises(CatalogError):
        shop.post(Movement(pid, location, "opening", 1))
    with pytest.raises(CatalogError):
        shop.configure(pid, location, -1)


def test_exact_batch_and_incomplete_inputs() -> None:
    batch = example()
    result = estimate(batch, CZK)
    assert (result.total, result.unit) == (11450, 2863)
    assert estimate(replace(batch, good=0), CZK).unit is None
    separate = replace(batch.machines[0], kwh_rate=None)
    incomplete = estimate(replace(batch, machines=(separate,)), CZK)
    assert incomplete.total is None and "Printer electricity price" in incomplete.missing
    inclusive = Machine("Laser", 5400, 13 * SCALE, True)
    assert estimate(replace(batch, machines=(inclusive,)), CZK) == result
    with pytest.raises(CatalogError):
        estimate(replace(batch, machines=(replace(inclusive, watts=0),)), CZK)
    with pytest.raises(CatalogError):
        Material.from_units("PLA", SCALE, "piece", "kg", 9)
    area = Material.from_units("Wood", 10000 * SCALE, "mm²", "m²", 150 * SCALE)
    assert estimate(Batch(1, (area,), (), 0, 0, 0), CZK).unit == 150
    # 0.005 rounds to 0.01 for the batch, but 0.0025 rounds to 0.00 per unit.
    small = Material("Part", SCALE, "piece", 5000)
    tiny = estimate(Batch(2, (small,), (), 0, 0, 0), CZK)
    assert (tiny.total, tiny.unit) == (1, 0)
    for value in ("1e2", "1.233", "-1", "NaN", "1,23.5", str(MAX_INT)):
        with pytest.raises(CatalogError):
            parse(value, 2, "cost")
    assert parse("1,2", 2, "cost") == 120 and parse("", 2, "cost") is None


def test_estimate_retained_across_manual_selection(catalog: Catalog, tmp_path: Path) -> None:
    pid = catalog.create(Metadata("Clamp")).id
    shop = catalog.workshop
    assert shop.costs(pid) == Costs(CZK)
    costs = Costs(CZK, "estimate", None, 15000, example())
    shop.save_costs(pid, costs)
    assert shop.costs(pid).effective == 2863
    manual = replace(costs, mode="manual", manual=2600)
    shop.save_costs(pid, manual)
    assert shop.costs(pid) == manual and manual.effective == 2600
    with pytest.raises(CatalogError):
        shop.save_costs(pid, replace(manual, batch=None))
    shop.save_costs(pid, replace(manual, mode="estimate"))
    assert shop.costs(pid).effective == 2863
    incomplete = replace(costs, batch=replace(example(), labor=None))
    shop.save_costs(pid, incomplete)
    assert shop.costs(pid) == incomplete and incomplete.effective is None
    assert shop.costs(catalog.duplicate(pid).id) == Costs(CZK)
    with transaction(tmp_path / "Catalog" / DATABASE) as db:
        assert db.exec_driver_sql("SELECT count(*) FROM cost_sheet").scalar() == 2
    with pytest.raises(IntegrityError), transaction(tmp_path / "Catalog" / DATABASE, write=True) as db:
        db.exec_driver_sql("DELETE FROM cost_material")


def test_currency_zero_and_lock(catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Part")).id
    shop = catalog.workshop
    assert shop.currency() == (CZK, False)
    unit = Currency("EUR", 2)
    shop.set_currency(unit)
    with pytest.raises(CatalogError):
        shop.save_costs(pid, Costs(CZK, manual=0))
    shop.save_costs(pid, Costs(unit, sale=0))
    assert shop.currency() == (unit, True)
    assert unit.display(shop.costs(pid).sale) == "0.00 EUR" and unit.display(None) == "Unknown"
    with pytest.raises(CatalogError):
        shop.set_currency(CZK)
    with pytest.raises(CatalogError):
        shop.save_costs(pid, Costs(unit, "estimate", batch=Batch(0)))


def test_upgrade_files_and_reopen(tmp_path: Path, store: LibraryStore) -> None:
    scripts = tmp_path / "old"
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__", "0004*", "0005*", "0006*", "0007*"))
    session = LibraryStore(store.folders, Schema(scripts)).acquire(tmp_path, name="Products")
    try:
        old = session.library
        assert old.revision == "0003_files"
        pid = session.catalog.create(Metadata("Fixture")).id
        source = tmp_path / "part.obj"
        source.write_bytes(b"part")
        files = session.catalog.files
        assets = files.import_files(pid, files.review([source]).accepted)
    finally:
        session.close()
    session = store.acquire(old.location.root, approved=old)
    try:
        assert session.catalog.files.list(pid) == assets
        shop = session.catalog.workshop
        shop.post(Movement(pid, shop.stock(pid).default, "opening", 5))
        shop.save_costs(pid, Costs(CZK, "estimate", batch=example()))
    finally:
        session.close()
    with pytest.raises(CatalogError):
        shop.stock(pid)
    session = store.acquire(old.location.root)
    try:
        assert session.catalog.workshop.stock(pid).total == 5
        assert session.catalog.workshop.costs(pid).effective == 2863
    finally:
        session.close()


def test_catalog_stock_filters_and_cost_sort(catalog: Catalog) -> None:
    from makerhub.domain.catalog import Query, View

    first = catalog.create(Metadata("A", tags=("Wood",))).id
    other = catalog.create(Metadata("B")).id
    third = catalog.create(Metadata("C")).id
    shop = catalog.workshop
    lid = shop.stock(first).default
    shop.configure(first, lid, 3)
    shop.configure(other, lid, 0)
    shop.post(Movement(first, lid, "opening", 3))
    shop.save_costs(first, Costs(CZK, "estimate", batch=example()))
    shop.save_costs(other, Costs(CZK, manual=0))
    assert catalog.get(first).low_stock and catalog.get(first).cost == 2863
    assert catalog.get(other).low_stock and not catalog.get(third).low_stock
    for name, found in (("In stock", {first}), ("Out of stock", {other, third}), ("Low stock", {first, other})):
        page = catalog.browse(Query(filters=(("stock", (name,)),)))
        assert page.count == len(found) and {r.id for r in page.rows} == found
    assert catalog.browse(Query(filters=(("stock", ("Low stock",)), ("tag", ("Wood",))))).count == 1
    assert [r.id for r in catalog.browse(view=View(sort="cost")).rows] == [third, other, first]
    assert catalog.browse(view=View(sort="stock", descending=True)).rows[0].id == first
