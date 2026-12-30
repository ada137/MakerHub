"""Settings, cost snapshots, direct recording and reconciliation across restarts."""

import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from openpyxl import load_workbook
import pytest

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import SCALE, Currency
from makerhub.domain.models import Theme
from makerhub.domain.production import (
    Actuals, Equipment, Ingredient, MaterialMove, MaterialProfile, Plan, ProductionSettings, Progress, Step, Use, Work,
)
from makerhub.domain.reports import Kind, Request
from makerhub.domain.sales import Sale, SaleLine
from makerhub.services.catalog import Catalog
from makerhub.storage.backups import Backups
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


def gift(catalog: Catalog, count: int = 5) -> Plan:
    pid = catalog.create(Metadata("Gift")).id
    return Plan(pid, count, catalog.workshop.stock(pid).default)


def test_quick_plan_restart_and_overrun(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Gifts")
    root = session.library.location.root
    try:
        prod = session.catalog.production
        plan = gift(session.catalog)
        for count in (0, -1, True, 2.5):
            with pytest.raises(CatalogError):
                prod.plan(replace(plan, planned=count))
        job = prod.plan(plan)
        assert not job.recipe and not prod.recipes(plan.product)
        for count in (-1, 1.5, True):
            with pytest.raises(CatalogError):
                prod.save_progress(Progress(job, 0, count))
        saved = prod.save_progress(Progress(job, 3, 1))
        assert saved == prod.save_progress(Progress(saved, 3, 1))
    finally:
        session.close()
    session = store.acquire(root)
    try:
        prod = session.catalog.production
        job, = prod.jobs()
        assert job.percent == 60 and job.remaining == 2
        for good, percent in ((3, 60), (5, 100), (4, 80), (7, 100)):
            job = prod.save_progress(Progress(job, good, 5, reason="Recount"))
            assert job.percent == percent and job.active
            assert session.catalog.workshop.stock(plan.product).total == good
        with pytest.raises(CatalogError, match="Explain"):
            prod.complete(job.id, Actuals(7, 5))
        saved = prod.complete(job.id, Actuals(7, 5, note="Extra pieces"))
        assert saved.job.accepted == 7 and saved.estimate.total is None
        assert session.catalog.workshop.stock(plan.product).total == 7
        prod.reverse(job.id, "Correction")
        assert session.catalog.workshop.stock(plan.product).total == 0
    finally:
        session.close()


def test_settings_and_direct_atomicity(catalog: Catalog) -> None:
    prod = catalog.production
    rules = prod.settings()
    assert rules == ProductionSettings(False, True, False, False, False, True)
    plan = gift(catalog)
    existing = prod.plan(plan)
    mid = prod.save_material(MaterialProfile("Wood", "Piece", "piece", plan.location, 2*SCALE))
    recipe = prod.save_recipe(plan.product, "Wood", (Step("Cut", materials=(Ingredient(mid, SCALE),)),))
    planned = replace(plan, recipe=recipe.id, method="calculate")
    prod.save_settings(replace(rules, require_recipe=True))
    with pytest.raises(CatalogError, match="recipe"):
        prod.plan(replace(plan, method="manual", total=0))
    assert prod.plan(planned).estimate_total == 1000
    prod.save_settings(replace(rules, require_estimate=True))
    assert prod.plan(replace(plan, method="manual", total=0)).estimate_total == 0
    with pytest.raises(CatalogError, match="estimate"):
        prod.plan(plan)
    prod.save_settings(replace(rules, require_estimate=True, require_recipe=True))
    assert prod.plan(planned).estimate_total == 1000
    prod.save_material(replace(prod.resources().supply(mid).profile, rate=None))
    with pytest.raises(CatalogError, match="estimate"):
        prod.plan(planned)
    assert prod.edit(existing, replace(plan, notes="Later")).notes == "Later"
    prod.complete(existing.id, Actuals(5, 0))
    before = prod.jobs()
    preview = prod.direct(plan, Actuals(5, 0))
    assert prod.jobs() == before
    prod.save_settings(replace(rules, allow_direct=False))
    with pytest.raises(CatalogError):
        prod.complete(preview.job.id, preview.actuals, expected=preview)
    with pytest.raises(CatalogError):
        prod.direct(plan, Actuals(5, 0))
    prod.save_settings(replace(rules, require_material=True))
    with pytest.raises(CatalogError, match="material"):
        prod.direct(plan, Actuals(5, 0))
    prod.save_settings(replace(rules, require_time=True))
    with pytest.raises(CatalogError, match="time"):
        prod.direct(plan, Actuals(5, 0))
    prod.save_settings(replace(rules, require_material=True, require_time=True))
    actual = Actuals(5, 0, (Work("", None, 60, uses=(Use(mid, plan.location, SCALE),)),))
    with pytest.raises(CatalogError, match="requires"):
        prod.direct(plan, actual)
    assert prod.jobs() == before
    prod.post_material(MaterialMove(mid, plan.location, "opening", SCALE))
    review = prod.direct(plan, actual)
    saved = prod.complete(review.job.id, actual, expected=review)
    assert saved.source == "Partial" and saved.estimate.total is None
    assert prod.complete(review.job.id, actual, expected=review) == saved
    assert len(prod.jobs()) == len(before)+1 and prod.resources().supply(mid).total == 0
    prod.save_material(replace(prod.resources().supply(mid).profile, rate=3*SCALE))
    corrected = prod.adjust_cost(prod.preview_cost(saved.job.id, None, "Supplier confirmed"))
    assert corrected.original == saved.estimate and corrected.estimate.total == 300
    assert prod.resources().supply(mid).total == 0


def test_optional_cost_history_reports_and_sales(store: LibraryStore, tmp_path: Path) -> None:
    session = store.acquire(tmp_path, name="Costs")
    try:
        catalog = session.catalog
        prod, shop = catalog.production, catalog.workshop
        shop.set_currency(Currency("EUR"))
        plan = gift(catalog, 10)
        rules = replace(prod.settings(), require_estimate=True)
        prod.save_settings(replace(rules, track_costs=False))
        job = prod.plan(plan)
        saved = prod.complete(job.id, Actuals(10, 2))
        assert saved.estimate.total is None and not saved.job.sheet
        report = catalog.reports.run(Request(Kind.PRODUCTION))
        assert "Batch cost" not in report.table.headers
        with pytest.raises(CatalogError):
            prod.preview_cost(job.id, 1000, "Hidden")
        prod.save_settings(replace(prod.settings(), track_costs=True))
        assert prod.settings() == rules
        report = catalog.reports.run(Request(Kind.PRODUCTION))
        assert report.missing == 1 and dict(report.metrics)["Batch cost"] == "Unknown"
        csv_file = tmp_path / "unknown.csv"
        catalog.files.exports.report(csv_file, report)
        with csv_file.open(encoding="utf-8-sig") as file:
            assert next(csv.DictReader(file))["Batch cost"] == "Unknown"
        first = prod.preview_cost(job.id, 2000, "Invoice")
        old = prod.preview_cost(job.id, 1500, "Stale")
        updated = prod.adjust_cost(first)
        assert prod.adjust_cost(first) == updated
        with pytest.raises(CatalogError):
            prod.adjust_cost(old)
        prod.use_estimate(job.id)
        sale = catalog.sales.post(Sale((SaleLine(plan.product, plan.location, 2, 400),)))
        stock = shop.stock(plan.product)
        corrected = prod.adjust_cost(prod.preview_cost(job.id, 1800, "Discount"))
        assert [x.estimate.unit for x in corrected.history] == [200, 180]
        assert corrected.original == saved.estimate and corrected.source == "Manual"
        assert shop.costs(plan.product).effective == 200 and shop.stock(plan.product) == stock
        assert catalog.sales.history() == (sale,) and sale.items[0].unit_cost == 200
        report = catalog.reports.run(Request(Kind.PRODUCTION))
        row, = report.table.rows
        assert row[report.table.headers.index("Batch cost")] == 18
        assert row[report.table.headers.index("Unit cost")] == Decimal("1.80")
        assert not report.missing
        path = tmp_path / "costs.xlsx"
        catalog.files.exports.report(path, report)
        book = load_workbook(path)
        fields, values = book.active.values
        assert dict(zip(fields, values, strict=True))["Unit cost"] == 1.8
        book.close()
        prod.save_settings(replace(rules, track_costs=False))
        prod.save_settings(rules)
        assert prod.record(job.id) == corrected
        inspect_database(session.library.location.root / DATABASE, session.library.location.library_id, Meter())
    finally:
        session.close()


def test_manual_zero_rejects_and_reversal(catalog: Catalog) -> None:
    prod = catalog.production
    plan = gift(catalog)
    job = prod.save_progress(Progress(prod.plan(plan), 0, 5))
    assert job.percent == 0 and job.remaining == 5
    with pytest.raises(CatalogError):
        prod.complete(job.id, Actuals(0, 0, note="No output"))
    actual = Actuals(0, 5, note="Failed", method="manual", manual_total=0)
    saved = prod.complete(job.id, actual)
    assert saved.estimate.total == 0 and saved.estimate.unit is None
    with pytest.raises(CatalogError, match="No priced inputs"):
        prod.preview_cost(job.id, None, "Recalculate")
    updated = prod.adjust_cost(prod.preview_cost(job.id, 1200, "Waste"))
    assert updated.estimate.unit is None
    prod.reverse(job.id, "Wrong batch")
    with pytest.raises(CatalogError):
        prod.preview_cost(job.id, 1, "Revision")
    assert not catalog.workshop.stock(plan.product).entries


def test_combined_workflow_restore(store: LibraryStore, tmp_path: Path) -> None:
    session = store.acquire(tmp_path, name="Combined")
    try:
        catalog = session.catalog
        plan = replace(gift(catalog, 100), day=date(2026, 4, 30))
        prod = catalog.production
        job = prod.save_progress(Progress(prod.plan(plan), 25, 0, date(2026, 5, 1)))
        catalog.sales.post(Sale((SaleLine(plan.product, plan.location, 10, 500),)))
        job = prod.save_progress(Progress(job, 45, 0, date(2026, 5, 2)))
        actual = Actuals(45, 0, note="Enough pieces made", method="manual", manual_total=2000)
        review = prod.preview(job.id, actual, day=date(2026, 5, 3))
        saved = prod.complete(job.id, actual, expected=review)
        assert saved.job.day == plan.day and saved.day == date(2026, 5, 3)
        result = prod.adjust_cost(prod.preview_cost(job.id, 1800, "Updated invoice"))
        prod.save_settings(ProductionSettings(require_time=True))
        folder = tmp_path / "packages"
        folder.mkdir()
        backups = Backups(store.folders, tmp_path / "profile")
        package = backups.create(backups.summary(session.library, Meter()), folder, Theme.LIGHT, Meter())
    finally:
        session.close()
    restore = backups.plan(package.path, backups.preview(package.path, Meter()), None, tmp_path, "Copy", None)
    backups.publish(restore, Meter())
    for root in (session.library.location.root, restore.target):
        reopened = store.acquire(root)
        try:
            catalog = reopened.catalog
            assert catalog.production.settings().require_time and catalog.production.record(job.id) == result
            assert catalog.workshop.stock(plan.product).total == 35 and len(catalog.sales.history()) == 1
            report = catalog.reports.run(Request(Kind.PRODUCTION))
            assert dict(report.metrics) == {"Net jobs": "1", "Good": "45", "Rejected": "0", "Batch cost": "18.00 CZK"}
            assert not catalog.reports.run(Request(Kind.PRODUCTION, plan.day, plan.day)).table.rows
            for day, pieces in ((1, 25), (2, 20), (3, 0)):
                when = date(2026, 5, day)
                daily = catalog.reports.run(Request(Kind.PRODUCTION, when, when, daily=True))
                assert dict(daily.metrics)["Good"] == str(pieces)
                assert dict(daily.metrics)["Net jobs"] == ("1" if day == 3 else "0")
            assert dict(catalog.reports.run(Request(Kind.SALES)).metrics)["Est. margin"] == "Unknown"
        finally:
            reopened.close()


def test_reprice_untracked_inputs_and_validate_restore(store: LibraryStore, tmp_path: Path) -> None:
    session = store.acquire(tmp_path, name="Workshop")
    try:
        catalog = session.catalog
        prod = catalog.production
        plan = gift(catalog, 2)
        mid = prod.save_material(MaterialProfile("Wood", "Piece", "piece", plan.location, 2*SCALE))
        prod.post_material(MaterialMove(mid, plan.location, "opening", 3*SCALE))
        machine = prod.save_machine(Equipment("Saw", "Cutting", hourly=10*SCALE, inclusive=True))
        rules = ProductionSettings(require_material=True, require_time=True)
        prod.save_settings(replace(rules, track_costs=False))
        job = prod.plan(plan)
        work = Work("", machine, 1800, uses=(Use(mid, plan.location, 2*SCALE),))
        unpriced = prod.complete(job.id, Actuals(0, 2, (work,), note="Breakage"))
        assert not unpriced.job.sheet and unpriced.estimate.total is None
        assert prod.resources().supply(mid).total == SCALE
        prod.save_settings(rules)
        assert prod.record(job.id).source == "Unknown"
        review = prod.preview_cost(job.id, None, "Supplier prices")
        priced = prod.adjust_cost(review)
        assert priced.source == "Calculated" and priced.estimate.total == 900 and priced.estimate.unit is None
        assert prod.resources().supply(mid).total == SCALE and not catalog.workshop.stock(plan.product).entries
        assert prod.adjust_cost(review) == priced
        with pytest.raises(CatalogError, match="another adjustment"):
            prod.adjust_cost(replace(review, total=900, batch=None))
        # A second all-reject job has the same product and output but different actuals.
        other = prod.plan(plan)
        less = replace(work, uses=(Use(mid, plan.location, SCALE),))
        prod.complete(other.id, Actuals(0, 2, (less,), note="Warped"))
        folder = tmp_path / "packages"
        folder.mkdir()
        backups = Backups(store.folders, tmp_path / "profile")
        package = backups.create(backups.summary(session.library, Meter()), folder, Theme.LIGHT, Meter())
    finally:
        session.close()
    restore = backups.plan(package.path, backups.preview(package.path, Meter()), None, tmp_path, "Copy", None)
    backups.publish(restore, Meter())
    restored = store.acquire(restore.target)
    try:
        prod = restored.catalog.production
        assert prod.record(job.id) == priced and prod.resources().supply(mid).total == 0
        # Simulate a mismatched adjustment on this disposable copy only.
        db_path = restore.target / DATABASE
        with transaction(db_path, write=True) as db:
            sid = db.exec_driver_sql("SELECT sheet_id FROM production_job WHERE id=?", (other.id,)).scalar_one()
            assert sid
            db.exec_driver_sql("INSERT INTO job_cost VALUES (?,?,2,'2026-12-29','Invalid',NULL,?)",
                               (uuid4().hex, job.id, sid))
        with pytest.raises(CatalogError, match="inconsistent"):
            inspect_database(db_path, restored.library.location.library_id, Meter())
    finally:
        restored.close()
