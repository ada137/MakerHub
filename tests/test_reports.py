from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from makerhub.domain.assets import Cancelled
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import SCALE, Costs, Currency
from makerhub.domain.inventory import Movement
from makerhub.domain.production import Actuals, MaterialMove, MaterialProfile, Step, Use, Work
from makerhub.domain.reports import Cell, Kind, Request
from makerhub.domain.sales import Return, ReturnLine, Sale, SaleLine
from makerhub.services.catalog import Catalog

LAST = date(2024, 2, 29)
NEXT = date(2024, 3, 1)


def rows(catalog: Catalog, kind: Kind, start: date | None = None, end: date | None = None,
         *, daily: bool = False) -> list[dict[str, Cell]]:
    table = catalog.reports.run(Request(kind, start, end, daily)).table
    return [dict(zip(table.headers, row, strict=True)) for row in table.rows]


def stocked(catalog: Catalog, name: str) -> SaleLine:
    pid = catalog.create(Metadata(name)).id
    lid = catalog.workshop.stock(pid).default
    catalog.workshop.post(Movement(pid, lid, "opening", 5, LAST))
    return SaleLine(pid, lid, 3, 10000, 100)


def test_empty_reports_bad_ranges_and_closed_library(catalog: Catalog) -> None:
    reports = catalog.reports
    for kind in Kind:
        assert rows(catalog, kind) == []
        if not kind.current:
            assert rows(catalog, kind, daily=True) == []
    assert not reports.dashboard().recent.rows
    for request in (Request(Kind.SALES, NEXT, LAST), Request(Kind.STOCK, LAST),
                    Request(Kind.USE, datetime.now()), Request(Kind.MATERIALS, daily=True)):
        with pytest.raises(CatalogError):
            reports.run(request)
    with pytest.raises(Cancelled):
        reports.run(Request(Kind.PRODUCTION), lambda: True)
    catalog.close()
    with pytest.raises(CatalogError, match="closed"):
        reports.dashboard()


def test_sales_by_business_day_use_frozen_values_and_exact_partial_refunds(catalog: Catalog) -> None:
    sales, shop = catalog.sales, catalog.workshop
    part = stocked(catalog, "Žlutý")
    shop.save_costs(part.product, Costs(Currency(), manual=2600, sale=10000))
    original = sales.post(Sale((part,), LAST, "Event", "Note"))
    shop.save_costs(part.product, Costs(Currency(), manual=5000, sale=20000))
    catalog.update(part.product, Metadata("Later"))
    partial = sales.post(Return(original.id, (ReturnLine(1, 1),), NEXT))
    sale, = rows(catalog, Kind.SALES, LAST, LAST)
    assert (sale["Product"], sale["Revenue"], sale["Est. margin"]) == ("Žlutý", 299, 221)
    assert (sale["Cost source"], sale["Discount"], sale["Currency"]) == ("manual", 1, "CZK")
    refund, = rows(catalog, Kind.SALES, NEXT)
    assert (refund["Date"], refund["Pieces"], refund["Revenue"]) == (NEXT, -1, Decimal("-99.67"))
    assert (refund["Cost"], refund["Est. margin"]) == (-26, Decimal("-73.67"))
    totals = catalog.reports.run(Request(Kind.SALES))
    assert dict(totals.metrics)["Net revenue"] == Currency().display(partial.net.revenue)
    assert dict(totals.metrics)["Est. margin"] == Currency().display(partial.net.margin)
    sales.post(partial.reverse(day=NEXT))
    assert [r["Revenue"] for r in rows(catalog, Kind.SALES, daily=True)] == [-299, 299]
    assert dict(catalog.reports.run(Request(Kind.SALES)).metrics)["Est. margin"] == "0.00 CZK"
    assert [r["Change"] for r in rows(catalog, Kind.STOCK_LOG, daily=True)] == [3, 2]


def test_unrelated_unknown_costs_do_not_cancel(catalog: Catalog) -> None:
    a, b = stocked(catalog, "One"), stocked(catalog, "Two")
    first = catalog.sales.post(Sale((a,), LAST))
    catalog.sales.post(first.reverse(day=NEXT))
    second = catalog.sales.post(Sale((b,), NEXT))
    mixed, = rows(catalog, Kind.SALES, NEXT, daily=True)
    assert mixed["Pieces"] == mixed["Revenue"] == 0
    assert mixed["Cost"] is mixed["Est. margin"] is None
    catalog.sales.post(second.reverse(day=NEXT))
    net = catalog.reports.run(Request(Kind.SALES))
    assert net.missing == 4 and dict(net.metrics)["Cost"] == "0.00 CZK"


def test_dashboard_thresholds_stock_only_sales_and_archives(catalog: Catalog) -> None:
    a = stocked(catalog, "Desk")
    shop = catalog.workshop
    other = shop.location("Counter")
    shop.configure(a.product, a.location, 5)
    shop.post(Movement(a.product, other, "production", 2, NEXT))
    assert not catalog.reports.dashboard().low.rows
    shop.post(Movement(a.product, a.location, "sale", -2, LAST))
    b = catalog.create(Metadata("Out")).id
    shop.configure(b, other, 0)
    dash = catalog.reports.dashboard()
    assert dict(dash.counts) == {"Unarchived products": "2", "Pieces on hand": "5",
                                 "Planned jobs": "0", "In progress": "0", "Low stock": "2"}
    assert [r[:3] for r in dash.low.rows] == [("Desk", "Product", 5), ("Out", "Product", 0)]
    assert dash.recent.rows[0][:3] == (LAST, "Stock · sale", "Desk")
    assert not rows(catalog, Kind.SALES)
    assert sum(r["Change"] for r in rows(catalog, Kind.STOCK_LOG)) == 5
    stock = rows(catalog, Kind.STOCK)
    assert {r["Location"]: r["On hand"] for r in stock if r["Product"] == "Desk"} == {"Default": 3, "Counter": 2}
    assert stock[-1]["Location"] == "Counter" and stock[-1]["On hand"] == 0
    catalog.archive(a.product, True)
    assert len(catalog.reports.dashboard().low.rows) == 1
    assert rows(catalog, Kind.STOCK)[0]["Overall status"] == "Archived"


def test_jobs_and_consumption_do_not_multiply_steps_or_erase_history(catalog: Catalog) -> None:
    prod = catalog.production
    pid = catalog.create(Metadata("Mini")).id
    lid = catalog.workshop.stock(pid).default
    mid = prod.save_material(MaterialProfile("Resin", "UV", "L", lid, 500*SCALE, threshold=100*SCALE))
    prod.post_material(MaterialMove(mid, lid, "opening", 250*SCALE, LAST))
    recipe = prod.save_recipe(pid, "Resin", (Step("Print"), Step("Finish")))
    job = prod.schedule(recipe.id, 5, lid, LAST)
    assert dict(catalog.reports.dashboard().counts)["Planned jobs"] == "1"
    assert not rows(catalog, Kind.PRODUCTION)
    work = (Work(recipe.steps[0].id, None, 3600, uses=(Use(mid, lid, 125*SCALE),)),
            Work(recipe.steps[1].id, None, 120, uses=(Use(mid, lid, 25*SCALE),)))
    prod.complete(job.id, Actuals(4, 1, work, note="One rejected"))
    dash = catalog.reports.dashboard()
    assert dict(dash.counts)["Planned jobs"] == "0"
    assert len(dash.recent.rows) == 2 and dash.low.rows[0][:4] == ("Resin", "Material", Decimal("0.1"), "L")
    assert rows(catalog, Kind.MATERIALS)[0]["On hand"] == Decimal("0.1")
    prod.save_material(replace(prod.resources().supply(mid).profile, rate=1000*SCALE))
    prod.reverse(job.id, "Duplicate", day=NEXT)
    batch, = rows(catalog, Kind.PRODUCTION, end=LAST)
    assert [batch[k] for k in ("Jobs", "Good", "Rejected", "Seconds", "Batch cost")] == [1, 4, 1, 3720, 75]
    undo, = rows(catalog, Kind.PRODUCTION, NEXT, NEXT, daily=True)
    assert [undo[k] for k in ("Jobs", "Good", "Rejected", "Seconds", "Batch cost")] == [-1, -4, -1, -3720, -75]
    assert [r["Used"] for r in rows(catalog, Kind.USE, daily=True)] == [-150, 150]
    assert {r["Step"] for r in rows(catalog, Kind.USE, NEXT)} == {"Print", "Finish"}
    assert [r["Change"] for r in rows(catalog, Kind.MATERIAL_LOG, daily=True)] == [150, 100]
    assert [r["Change"] for r in rows(catalog, Kind.STOCK_LOG)] == [-4, 4]
    assert len(catalog.reports.dashboard().recent.rows) == 3


def test_material_dimensions_and_manual_corrections(catalog: Catalog) -> None:
    prod = catalog.production
    lid = catalog.workshop.location("Shelf")
    for unit in ("kg", "g", "m²", "piece", "L"):
        mid = prod.save_material(MaterialProfile("Item " + unit, "Type", unit, lid))
        prod.post_material(MaterialMove(mid, lid, "opening", 2*SCALE, LAST))
        prod.post_material(MaterialMove(mid, lid, "use", -SCALE, LAST))
        prod.post_material(replace(prod.history(mid)[1].correction("Error"), day=NEXT))
    grouped = rows(catalog, Kind.USE, LAST, LAST, daily=True)
    assert {r["Unit"]: r["Used"] for r in grouped} == {"g": 2, "piece": 1, "mm²": 1, "mL": 1}
    assert sum(r["Used"] for r in rows(catalog, Kind.USE, NEXT) if r["Unit"] == "g") == -2
    assert len(catalog.reports.dashboard().recent.rows) == 12


def test_all_rejects_count_without_finished_stock_and_unknown_input(catalog: Catalog) -> None:
    prod = catalog.production
    pid = catalog.create(Metadata("Failed print")).id
    lid = catalog.workshop.stock(pid).default
    recipe = prod.save_recipe(pid, "Sample", (Step("Print"),))
    for day, cost in ((LAST, 340), (NEXT, None)):
        job = prod.schedule(recipe.id, 2, lid, day)
        prod.complete(job.id, Actuals(0, 2, (Work(recipe.steps[0].id, None, 60),), labor=cost, note="All rejected"))
    assert not rows(catalog, Kind.STOCK_LOG)
    assert rows(catalog, Kind.STOCK)[0]["On hand"] == 0
    assert catalog.reports.dashboard().recent.rows[0][2] == "Failed print"
    unknown, known = rows(catalog, Kind.PRODUCTION, daily=True)
    assert known["Good"] == 0 and known["Rejected"] == 2 and known["Batch cost"] == Decimal("3.40")
    assert unknown["Batch cost"] is None
    report = catalog.reports.run(Request(Kind.PRODUCTION))
    assert report.missing == 1 and dict(report.metrics)["Batch cost"] == "Unknown"


def test_multiline_sale_and_stock_correction_are_independent(catalog: Catalog) -> None:
    a, b = stocked(catalog, "One"), stocked(catalog, "Two")
    shop = catalog.workshop
    shop.save_costs(a.product, Costs(Currency(), manual=1000))
    paid = catalog.sales.post(Sale((a, b), LAST))
    updated = catalog.sales.post(Return(paid.id, (ReturnLine(2, 3), ReturnLine(1, 1)), NEXT))
    assert len(catalog.reports.dashboard().recent.rows) == 4
    sales = catalog.reports.run(Request(Kind.SALES))
    assert len(sales.table.rows) == 4 and sales.missing == 2
    assert dict(sales.metrics)["Est. margin"] == Currency().display(updated.net.margin)
    assert [r["Pieces"] for r in rows(catalog, Kind.SALES, daily=True)] == [-4, 6]
    shop.post(Movement(b.product, b.location, "damage", -1, LAST))
    shop.post(replace(shop.stock(b.product).entries[-1].correction(), day=NEXT))
    assert [r["Change"] for r in rows(catalog, Kind.STOCK_LOG, daily=True)] == [5, 3]
    assert sum(r["On hand"] for r in rows(catalog, Kind.STOCK)) == 8
    assert catalog.reports.run(Request(Kind.SALES)) == sales
