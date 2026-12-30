"""Cross-ledger production scenarios using disposable Windows libraries."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import SCALE
from makerhub.domain.models import Theme
from makerhub.domain.production import Actuals, MaterialMove, MaterialProfile, Plan, Progress, Step, Use, Work
from makerhub.domain.reports import Kind, Request
from makerhub.domain.sales import Sale, SaleLine
from makerhub.services.catalog import Catalog
from makerhub.storage.backups import Backups
from makerhub.storage.database import DATABASE
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


def test_progress_sale_restart_and_restore(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Workshop")
    root = session.library.location.root
    try:
        catalog = session.catalog
        pid = catalog.create(Metadata("Stand")).id
        prod = catalog.production
        lid = catalog.workshop.stock(pid).default
        recipe = prod.save_recipe(pid, "Main", (Step("Cut"),))
        first = prod.schedule(recipe.id, 100, lid)
        progress = prod.save_progress(Progress(first, 25, 0))
        assert progress.percent == 25 and progress.remaining == 75
        catalog.sales.post(Sale((SaleLine(pid, lid, 10, 100),)))
        assert catalog.workshop.stock(pid).total == 15
        with pytest.raises(CatalogError, match="changed"):
            prod.save_progress(Progress(first, 50, 0))
        with pytest.raises(CatalogError, match="available"):
            prod.save_progress(Progress(progress, 5, 0, reason="Miscount"))
        assert prod.jobs() == (progress,) and catalog.workshop.stock(pid).total == 15
        command = Progress(progress, 45, 0)
        updated = prod.save_progress(command)
        counts = dict(catalog.reports.dashboard().counts)
        assert counts["Planned jobs"] == "0" and counts["In progress"] == "1"
    finally:
        session.close()
    session = store.acquire(root)
    try:
        catalog = session.catalog
        prod = catalog.production
        assert prod.save_progress(command) == updated
        with pytest.raises(CatalogError, match="changed"):
            prod.save_progress(replace(command, reason="Conflicting note"))
        assert prod.save_progress(Progress(updated, 45, 0)) == updated
        stopped = prod.transition(updated, "cancel")
        with pytest.raises(CatalogError):
            prod.transition(stopped, "delete")
        hidden = prod.transition(stopped, "archive")
        assert hidden.state == "Archived" and hidden.accepted == 45
        stopped = prod.transition(hidden, "restore")
        resumed = prod.transition(stopped, "restore")
        assert resumed.state == "In progress" and resumed.accepted == 45
        with pytest.raises(CatalogError, match="available"):
            prod.complete(first.id, Actuals(5, 0, (Work(recipe.steps[0].id, None, 10),), note="Recount"))
        assert prod.jobs() == (resumed,) and catalog.workshop.stock(pid).total == 35
        actual = Actuals(45, 0, (Work(recipe.steps[0].id, None, 10),), note="Enough pieces made")
        saved = prod.complete(first.id, actual)
        assert prod.complete(first.id, actual) == saved
        assert saved.job.summary == "Completed early · 45/100 (45%)"
        assert [x.movement.delta for x in catalog.workshop.stock(pid).entries] == [25, -10, 20]
        assert dict(catalog.reports.dashboard().counts)["In progress"] == "0"
        with pytest.raises(CatalogError):
            prod.reverse(first.id, "Sold")
        backups = Backups(store.folders, tmp_path / "profile")
        folder = tmp_path / "packages"
        folder.mkdir()
        package = backups.create(backups.summary(session.library, Meter()), folder, Theme.LIGHT, Meter())
    finally:
        session.close()
    plan = backups.plan(package.path, backups.preview(package.path, Meter()), None, tmp_path, "Copy", None)
    backups.publish(plan, Meter())
    restored = store.acquire(plan.target)
    try:
        assert restored.catalog.production.record(first.id) == saved
        assert restored.catalog.workshop.stock(pid).total == 35 and len(restored.catalog.sales.history()) == 1
        report = restored.catalog.reports.run(Request(Kind.PRODUCTION))
        assert dict(report.metrics)["Good"] == "45"
    finally:
        restored.close()


def test_completed_early_shortage_correction_and_net_reversal(store: LibraryStore, tmp_path: Path) -> None:
    session = store.acquire(tmp_path, name="Work")
    try:
        catalog = session.catalog
        pid = catalog.create(Metadata("Ring")).id
        prod, shop = catalog.production, catalog.workshop
        lid = shop.stock(pid).default
        mid = prod.save_material(MaterialProfile("Wood", "Piece", "piece", lid, SCALE))
        recipe = prod.save_recipe(pid, "Cut", (Step("Cut"),))
        start = prod.schedule(recipe.id, 100, lid)
        job = prod.save_progress(Progress(start, 80, 0))
        with pytest.raises(CatalogError):
            prod.save_progress(Progress(job, 75, 0))
        with pytest.raises(CatalogError):
            prod.edit(job, replace(Plan.from_job(job), location=shop.location("Other")))
        job = prod.save_progress(Progress(job, 75, 0, reason="Counted twice"))
        actual = Actuals(75, 0, (Work(recipe.steps[0].id, None, 120, uses=(Use(mid, lid, SCALE),)),),
                         note="Enough pieces made")
        with pytest.raises(CatalogError):
            prod.complete(job.id, actual)
        assert prod.jobs() == (job,) and shop.stock(pid).total == 75
        prod.post_material(MaterialMove(mid, lid, "opening", SCALE))
        closed = prod.complete(job.id, actual).job
        assert closed.summary == "Completed early · 75/100 (75%)"
        assert closed.rejected == 0 and not closed.active and prod.resources().supply(mid).total == 0
        assert shop.stock(pid).total == 75
        with pytest.raises(CatalogError):
            prod.transition(closed, "delete")
        prod.reverse(job.id, "Duplicate")
        assert [x.movement.delta for x in shop.stock(pid).entries] == [80, -5, -75]
        assert prod.resources().supply(mid).total == SCALE
        with pytest.raises(CatalogError):
            prod.reverse(job.id, "Twice")
        with pytest.raises(CatalogError):
            shop.stock(pid).entries[-1].correction()
        inspect_database(session.library.location.root / DATABASE, session.library.location.library_id, Meter())
    finally:
        session.close()


def test_edit_duplicate_delete_and_target(catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Button")).id
    prod = catalog.production
    lid = catalog.workshop.stock(pid).default
    first, second = (prod.save_recipe(pid, "Make", (Step(name),)) for name in ("Cut", "Laser"))
    job = prod.schedule(first.id, 3, lid, date(2000, 1, 1))
    other = prod.edit(job, replace(Plan.from_job(job), recipe=second.id, notes="Blue"))
    with pytest.raises(CatalogError):
        prod.transition(job, "delete")
    other = prod.save_progress(Progress(other, 5, 2))
    assert other.percent == 100 and other.remaining == 0 and other.active
    different = catalog.create(Metadata("Buckle")).id
    with pytest.raises(CatalogError, match="started"):
        prod.edit(other, replace(Plan.from_job(other), product=different, recipe=None))
    with pytest.raises(CatalogError):
        prod.edit(other, replace(Plan.from_job(other), planned=2))
    other = prod.edit(other, replace(Plan.from_job(other), planned=2), confirmed=True)
    for action in ("planned", "started", "cancelled"):
        copy = prod.duplicate(other)
        assert copy.day == date.today() and copy.accepted == 0 and not copy.started and copy.recipe == second.id
        assert copy.notes == "Blue"
        if action != "planned":
            copy = prod.transition(copy, "start")
        copy = prod.save_progress(Progress(copy, 0, 3))
        if action == "cancelled":
            copy = prod.transition(copy, "cancel")
        prod.transition(copy, "delete")
    assert prod.jobs() == (other,) and catalog.workshop.stock(pid).total == 5
    assert prod.recipes(pid) == (second, first)


def test_finish_below_saved_output_and_reverse_at_original_location(catalog: Catalog) -> None:
    prod, shop = catalog.production, catalog.workshop
    pid = catalog.create(Metadata("Pendant")).id
    original = shop.stock(pid).default
    job = prod.plan(Plan(pid, 3, original))
    job = prod.save_progress(Progress(job, 5, 0, date(2026, 8, 1)))
    shop.configure(pid, shop.location("Other"), None)
    with pytest.raises(CatalogError, match="reduction"):
        prod.preview(job.id, Actuals(3, 0))
    actual = Actuals(3, 0, note="Miscount", method="manual", manual_total=300)
    quote = prod.preview(job.id, actual, day=date(2026, 8, 2))
    assert quote.balances[-1].before == 5 and quote.balances[-1].after == 3
    saved = prod.complete(job.id, actual, expected=quote)
    prod.adjust_cost(prod.preview_cost(job.id, 450, "Revised"))
    assert saved.job.accepted == 3 and shop.stock(pid).total == 3
    prod.reverse(job.id, "Duplicate entry", day=date(2026, 8, 3))
    entries = shop.stock(pid).entries
    assert [(e.movement.location, e.movement.delta) for e in entries] == [
        (original, 5), (original, -2), (original, -3)]
    report = catalog.reports.run(Request(Kind.PRODUCTION))
    assert dict(report.metrics) == {"Net jobs": "0", "Good": "0", "Rejected": "0", "Batch cost": "0.00 CZK"}
    for day, pieces, cost in ((1, "5", "Unknown"), (2, "-2", "4.50 CZK"), (3, "-3", "-4.50 CZK")):
        when = date(2026, 8, day)
        daily = dict(catalog.reports.run(Request(Kind.PRODUCTION, when, when, daily=True)).metrics)
        assert daily["Good"] == pieces and daily["Batch cost"] == cost
