"""Check both migration routes using an old library containing jobs and corrections."""

import shutil
from pathlib import Path

import pytest

from makerhub.domain.assets import Meter
from makerhub.domain.backup import HEAD, PRODUCTION
from makerhub.domain.catalog import Metadata
from makerhub.domain.costing import SCALE
from makerhub.domain.inventory import Movement
from makerhub.domain.models import Theme, UpgradeRequired
from makerhub.domain.production import Actuals, Ingredient, MaterialMove, MaterialProfile, Step, Use, Work
from makerhub.domain.sales import Sale, SaleLine
from makerhub.storage import archive
from makerhub.storage.backups import Backups
from makerhub.storage.database import DATABASE, MIGRATIONS, Schema
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


def test_production_upgrade(tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    scripts = tmp_path / "old-scripts"
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__", "0006*"))
    session = LibraryStore(store.folders, Schema(scripts)).acquire(tmp_path, name="Phase6")
    try:
        old = session.library
        assert old.revision == PRODUCTION
        root, uid = old.location.root, old.location.library_id
        prod = session.catalog.production
        pid = session.catalog.create(Metadata("Figure")).id
        lid = session.catalog.workshop.stock(pid).default
        mid = prod.save_material(MaterialProfile("Resin", "UV", "L", lid, 500*SCALE))
        prod.post_material(MaterialMove(mid, lid, "opening", 250*SCALE))
        recipe = prod.save_recipe(pid, "Print", (Step("Cast", materials=(Ingredient(mid, 25*SCALE),)),))
        actual = Actuals(4, 1, (Work(recipe.steps[0].id, None, 10, uses=(Use(mid, lid, 150*SCALE),)),))
        first = prod.schedule(recipe.id, 5, lid)
        prod.complete(first.id, actual)
        corrected = prod.reverse(first.id, "Replace")
        last = prod.complete(prod.schedule(recipe.id, 5, lid).id, actual)
        prod.use_estimate(last.job.id)
        # Phase 6 stock-only sales and returns must never become revenue.
        session.catalog.workshop.post(Movement(pid, lid, "sale", -1))
        session.catalog.workshop.post(Movement(pid, lid, "return", 1))
    finally:
        session.close()
    backup = tmp_path / "older.mhbackup"
    before = inspect_database(root / DATABASE, uid, Meter(), PRODUCTION)
    with monkeypatch.context() as patch:
        manifest = archive._manifest
        patch.setattr(archive, "_manifest", lambda *args: manifest(*args, revision=PRODUCTION))
        patch.setattr(archive, "VERSION", "0.6.0")
        with backup.open("x+b") as output:
            archive.write(output, root, root / DATABASE, uid, before, Theme.LIGHT, "manual", Meter())
    package_bytes = backup.read_bytes()
    backups = Backups(store.folders, tmp_path / "profile")
    plan = backups.plan(backup, backups.preview(backup, Meter()), None, tmp_path, "Copy", None)
    backups.publish(plan, Meter())
    assert backup.read_bytes() == package_bytes
    with pytest.raises(UpgradeRequired):
        store.acquire(root)
    for folder in (plan.target, root):
        session = store.acquire(folder, approved=old if folder == root else None)
        try:
            assert session.library.revision == HEAD
            catalog = session.catalog
            assert catalog.production.record(first.id) == corrected
            assert catalog.production.record(last.job.id) == last
            assert catalog.production.resources().supply(mid).total == 100*SCALE
            assert not catalog.sales.history() and catalog.workshop.stock(pid).total == 4
            receipt = catalog.sales.post(Sale((SaleLine(pid, lid, 2, 10000),)))
            assert receipt.items[0].source == "estimate" and receipt.items[0].unit_cost == 1875
            assert catalog.workshop.stock(pid).total == 2
            inspect_database(folder / DATABASE, uid, Meter())
        finally:
            session.close()
