"""Offline desktop walkthrough using the real controls and a private Windows Desktop substitute."""

from collections.abc import Callable
import hashlib
import os
from pathlib import Path

from PIL import Image
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata
from makerhub.domain.models import Theme
from makerhub.services.backups import Recovery
from makerhub.storage.backups import Backups
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Profile
from makerhub.integrations.shell import WindowsShell
from makerhub.services.library import LibraryManager, Request
from makerhub.ui import recovery
from makerhub.ui.copy_dialogs import CopyReview, CopySummary
from makerhub.ui.costs import CostEditor
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import ImportReview
from makerhub.ui.gallery import ImportPreview
from makerhub.ui.product_form import FilterDialog, ProductForm
from makerhub.ui.recovery import BackupReview, RestoreFolders, RestoreReview
from makerhub.ui.stock import MovementDialog
from makerhub.ui.widgets import CreateDialog
from makerhub.ui.window import MainWindow


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


def hashes(paths: list[Path]) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_mvp_roundtrip(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                       monkeypatch: pytest.MonkeyPatch, theme: Theme) -> None:
    desktop, backups = tmp_path / "Desktop fixture", tmp_path / "Private backups"
    desktop.mkdir()
    backups.mkdir()
    photo, nc, model = tmp_path / "cover.png", tmp_path / "part.nc", tmp_path / "part.stl"
    Image.new("RGB", (78, 60), "navy").save(photo)
    nc.write_bytes(b"synthetic machine test")
    model.write_bytes(b"solid fixture\nendsolid fixture")
    originals = hashes([photo, nc, model])
    paths = iter(([str(photo)], [str(nc), str(model)]))
    monkeypatch.setattr(WindowsShell, "desktop", lambda _: desktop)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (next(paths), ""))
    monkeypatch.setattr(recovery, "choose_folder", lambda *args: str(backups))
    ui = launch()

    def ready() -> None:
        qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading or ui.jobs._callbacks), timeout=12_000)
        assert not ui.browser.error.text()

    def create(dialog: CreateDialog) -> int:
        show(dialog)
        dialog.name.setText("Dílna")
        dialog.folder.setText(str(tmp_path))
        dialog.submit.click()
        return dialog.result()

    def product(dialog: ProductForm) -> int:
        show(dialog)
        dialog.name.setText("Angle jig")
        dialog.names["tags"].field.setText("Production")
        dialog.category.setEditText("Workshop")
        dialog.submit.click()
        return dialog.result()

    def select(dialog: FilterDialog) -> int:
        show(dialog)
        dialog.lists["category"].item(0).setCheckState(Qt.CheckState.Checked)
        dialog.accept()
        return dialog.result()

    def review(dialog: ImportReview | ImportPreview | CopyReview | BackupReview) -> int:
        show(dialog)
        if isinstance(dialog, ImportReview):
            dialog.role.setCurrentIndex(dialog.role.findData("production_ready"))
        if isinstance(dialog, CopyReview):
            assert len(dialog.plan.items) == 2 and dialog.plan.destination.folder == desktop
        dialog.submit.click()
        return dialog.result()

    def copied(dialog: CopySummary) -> int:
        show(dialog)
        dialog.accept()
        return dialog.result()

    movements = iter((("opening", "5"), ("use", "2")))

    def stock(dialog: MovementDialog) -> int:
        show(dialog)
        action, quantity = next(movements)
        dialog.reason.setCurrentIndex(dialog.reason.findData(action))
        dialog.amount.setText(quantity)
        dialog.submit.click()
        return dialog.result()

    def prices(dialog: CostEditor) -> int:
        show(dialog)
        dialog.sale.setText("299")
        dialog.manual.setText("26")
        dialog.mode.setCurrentIndex(1)
        dialog.good.setText("4")
        dialog.labor.setText("114.50")
        dialog.consumables.setText("0")
        dialog.other.setText("0")
        assert "28.63" in dialog.feedback.text()
        dialog.submit.click()
        return dialog.result()

    def detail(dialog: Detail) -> int:
        show(dialog)
        if not dialog.product.cover:
            dialog.tabs.setCurrentWidget(dialog.gallery)
            dialog.gallery.add.click()
            assert dialog.product.cover
            dialog.gallery.change("cover")
            dialog.tabs.setCurrentWidget(dialog.files)
            dialog.files.add.click()
            assert len(dialog.files.rows) == 2
        else:
            dialog.tabs.setCurrentWidget(dialog.files)
            dialog.files.production.click()
            dialog.tabs.setCurrentWidget(dialog.stock)
            dialog.stock.record.click()
            dialog.stock.record.click()
            assert dialog.stock.stock.total == 3
            dialog.tabs.setCurrentWidget(dialog.costs)
            dialog.costs.edit.click()
            assert "28.63" in dialog.costs.selected.text()
        dialog.accept()
        return dialog.result()

    def destination(dialog: RestoreFolders) -> int:
        show(dialog)
        dialog.name.setText("Restored")
        dialog.parent_path.setText(str(tmp_path))
        if dialog.safety:
            dialog.safety.setText(str(backups))
        dialog.submit.click()
        return dialog.result()

    def approve(dialog: RestoreReview) -> int:
        show(dialog)
        assert dialog.plan.package.theme == theme
        assert dialog.plan.target == tmp_path / "Restored"
        dialog.theme.setChecked(True)
        dialog.submit.click()
        return dialog.result()

    for widget, action in ((CreateDialog, create), (ProductForm, product), (Detail, detail),
                           (FilterDialog, select), (MovementDialog, stock), (CostEditor, prices),
                           (ImportPreview, review), (ImportReview, review), (CopyReview, review),
                           (CopySummary, copied), (BackupReview, review), (RestoreFolders, destination),
                           (RestoreReview, approve)):
        monkeypatch.setattr(widget, "exec", action)
    ui._select_theme(theme)
    ui.chooser.create.click()
    ready()
    original = ui.current
    ui.browser.new.click()
    ready()
    ui.browser.table_mode.click()
    ui.close()
    ui = launch()
    ready()
    assert ui.current == original and ui.browser.table.isVisible()
    ui.browser.search.setText("production")
    ui.browser._search()
    ready()
    ui.browser.filters.click()
    ready()
    assert ui.browser.model.rowCount() == 1
    ui.browser.table.setCurrentIndex(ui.browser.model.index(0, 0))
    ui.browser.open.click()
    ready()
    item, = ui.browser.model.rows
    assert item.cover.cover and item.cost == 2863 and item.stock == 3
    folder = desktop / f"Angle jig {item.display_id}"
    assert hashes([folder / nc.name, folder / model.name]) == hashes([nc, model])
    assert originals == hashes([photo, nc, model])
    ui.settings_nav.click()
    ui.recovery.backup.click()
    assert "verified" in ui.recovery.status.text(), ui.recovery.status.text()
    assert "Last verified" in ui.recovery.latest.text()
    saved, = backups.glob("*.mhbackup")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(saved), ""))
    before = ui.manager.catalog
    view = before.preferences()
    stock_before, costs_before = before.workshop.stock(item.id), before.workshop.costs(item.id)
    assets = before.files.list(item.id)
    assert costs_before.manual == 2600 and costs_before.sale == 29900
    ui._select_theme(Theme.SYSTEM)
    ui.recovery.restore.click()
    ready()
    assert ui.current.location.root == tmp_path / "Restored", ui.recovery.status.text()
    assert ui.current.location.library_id == original.location.library_id
    assert ui.prefs.theme == theme and len(list(backups.glob("*-safety-*.mhbackup"))) == 1
    ui.close()
    ui = launch()
    ready()
    assert ui.current.location.root == tmp_path / "Restored" and ui.prefs.theme == theme
    after = ui.manager.catalog
    assert after.preferences() == view and after.get(item.id) == item
    assert after.workshop.stock(item.id) == stock_before and after.workshop.costs(item.id) == costs_before
    assert after.files.list(item.id) == assets
    assert all(state == "Ready" for state in after.files.states(item.id).values())
    assert (ui.current.location.root / item.cover.relative_path).read_bytes() == photo.read_bytes()
    restored = ui.current
    for target in (original, restored):
        ui.activate(Request(target.location.root))
        ready()
        assert ui.current == target and ui.manager.catalog.get(item.id) == item
    assert originals == hashes([photo, nc, model])
    ui.close()


def test_restore_without_active_library_and_no_link_probe(
    manager: LibraryManager, store: LibraryStore, launch: Callable[[], MainWindow], tmp_path: Path,
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager.activate(Request(tmp_path, "Elsewhere"))
    part = manager.catalog.create(Metadata("Clamp"))
    external = tmp_path / "external.nc"
    external.write_bytes(b"untouched")
    files = manager.catalog.files
    link, = files.import_files(part.id, files.review([external]).accepted, mode="link")
    profile = Profile(tmp_path / "profile")
    service = Recovery(manager, Backups(store.folders, profile.path.parent), profile)
    saved = service.backup(service.review(), tmp_path, Theme.DARK)
    manager.close()
    original = Path.lstat
    probes: list[Path] = []

    def observe(path: Path) -> os.stat_result:
        if path == external:
            probes.append(path)
        return original(path)

    monkeypatch.setattr(Path, "lstat", observe)
    ui = launch()
    ui.settings_nav.click()
    assert not ui.current and not ui.recovery.backup.isVisible()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(saved.path), ""))

    def folder(dialog: RestoreFolders) -> int:
        show(dialog)
        assert not dialog.safety
        dialog.parent_path.setText(str(tmp_path))
        dialog.name.setText("Recovered")
        dialog.submit.click()
        return dialog.result()

    attempts = iter((False, True))

    def review(dialog: RestoreReview) -> int:
        show(dialog)
        assert dialog.plan.current is None and dialog.submit.text() == "Open restored library"
        assert dialog.plan.package.contents.links == ((link.id, external.name),)
        if next(attempts):
            dialog.submit.click()
        else:
            dialog.reject()
        return dialog.result()

    monkeypatch.setattr(RestoreFolders, "exec", folder)
    monkeypatch.setattr(RestoreReview, "exec", review)
    ui.recovery.restore.click()
    assert not (tmp_path / "Recovered").exists() and not ui.current
    ui.recovery.restore.click()
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    assert ui.current.location.root == tmp_path / "Recovered"
    assert ui.prefs.theme == Theme.SYSTEM and not list(tmp_path.glob("*-safety-*.mhbackup"))
    assert ui.manager.catalog.files.list(part.id) == (link,)
    assert probes == []
    ui.close()
