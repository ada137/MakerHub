from collections.abc import Callable
from pathlib import Path
import shutil

import pytest
from PIL import Image
from PySide6.QtWidgets import QMessageBox
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata, View
from makerhub.domain.models import Library, LibraryError, Problem, UpgradeRequired
from makerhub.services.library import Request
from makerhub.storage.database import DATABASE, MIGRATIONS, Schema
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.recovery import PENDING
from makerhub.ui.window import MainWindow


@pytest.fixture
def older(tmp_path: Path, store: LibraryStore) -> Library:
    scripts = tmp_path / "foundation"
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__", "0002*", "0003*", "0004*", "0005*", "0006*", "0007*"))
    session = LibraryStore(store.folders, Schema(scripts)).acquire(tmp_path, name="Old")
    library = session.library
    session.close()
    assert library.revision == "0001_library"
    return library


def test_confirm_and_reopen(store: LibraryStore, older: Library) -> None:
    root = older.location.root
    before = (root / DATABASE).read_bytes()
    with pytest.raises(UpgradeRequired) as exc:
        store.acquire(root)
    assert exc.value.library == older
    assert (root / DATABASE).read_bytes() == before
    upgraded = store.acquire(root, approved=older)
    assert upgraded.library.revision == "0007_job_progress"
    assert upgraded.library.location == older.location
    assert upgraded.library.created_at == older.created_at
    upgraded.close()
    previous = next((root / "recovery").glob("*/before.sqlite3"))
    assert store.schema.inspect(previous, older.location) == older
    assert not (root / PENDING).exists()
    reopened = store.acquire(root)
    assert reopened.library == upgraded.library
    reopened.close()


def test_upgrade_populated_catalog(tmp_path: Path, store: LibraryStore) -> None:
    scripts = tmp_path / "catalog_scripts"
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__", "0003*", "0004*", "0005*", "0006*", "0007*"))
    session = LibraryStore(store.folders, Schema(scripts)).acquire(tmp_path, name="Products")
    try:
        old = session.library
        assert old.revision == "0002_catalog"
        product = session.catalog.create(Metadata("Fixture", tags=("Sample",), favorite=True))
        photo = tmp_path / "picture.png"
        Image.new("RGB", (16, 20), "navy").save(photo)
        gallery = session.catalog.gallery
        cover, = gallery.import_photos(product.id, gallery.inspect(product.id, [photo]).accepted)
        product = session.catalog.get(product.id)
        session.catalog.remember(View("table", "number"))
    finally:
        session.close()
    root = old.location.root
    with pytest.raises(UpgradeRequired):
        store.acquire(root)
    session = store.acquire(root, approved=old)
    try:
        assert session.library.location == old.location and session.library.revision == "0007_job_progress"
        assert session.catalog.get(product.id) == product
        assert session.catalog.preferences() == View("table", "number")
        assert (root / cover.relative_path).read_bytes() == photo.read_bytes()
        assert store.schema.inspect(next((root / "recovery").glob("*/before.sqlite3")), old.location) == old
    finally:
        session.close()


def test_cancel_then_confirm_in_window(
    launch: Callable[[], MainWindow], older: Library, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = older.location.root
    before = (root / DATABASE).read_bytes()
    ui = launch()
    choices = iter((QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: next(choices))
    ui.activate(Request(root))
    qtbot.waitUntil(lambda: not ui.busy)
    assert ui.current is None and ui.chooser.isVisible()
    assert (root / DATABASE).read_bytes() == before and not (root / "recovery").exists()
    ui.activate(Request(root))
    qtbot.waitUntil(lambda: not ui.busy and not ui.browser.loading)
    assert ui.current and ui.current.location == older.location
    assert ui.current.revision == "0007_job_progress" and ui.browser.empty.isVisible()
    assert len(list((root / "recovery").glob("*/before.sqlite3"))) == 1


def test_failed_upgrade_leaves_original(
    store: LibraryStore, older: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = older.location.root
    before = (root / DATABASE).read_bytes()

    def fail(copy: Path) -> None:
        copy.write_bytes(b"partial")
        raise OSError("test failure")

    monkeypatch.setattr(store.schema, "upgrade_copy", fail)
    with pytest.raises(LibraryError):
        store.acquire(root, approved=older)
    assert (root / DATABASE).read_bytes() == before
    assert store.schema.inspect(root / DATABASE, older.location) == older


@pytest.mark.parametrize("after", [False, True])
def test_interrupted_switch(
    store: LibraryStore, older: Library, monkeypatch: pytest.MonkeyPatch, after: bool
) -> None:
    root = older.location.root
    original = Path.replace

    def suspend(candidate: Path, target: Path) -> Path:
        if after:
            original(candidate, target)
        raise OSError("simulated interruption")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", suspend)
        with pytest.raises(LibraryError):
            store.acquire(root, approved=older)
    assert (root / PENDING).exists()
    if after:
        session = store.acquire(root)
        assert session.library.revision == "0007_job_progress"
        session.close()
    else:
        with pytest.raises(UpgradeRequired):
            store.acquire(root)
        assert store.schema.inspect(root / DATABASE, older.location) == older
    assert not (root / PENDING).exists()
    assert next((root / "recovery").glob("*/resolved.json")).is_file()


def test_interrupted_switch_with_damaged_snapshot(
    store: LibraryStore, older: Library, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = older.location.root

    def suspend(candidate: Path, target: Path) -> Path:
        raise OSError("interruption")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", suspend)
        with pytest.raises(LibraryError):
            store.acquire(root, approved=older)
    next((root / "recovery").glob("*/before.sqlite3")).write_bytes(b"damaged")
    with pytest.raises(LibraryError) as error:
        store.acquire(root)
    assert error.value.problem is Problem.RECOVERY
    assert (root / PENDING).exists()
    assert store.schema.inspect(root / DATABASE, older.location) == older
