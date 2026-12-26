from dataclasses import replace
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import Batch, Costs, Currency
from makerhub.domain.inventory import MAX_INT, Movement
from makerhub.domain.labels import Preset
from makerhub.domain.models import Theme
from makerhub.domain.sales import Return, ReturnLine, Sale, SaleLine
from makerhub.services.catalog import Catalog
from makerhub.storage.backups import Backups
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


def line(catalog: Catalog, name: str = "Coaster", *, cost: int | None = 2600) -> SaleLine:
    pid = catalog.create(Metadata(name)).id
    shop = catalog.workshop
    lid = shop.stock(pid).default
    shop.post(Movement(pid, lid, "opening", 5))
    if cost is not None:
        shop.save_costs(pid, Costs(Currency(), manual=cost, sale=10_000))
    return SaleLine(pid, lid, 3, 10_000, 100)


def test_partial_returns_and_frozen_costs(catalog: Catalog) -> None:
    sales, shop = catalog.sales, catalog.workshop
    part = line(catalog)
    pid = part.product
    sale = Sale((part,), date(2026, 9, 10), "Stall 3", "Cash")
    review = sales.preview(sale)
    assert shop.stock(pid).total == 5 and review.changes[0].after == 2
    saved = sales.post(sale, expected=review)
    assert saved == sales.post(sale) == review.receipt
    assert (saved.net.revenue, saved.net.cost, saved.net.margin) == (29900, 7800, 22100)
    assert saved.items[0].source == "manual"
    shop.save_costs(pid, Costs(Currency(), manual=9999, sale=8))
    catalog.update(pid, Metadata("Renamed"))
    catalog.archive(pid, True)
    assert sales.receipt(saved.id) == saved
    stock = shop.stock(pid)
    assert stock.total == 2
    with pytest.raises(CatalogError):
        stock.entries[-1].correction()
    with pytest.raises(CatalogError):
        shop.post(Movement(pid, part.location, "reversal", 3, reversal_of=stock.entries[-1].id))
    with pytest.raises(CatalogError):
        sales.post(replace(sale, note="Changed"))
    with pytest.raises(CatalogError):
        sales.post(Sale((replace(part, quantity=1),)))
    for n, cents in enumerate((9967, 9966, 9967), 1):
        request = Return(saved.id, (ReturnLine(1, 1),), date(2026, 9, 10+n), f"Back {n}")
        before = sales.preview(request)
        assert before.refund.amounts == (cents,)
        updated = sales.post(request, expected=before)
        assert updated == sales.post(request)
        assert updated.returns[-1].totals.margin == cents - 2600
        assert shop.stock(pid).total == 2+n
        with pytest.raises(CatalogError):
            shop.stock(pid).entries[-1].correction()
    assert updated.state == "Returned" and updated.net.margin == updated.net.revenue == 0
    assert updated.original == saved.original
    with pytest.raises(CatalogError):
        sales.post(Return(saved.id, (ReturnLine(1, 1),)))
    with pytest.raises(CatalogError):
        updated.reverse()


def test_basket_shortage_unknown_and_reversal(catalog: Catalog) -> None:
    sales, shop = catalog.sales, catalog.workshop
    a, b = line(catalog), line(catalog, "Pins", cost=None)
    other = shop.location("Counter")
    for lines in ((a, b, b), (a, replace(b, location=other)), (a, replace(b, discount=30_001))):
        with pytest.raises(CatalogError):
            sales.post(Sale(lines))
        assert not sales.history() and shop.stock(a.product).total == shop.stock(b.product).total == 5
    shop.post(Movement(b.product, other, "opening", 1))
    request = Sale((a, b, replace(b, location=other, quantity=1, discount=0)))
    result = sales.post(request)
    assert sales.history(a.product) == sales.history(b.product) == (result,)
    assert result.items[1].source == "unknown" and result.net.margin is None
    assert result.net.revenue == 69800 and result.net.cost is None
    assert shop.stock(b.product).total == 2 and shop.currency()[1]
    shop.save_costs(b.product, Costs(Currency(), manual=0))
    assert sales.receipt(result.id).net.margin is None
    for parts in ((), (ReturnLine(0, 1),), (ReturnLine(2, 4),), (ReturnLine(2, 1), ReturnLine(2, 1))):
        with pytest.raises(CatalogError):
            sales.post(Return(result.id, parts))
    partial = sales.post(Return(result.id, (ReturnLine(3, 1), ReturnLine(1, 2))))
    assert partial.remaining == (1, 3, 0) and partial.state == "Partial return"
    assert partial.returns[0].amounts == (10000, 19933)
    assert shop.stock(b.product).total == 3
    with pytest.raises(CatalogError):
        sales.post(result.reverse())
    final = sales.post(partial.reverse(note="Cancel remainder"))
    assert final.net.revenue == 0 and final.net.margin == 0 and final.original.margin is None
    assert shop.stock(a.product).total == 5 and shop.stock(b.product).total == 6
    assert next(p.balance for p in shop.stock(b.product).locations if p.id == other) == 1


def test_stale_review_signed_margin_and_validation(catalog: Catalog) -> None:
    sales, shop = catalog.sales, catalog.workshop
    a = line(catalog, cost=None)
    request = Sale((a,))
    before = sales.preview(request)
    shop.save_costs(a.product, Costs(Currency(), "estimate", batch=Batch(1, (), (), 10001, 0, 0)))
    with pytest.raises(CatalogError, match="changed"):
        sales.post(request, expected=before)
    assert shop.stock(a.product).total == 5
    for bad in (Sale(()), Sale((replace(a, quantity=0),)), Sale((replace(a, unit_price=MAX_INT),)),
                Sale((replace(a, discount=-1),)), Sale((a,), note="\x00")):
        with pytest.raises(CatalogError):
            sales.post(bad)
    saved = sales.post(request)
    assert saved.items[0].source == "estimate" and saved.currency.display(saved.net.margin) == "-1.03 CZK"
    old = sales.preview(saved.reverse())
    sales.post(Return(saved.id, (ReturnLine(1, 1),)))
    with pytest.raises(CatalogError):
        sales.post(old.refund.request, expected=old)
    assert shop.stock(a.product).total == 3


def test_atomic_rollback_restart_and_backup(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Store")
    root = session.library.location.root
    sales = session.catalog.sales
    try:
        a, b = line(session.catalog, cost=None), line(session.catalog, "Tray", cost=None)
        request = Sale((a, b))
        assert not session.catalog.workshop.currency()[1]
        with transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("""CREATE TRIGGER broken_sale BEFORE INSERT ON sale_line WHEN NEW.line_no=2
                                  BEGIN SELECT RAISE(ABORT,'disk error'); END""")
        with pytest.raises(IntegrityError):
            sales.post(request)
        assert not sales.history() and session.catalog.workshop.stock(a.product).total == 5
        assert not session.catalog.workshop.currency()[1]
        with transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("DROP TRIGGER broken_sale")
        saved = sales.post(request)
        assert session.catalog.workshop.currency()[1]
    finally:
        session.close()
    with pytest.raises(CatalogError):
        sales.history()
    session = store.acquire(root)
    try:
        sales = session.catalog.sales
        assert sales.post(request) == saved and session.catalog.workshop.stock(b.product).total == 2
        credit = Return(saved.id, (ReturnLine(1, 1),))
        expected = sales.post(credit)
        preset = Preset("Stall", 48000, 25000, True)
        session.catalog.save_label_preset(preset)
        backups = Backups(store.folders, tmp_path / "profile")
        folder = tmp_path / "Packages"
        folder.mkdir()
        summary = backups.summary(session.library, Meter())
        package = backups.create(summary, folder, Theme.LIGHT, Meter())
        plan = backups.plan(package.path, backups.preview(package.path, Meter()), None, tmp_path, "Copy", None)
        backups.publish(plan, Meter())
    finally:
        session.close()
    restored = store.acquire(plan.target)
    try:
        assert restored.catalog.label_presets() == (preset,)
        assert restored.catalog.sales.post(credit) == expected
        assert restored.catalog.workshop.stock(a.product).total == 3
        with transaction(plan.target / DATABASE, write=True) as db:
            db.exec_driver_sql("INSERT INTO posting VALUES (?, 'sale','2026-10-10',2000,NULL,NULL,NULL)",
                               (uuid4().hex,))
        with pytest.raises(CatalogError, match="history"):
            inspect_database(plan.target / DATABASE, restored.library.location.library_id, Meter())
    finally:
        restored.close()


def test_zero_cost_and_free_item_are_known(catalog: Catalog) -> None:
    part = line(catalog, cost=0)
    request = Sale((replace(part, unit_price=0, discount=0),))
    receipt = catalog.sales.post(request)
    assert receipt.net.revenue == receipt.net.cost == receipt.net.margin == 0
    assert receipt.items[0].source == "manual" and receipt.items[0].unit_cost == 0
    assert catalog.workshop.stock(part.product).total == 2
    assert catalog.sales.post(receipt.reverse()).returns[0].amounts == (0,)
    with pytest.raises(CatalogError):
        catalog.sales.receipt("")


def test_failed_return_keeps_original_sale(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="TestSale")
    try:
        catalog = session.catalog
        a, b = line(catalog), line(catalog, "Pins")
        original = catalog.sales.post(Sale((a, b)))
        credit = original.reverse()
        db_file = session.library.location.root / DATABASE
        with transaction(db_file, write=True) as db:
            db.exec_driver_sql("""CREATE TRIGGER broken_return BEFORE INSERT ON sale_return_line
                WHEN (SELECT count(*) FROM sale_return_line)=1
                BEGIN SELECT RAISE(ABORT,'disk error'); END""")
        with pytest.raises(IntegrityError):
            catalog.sales.post(credit)
        assert catalog.sales.receipt(original.id) == original
        assert catalog.workshop.stock(a.product).total == catalog.workshop.stock(b.product).total == 2
        with transaction(db_file, write=True) as db:
            db.exec_driver_sql("DROP TRIGGER broken_return")
        assert catalog.sales.post(credit).state == "Returned"
        assert catalog.workshop.stock(a.product).total == catalog.workshop.stock(b.product).total == 5
    finally:
        session.close()
