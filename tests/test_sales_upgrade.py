"""Check both migration routes using an old library containing jobs and corrections."""

import shutil
from uuid import uuid4
from pathlib import Path

import pytest

from makerhub.domain.assets import Meter
from makerhub.domain.backup import HEAD, PRODUCTION, SALES
from makerhub.domain.catalog import Metadata
from makerhub.domain.costing import SCALE, Batch, Currency, Material, estimate
from makerhub.domain.inventory import Movement
from makerhub.domain.models import Theme, UpgradeRequired
from makerhub.domain.production import Actuals, MaterialMove, MaterialProfile, Use, Work
from makerhub.domain.sales import Sale, SaleLine
from makerhub.storage import archive
from makerhub.storage.backups import Backups
from makerhub.storage.costing import insert_batch
from makerhub.storage.database import DATABASE, MIGRATIONS, Schema, transaction
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


@pytest.mark.parametrize("revision", [PRODUCTION, SALES])
def test_production_upgrade(tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch,
                            revision: str) -> None:
    scripts = tmp_path / "old-scripts"
    newer = ("0006*", "0007*") if revision == PRODUCTION else ("0007*",)
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__", *newer))
    session = LibraryStore(store.folders, Schema(scripts)).acquire(tmp_path, name="Phase6")
    try:
        old = session.library
        assert old.revision == revision
        root, uid = old.location.root, old.location.library_id
        prod = session.catalog.production
        pid = session.catalog.create(Metadata("Figure")).id
        lid = session.catalog.workshop.stock(pid).default
        mid = prod.save_material(MaterialProfile("Resin", "UV", "L", lid, 500*SCALE))
        prod.post_material(MaterialMove(mid, lid, "opening", 250*SCALE))
        # Populate the original fixed schema directly. The old rule accepted 4+1
        # without an explanation, so this is deliberately different from a new job.
        rid, step, first, last, planned = (uuid4().hex for _ in range(5))
        actual = Actuals(4, 1, (Work(step, None, 10, uses=(Use(mid, lid, 150*SCALE),)),))
        batch = Batch(4, (Material("Resin", 150*SCALE, "L", 500*SCALE),), (), 0, 0, 0)
        with transaction(root / DATABASE, write=True) as db:
            run = db.exec_driver_sql
            now = run("SELECT max(posted_at) FROM posting").scalar_one()
            run("INSERT INTO recipe VALUES (?,?,'Print',1,?)", (rid, pid, now))
            run("INSERT INTO recipe_step VALUES (?,?,1,'Cast',NULL,0,NULL)", (step, rid))
            run("INSERT INTO recipe_material VALUES (?,?,?)", (step, mid, 25*SCALE))
            for job in (first, last, planned):
                run("INSERT INTO production_job VALUES (?,?,?,'2026-02-01',5,NULL,NULL,?,NULL,NULL)",
                    (job, pid, rid, lid))
                if job == planned:
                    continue
                now += 1
                sid = insert_batch(db, pid, now, "CZK", batch, estimate(batch, Currency()))
                run("INSERT INTO posting VALUES (?,'job','2026-02-01',?,NULL,NULL,NULL)", (job, now))
                wid, material, stock = (uuid4().hex for _ in range(3))
                run("INSERT INTO job_step VALUES (?,?,?,NULL,10,NULL,NULL)", (wid, job, step))
                run("INSERT INTO material_movement VALUES (?,?,1,?,?,?,'job',NULL)",
                    (material, job, mid, lid, -150*SCALE))
                run("INSERT INTO job_consumption VALUES (?,1,?,?,?,1,?)", (wid, mid, lid, 150*SCALE, material))
                run("INSERT INTO stock_movement VALUES (?,?,1,?,?,4,'production',NULL)", (stock, job, pid, lid))
                run("UPDATE production_job SET good=4,rejected=1,sheet_id=?,posting_id=id WHERE id=?", (sid, job))
                if job == first:
                    now += 1
                    undo = uuid4().hex
                    run("INSERT INTO posting VALUES (?,'correction','2026-02-02',?,NULL,'Replace',?)",
                        (undo, now, job))
                    run("INSERT INTO material_movement VALUES (?,?,1,?,?,?,'reversal',?)",
                        (uuid4().hex, undo, mid, lid, 150*SCALE, material))
                    run("INSERT INTO stock_movement VALUES (?,?,1,?,?, -4,'reversal',?)",
                        (uuid4().hex, undo, pid, lid, stock))
                else:
                    run("INSERT INTO product_cost(product_id,mode,sheet_id,updated_at) VALUES (?,'estimate',?,?)",
                        (pid, sid, now))
        # Phase 6 stock-only sales and returns must never become revenue.
        session.catalog.workshop.post(Movement(pid, lid, "sale", -1))
        session.catalog.workshop.post(Movement(pid, lid, "return", 1))
        history = ()
        if revision == SALES:
            sale = session.catalog.sales.post(Sale((SaleLine(pid, lid, 1, 7500),)))
            session.catalog.sales.post(sale.reverse(note="Returned"))
            history = session.catalog.sales.history()
            assert len(history) == 1 and len(history[0].returns) == 1
    finally:
        session.close()
    backup = tmp_path / "older.mhbackup"
    before = inspect_database(root / DATABASE, uid, Meter(), revision)
    with monkeypatch.context() as patch:
        manifest = archive._manifest
        patch.setattr(archive, "_manifest", lambda *args: manifest(*args, revision=revision))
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
            corrected = catalog.production.record(first)
            completed = catalog.production.record(last)
            assert corrected.job.reversed and "Replace" in corrected.correction
            assert completed.actuals == corrected.actuals == actual and completed.batch == corrected.batch == batch
            assert completed.recipe.id == rid and completed.estimate.unit == 1875
            assert catalog.production.jobs()[0].id == planned
            assert catalog.production.resources().supply(mid).total == 100*SCALE
            assert catalog.sales.history() == history and catalog.workshop.stock(pid).total == 4
            receipt = catalog.sales.post(Sale((SaleLine(pid, lid, 2, 10000),)))
            assert receipt.items[0].source == "estimate" and receipt.items[0].unit_cost == 1875
            assert catalog.workshop.stock(pid).total == 2
            inspect_database(folder / DATABASE, uid, Meter())
        finally:
            session.close()
