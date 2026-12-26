"""Exercise the previous shipping database, including self-referencing corrections."""

from pathlib import Path
import shutil

import pytest
from PySide6.QtWidgets import QLabel, QWidget
from pytestqt.qtbot import QtBot

from makerhub.domain.backup import HEAD, PREVIOUS
from makerhub.domain.catalog import Metadata
from makerhub.domain.costing import Batch, Costs, Currency, Material, SCALE
from makerhub.domain.inventory import Movement
from makerhub.domain.models import UpgradeRequired
from makerhub.storage.database import DATABASE, MIGRATIONS, Schema, transaction
from makerhub.storage.libraries import LibraryStore


def previous(tmp_path: Path, store: LibraryStore):
    scripts = tmp_path / "old-scripts"
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__", "0005*"))
    session = LibraryStore(store.folders, Schema(scripts)).acquire(tmp_path, name="Earlier")
    assert session.library.revision == PREVIOUS
    catalog = session.catalog
    product = catalog.create(Metadata("Part", materials=("PLA",)))
    source = tmp_path / "drawing.svg"
    source.write_bytes(b"<svg/>")
    catalog.files.import_files(product.id, catalog.files.review([source]).accepted)
    shop = catalog.workshop
    stock = shop.stock(product.id)
    shop.post(Movement(product.id, stock.default, "opening", 10))
    shop.post(Movement(product.id, stock.default, "use", -2))
    shop.post(shop.stock(product.id).entries[-1].correction())
    material = Material.from_units("PLA", SCALE, "g", "kg", 500*SCALE)
    costs = Costs(Currency(), "estimate", batch=Batch(1, (material,), (), 0, 0, 0))
    shop.save_costs(product.id, costs)
    return session, product.id


def test_upgrade_from_phase_55(tmp_path: Path, store: LibraryStore) -> None:
    session, pid = previous(tmp_path, store)
    try:
        old = session.library
        root = old.location.root
        stock = session.catalog.workshop.stock(pid)
        costs = session.catalog.workshop.costs(pid)
    finally:
        session.close()
    original = (root / DATABASE).read_bytes()
    with pytest.raises(UpgradeRequired):
        store.acquire(root)
    assert (root / DATABASE).read_bytes() == original
    session = store.acquire(root, approved=old)
    try:
        assert session.library.revision == HEAD
        assert session.catalog.workshop.stock(pid) == stock
        assert session.catalog.workshop.costs(pid) == costs
        assert session.catalog.get(pid).metadata.materials == ("PLA",)
        with transaction(root / DATABASE) as db:
            assert not db.exec_driver_sql("PRAGMA foreign_key_check").all()
            assert db.exec_driver_sql("SELECT base_factor FROM unit WHERE code='L'").scalar() == 1000
        assert store.schema.inspect(next(root.glob("recovery/*/before.sqlite3")), old.location) == old
    finally:
        session.close()


def test_previous_backup(tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch, qtbot: QtBot) -> None:
    from makerhub.domain.assets import Meter
    from makerhub.domain.models import Theme
    from makerhub.storage import archive
    from makerhub.storage.backups import Backups
    from makerhub.storage.inspection import inspect_database
    from makerhub.ui.recovery import RestoreReview

    session, pid = previous(tmp_path, store)
    old = session.library
    session.close()
    root, uid = old.location.root, old.location.library_id
    backup = tmp_path / "earlier.mhbackup"
    before = inspect_database(root / DATABASE, uid, Meter(), PREVIOUS)
    with monkeypatch.context() as patch:
        manifest = archive._manifest
        patch.setattr(archive, "_manifest", lambda *args: manifest(*args, revision=PREVIOUS))
        patch.setattr(archive, "VERSION", "0.5.5")
        with backup.open("x+b") as output:
            archive.write(output, root, root / DATABASE, uid, before, Theme.LIGHT, "manual", Meter())
    package_bytes = backup.read_bytes()
    backups = Backups(store.folders, tmp_path / "profile")
    package = backups.preview(backup, Meter())
    assert package.revision == PREVIOUS and len(package.contents.files) == 1
    assert package.restore_space == package.required + 3 * package.database.size
    plan = backups.plan(backup, package, None, tmp_path, "Restored", None)
    parent = QWidget()
    qtbot.addWidget(parent)
    preview = RestoreReview(parent, plan)
    assert any("Only the restored copy" in item.text() for item in preview.findChildren(QLabel))
    backups.publish(plan, Meter())
    assert backup.read_bytes() == package_bytes and store.schema.inspect(root / DATABASE, old.location) == old
    restored = store.acquire(plan.target)
    try:
        assert restored.library.revision == HEAD
        assert "drawing.svg" in next(iter(restored.catalog.production.pins(pid).values()))
        assert (plan.target / package.contents.files[0].name).read_bytes() == b"<svg/>"
        assert restored.catalog.workshop.stock(pid).total == 10
        assert restored.catalog.workshop.costs(pid).effective == 50
    finally:
        restored.close()
