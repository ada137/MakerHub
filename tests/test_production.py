from dataclasses import replace
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import SCALE, Costs, Currency, Material
from makerhub.domain.inventory import MAX_INT, Movement
from makerhub.domain.production import (
    Actuals, Equipment, Ingredient, MaterialMove, MaterialProfile, Progress, Step, Use, Work,
    convert_price, display_amount, quantity,
)
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


def test_unit_boundaries() -> None:
    assert quantity("0,15", "kg", "g") == 150*SCALE
    assert quantity("0.001", "L", "mL") == SCALE
    assert quantity("0.000000000001", "m²", "mm²") == 1
    assert display_amount(1, "kg") == "0.000000001"
    assert convert_price(400*SCALE, "kg", "g") == 400_000
    with pytest.raises(CatalogError, match="six decimals"):
        convert_price(1, "L", "mL")
    with pytest.raises(CatalogError, match="whole pieces"):
        Material.from_units("Magnet", SCALE//2, "piece", "piece", SCALE)
    assert quantity("2", "piece", "piece") == 2*SCALE
    for value, unit, quote in (("2", "g", "L"), ("1", "m²", "g"), ("0.1", "piece", "piece"),
                               ("1", "cc", "mL"), ("0.0000000001", "L", "mL"), (str(MAX_INT), "kg", "g")):
        with pytest.raises(CatalogError):
            quantity(value, unit, quote)


def test_material_history_and_locations(catalog: Catalog) -> None:
    prod = catalog.production
    lid = catalog.workshop.location("Cabinet")
    other = catalog.workshop.location("Shelf")
    pid = catalog.create(Metadata("Ice", materials=("Resin",))).id
    assert prod.resources().labels == ("Resin",)
    material = MaterialProfile("Resin", "UV", "L", lid, 500*SCALE, "Local", 150*SCALE)
    mid = prod.save_material(material)
    assert not prod.resources().labels and catalog.get(pid).metadata.materials == ("Resin",)
    assert prod.resources().supply(mid).low and catalog.workshop.currency()[1]
    command = MaterialMove(mid, lid, "opening", 200*SCALE)
    posted = prod.post_material(command)
    assert prod.post_material(command) == posted
    for move in (replace(command, delta=1), replace(command, operation=uuid4().hex),
                 MaterialMove(mid, other, "use", -1), MaterialMove(mid, lid, "use", -201*SCALE),
                 MaterialMove(mid, lid, "adjustment", 3)):
        with pytest.raises(CatalogError):
            prod.post_material(move)
    prod.post_material(MaterialMove(mid, lid, "use", -50*SCALE))
    assert prod.resources().supply(mid).low
    original = prod.history(mid)[1]
    prod.post_material(original.correction("Entry error"))
    assert prod.resources().supply(mid).total == 200*SCALE
    with pytest.raises(CatalogError):
        prod.post_material(original.correction("Again"))
    with pytest.raises(CatalogError):
        catalog.workshop.archive_location(lid)
    with pytest.raises(CatalogError):
        prod.save_material(replace(material, id=mid, unit="kg"))
    with pytest.raises(CatalogError):
        prod.save_material(material)
    prod.save_material(replace(material, id=mid, unit="mL", rate=SCALE))
    assert prod.resources().supply(mid).total == 200*SCALE


def example(catalog: Catalog, opening: int = 200):
    prod = catalog.production
    pid = catalog.create(Metadata("Figurine")).id
    lid = catalog.workshop.stock(pid).default
    mid = prod.save_material(MaterialProfile("PLA", "Filament", "kg", lid, 400*SCALE))
    prod.post_material(MaterialMove(mid, lid, "opening", opening*SCALE))
    printer = prod.save_machine(Equipment("Printer", "3D printing", "X", 200, 12*SCALE))
    recipe = prod.save_recipe(pid, "Standard", (
        Step("Print", printer, 4800, "0.2 mm", (Ingredient(mid, 24*SCALE),)),
        Step("Finish", materials=(Ingredient(mid, 4*SCALE),)),
    ))
    job = prod.schedule(recipe.id, 5, lid, date(2026, 9, 1))
    steps = (Work(recipe.steps[0].id, printer, 5400, "0.16 mm", (Use(mid, lid, 125*SCALE),), 5*SCALE),
             Work(recipe.steps[1].id, None, 300, "Trim", (Use(mid, lid, 25*SCALE),)))
    return job, Actuals(4, 1, steps, 3000, 500, note="One rejected"), mid, printer


def test_completion_once_snapshot_and_correction(catalog: Catalog) -> None:
    job, actual, mid, printer = example(catalog)
    prod, shop = catalog.production, catalog.workshop
    pid = job.product
    shop.save_costs(pid, Costs(Currency(), manual=2600, sale=5000))
    assert prod.schedule(job.recipe, 5, job.location, job.day, operation=job.id) == job
    review = prod.preview(job.id, actual)
    assert [b.after for b in review.balances] == [50*SCALE, 4]
    assert (review.estimate.total, review.estimate.unit) == (11450, 2863)
    assert not shop.stock(pid).entries
    saved = prod.complete(job.id, actual, expected=review)
    assert saved.job.state == "Completed" and saved.actuals == actual
    assert prod.resources().supply(mid).total == 50*SCALE and shop.stock(pid).total == 4
    assert shop.costs(pid).effective == 2600
    prod.use_estimate(job.id)
    costs = shop.costs(pid)
    assert (costs.effective, costs.manual, costs.sale) == (2863, 2600, 5000)
    resources = prod.resources()
    prod.save_material(replace(resources.supply(mid).profile, rate=1000*SCALE))
    prod.save_machine(replace(resources.machine(printer), hourly=99*SCALE))
    prod.archive_machine(printer)
    assert prod.record(job.id) == saved == prod.complete(job.id, actual)
    assert shop.costs(pid).effective == 2863 and len(prod.history(mid)) == 3
    with pytest.raises(CatalogError):
        prod.complete(job.id, replace(actual, note="Changed"))
    with pytest.raises(CatalogError):
        prod.schedule(job.recipe, 1, job.location)
    with pytest.raises(CatalogError):
        shop.stock(pid).entries[0].correction()
    with pytest.raises(CatalogError):
        shop.post(Movement(pid, job.location, "reversal", -4, reversal_of=shop.stock(pid).entries[0].id))
    with pytest.raises(CatalogError):
        prod.history(mid)[1].correction("Wrong")
    shop.post(Movement(pid, job.location, "use", -1))
    with pytest.raises(CatalogError):
        prod.reverse(job.id, "Would make stock negative")
    assert prod.resources().supply(mid).total == 50*SCALE
    shop.post(shop.stock(pid).entries[-1].correction())
    catalog.archive(pid, True)
    preview = prod.reverse_preview(job.id)
    undone = prod.reverse(job.id, "Incorrect job", expected=preview)
    assert undone.job.state == "Reversed" and "Incorrect job" in undone.correction
    assert shop.stock(pid).total == 0 and prod.resources().supply(mid).total == 200*SCALE
    assert prod.record(job.id).batch == saved.batch
    with pytest.raises(CatalogError):
        prod.reverse(job.id, "Again")
    with pytest.raises(CatalogError):
        prod.use_estimate(job.id)
    prod.archive_machine(printer, False)


def test_shortage_stale_review_and_rejects(catalog: Catalog) -> None:
    job, actual, mid, printer = example(catalog, 140)
    prod = catalog.production
    with pytest.raises(CatalogError, match="requires"):
        prod.complete(job.id, actual)
    assert prod.jobs() == (job,) and len(prod.history(mid)) == 1
    prod.post_material(MaterialMove(mid, job.location, "receipt", 10*SCALE))
    old = prod.preview(job.id, actual)
    machine = prod.resources().machine(printer)
    prod.save_machine(replace(machine, inclusive=True))
    with pytest.raises(CatalogError):
        prod.complete(job.id, actual, expected=old)
    prod.save_machine(replace(machine, hourly=90*SCALE))
    with pytest.raises(CatalogError, match="changed"):
        prod.complete(job.id, actual, expected=old)
    prod.save_machine(machine)
    for invalid in (replace(actual, good=0, rejected=0), replace(actual, good=0, note=""),
                    replace(actual, steps=actual.steps[::-1])):
        with pytest.raises(CatalogError):
            prod.complete(job.id, invalid)
    rejects = replace(actual, good=0, rejected=5)
    result = prod.complete(job.id, rejects)
    assert result.estimate.total == 11450 and result.estimate.unit is None
    assert not catalog.workshop.stock(job.product).entries and prod.resources().supply(mid).total == 0
    with pytest.raises(CatalogError):
        prod.use_estimate(job.id)
    prod.reverse(job.id, "Incorrect entry")
    assert prod.resources().supply(mid).total == 150*SCALE


def test_version_and_revision_pins(tmp_path: Path, catalog: Catalog) -> None:
    prod, files = catalog.production, catalog.files
    pid = catalog.create(Metadata("Design")).id
    second = catalog.create(Metadata("Another")).id
    file = tmp_path / "drawing.svg"
    file.write_bytes(b"first")
    asset, = files.import_files(pid, files.review([file]).accepted)
    link, = files.import_files(pid, files.review([file]).accepted, mode="link")
    rid = asset.current.id
    step = Step("Cut", revisions=(rid,))
    first = prod.save_recipe(pid, "Cut", (step,))
    job = prod.schedule(first.id, 1, catalog.workshop.stock(pid).default)
    file.write_bytes(b"second")
    files.import_files(pid, files.review([file]).accepted, revision_of=asset.id)
    latest = next(k for k in prod.pins(pid) if k != rid)
    updated = prod.save_recipe(pid, first.name, (replace(step, revisions=(latest,)),))
    assert updated.version == 2 and prod.recipe(first.id) == first
    saved = prod.complete(job.id, Actuals(1, 0, (Work(first.steps[0].id, None, 12, "Hand cut", ()),)))
    assert saved.recipe == first and saved.recipe.steps[0].revisions == (rid,)
    for product, pin in ((second, rid), (pid, link.id)):
        with pytest.raises(CatalogError):
            prod.save_recipe(product, "No", (replace(step, revisions=(pin,)),))
    assert len(prod.recipes(pid)) == 2 and not prod.recipes(second)


@pytest.mark.parametrize("already_saved", [0, 2])
def test_failure_rolls_back_and_reopens(tmp_path: Path, store: LibraryStore, already_saved: int) -> None:
    session = store.acquire(tmp_path, name="Workshop")
    root = session.library.location.root
    try:
        job, data, mid, _ = example(session.catalog)
        prod = session.catalog.production
        if already_saved:
            job = prod.save_progress(Progress(job, already_saved, 0))
        before = session.catalog.workshop.stock(job.product)
        with transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("""CREATE TRIGGER simulate_error BEFORE UPDATE ON production_job
                BEGIN SELECT RAISE(ABORT,'disk error'); END""")
        with pytest.raises(IntegrityError):
            prod.save_progress(Progress(job, 3, 0))
        assert prod.jobs() == (job,) and session.catalog.workshop.stock(job.product) == before
        with pytest.raises(IntegrityError):
            prod.complete(job.id, data)
        assert session.catalog.workshop.stock(job.product) == before
        assert prod.resources().supply(mid).total == 200*SCALE and prod.jobs() == (job,)
        with transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("DROP TRIGGER simulate_error")
            for table in ("stock_movement", "job_output"):
                assert db.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one() == len(before.entries)
            for table in ("job_step", "job_consumption", "cost_sheet"):
                assert not db.exec_driver_sql(f"SELECT 1 FROM {table}").first()
        saved = prod.complete(job.id, data)
    finally:
        session.close()
    with pytest.raises(CatalogError):
        prod.jobs()
    session = store.acquire(root)
    try:
        assert session.catalog.production.complete(job.id, data) == saved
        assert session.catalog.workshop.stock(job.product).total == 4
    finally:
        session.close()


def test_history_backup_and_restore(tmp_path: Path, store: LibraryStore) -> None:
    from makerhub.domain.models import Theme
    from makerhub.storage.backups import Backups

    snapshots = tmp_path / "Packages"
    snapshots.mkdir()
    session = store.acquire(tmp_path, name="Factory")
    backups = Backups(store.folders, tmp_path / "profile")
    try:
        job, data, mid, printer = example(session.catalog)
        prod = session.catalog.production
        prod.complete(job.id, data)
        first = prod.reverse(job.id, "Rework")
        second = prod.schedule(job.recipe, 5, job.location)
        rejected = prod.complete(second.id, replace(data, good=0, rejected=5))
        third = prod.schedule(job.recipe, 1, job.location)
        prod.save_material(replace(prod.resources().supply(mid).profile, unit="g", rate=2*SCALE))
        prod.archive_machine(printer)
        summary = backups.summary(session.library, Meter())
        receipt = backups.create(summary, snapshots, Theme.LIGHT, Meter())
        package = backups.preview(receipt.path, Meter())
    finally:
        session.close()
    plan = backups.plan(receipt.path, package, None, tmp_path, "Copy", None)
    backups.publish(plan, Meter())
    restored = store.acquire(plan.target)
    try:
        prod = restored.catalog.production
        assert prod.record(job.id) == first
        assert prod.record(second.id) == rejected
        assert third in prod.jobs() and prod.resources().supply(mid).total == 50*SCALE
        assert prod.resources().machines[0].archived
        with transaction(plan.target / DATABASE, write=True) as db:
            db.exec_driver_sql("INSERT INTO posting VALUES (?, 'job','2026-01-01',42,NULL,NULL,NULL)", (uuid4().hex,))
        with pytest.raises(CatalogError, match="history"):
            inspect_database(plan.target / DATABASE, restored.library.location.library_id, Meter())
    finally:
        restored.close()


def test_split_locations_and_unknown_price(catalog: Catalog) -> None:
    job, actual, mid, printer = example(catalog)
    prod = catalog.production
    other = catalog.workshop.location("Shelf")
    resources = prod.resources()
    prod.save_material(replace(resources.supply(mid).profile, rate=None))
    prod.save_machine(replace(resources.machine(printer), inclusive=True))
    first, second = actual.steps
    data = replace(actual, good=3, note="One less than planned", steps=(
        replace(first, kwh_rate=None), replace(second, uses=(Use(mid, other, 25*SCALE),)),
    ))
    with pytest.raises(CatalogError, match="requires"):
        prod.complete(job.id, data)
    assert prod.resources().supply(mid).total == 200*SCALE
    prod.post_material(MaterialMove(mid, other, "receipt", 25*SCALE))
    review = prod.preview(job.id, data)
    assert [b.after for b in review.balances] == [75*SCALE, 0, 3]
    assert "PLA price" in review.estimate.missing and review.estimate.total is None
    saved = prod.complete(job.id, data, expected=review)
    assert saved.estimate.unit is None and saved.batch.machines[0].includes_energy
    with pytest.raises(CatalogError):
        prod.use_estimate(job.id)
    prod.save_material(resources.supply(mid).profile)
    assert prod.record(job.id) == saved
    changes = prod.reverse_preview(job.id)
    prod.post_material(MaterialMove(mid, other, "receipt", SCALE))
    with pytest.raises(CatalogError, match="changed"):
        prod.reverse(job.id, "Old balances", expected=changes)
    prod.reverse(job.id, "Incorrect material")
    assert prod.resources().supply(mid).total == 226*SCALE
    assert catalog.workshop.stock(job.product).total == 0
