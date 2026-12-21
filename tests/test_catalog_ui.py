"""Drive the Windows catalog against disposable libraries and synthetic photos."""

from collections.abc import Callable
import os
from pathlib import Path
from threading import Event

import pytest
from PIL import Image
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMenu, QMessageBox
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import FACETS, CatalogError, Metadata, Query
from makerhub.services.gallery import Progress
from makerhub.services.library import Request
from makerhub.ui.detail import Detail
from makerhub.ui.gallery import ImportPreview
from makerhub.ui.jobs import _BatchDialog
from makerhub.ui.product_form import FilterDialog, ProductForm
from makerhub.ui.window import MainWindow

Launch = Callable[[], MainWindow]
LEFT = Qt.MouseButton.LeftButton
YES = QMessageBox.StandardButton.Yes


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


def ready(qtbot: QtBot, ui: MainWindow) -> None:
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading or ui.jobs._callbacks), timeout=8000)
    assert not ui.browser.error.text()


def test_product_editor_selection_archive_and_restore(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Catalog"))
    ready(qtbot, ui)
    b = ui.browser
    assert b.empty_action.text() == "New product"
    monkeypatch.setattr(QMessageBox, "question", lambda *args: YES)

    def form(dialog: ProductForm) -> int:
        show(dialog)
        if dialog.product is None:
            qtbot.mouseClick(dialog.submit, LEFT)
            assert dialog.message.isVisible()
            dialog.name.setText("Angle")
            dialog.category.setEditText("Workshop")
            dialog.names["tags"].field.setText('"Small, blue", 100%')
            dialog.status.setCurrentText("Active")
        else:
            assert dialog.name.text() == "Angle"
            dialog.name.setText("Angle bracket")
        qtbot.mouseClick(dialog.submit, LEFT)
        assert dialog.saved
        return dialog.result()

    visits = []

    def details(dialog: Detail) -> int:
        show(dialog)
        visits.append(dialog.product.number)
        if len(visits) == 1:
            qtbot.mouseClick(dialog.edit, LEFT)
            qtbot.mouseClick(dialog.favorite, LEFT)
            dialog.accept()
        elif len(visits) == 2:
            qtbot.mouseClick(dialog.duplicate, LEFT)
            assert dialog.product.number == 2
            assert not dialog.product.metadata.favorite
            qtbot.mouseClick(dialog.archive, LEFT)
        else:
            assert dialog.archive.text() == "Restore"
            assert not dialog.edit.isEnabled() and not dialog.gallery.add.isEnabled()
            qtbot.mouseClick(dialog.archive, LEFT)
        return dialog.result()

    monkeypatch.setattr(ProductForm, "exec", form)
    monkeypatch.setattr(Detail, "exec", details)
    qtbot.mouseClick(b.empty_action, LEFT)
    ready(qtbot, ui)
    item, = b.model.rows
    assert item.display_id == "MH-000001"
    assert item.metadata.name == "Angle bracket" and item.metadata.favorite
    assert set(item.metadata.tags) == {"Small, blue", "100%"}
    assert b.grid.currentIndex().row() == 0
    qtbot.mouseClick(b.table_mode, LEFT)
    assert b.table.currentIndex().row() == 0
    qtbot.keyClick(b.table, Qt.Key.Key_Return)
    ready(qtbot, ui)
    assert visits == [1, 1]
    assert b.model.rows == (item,)

    def archived(dialog: FilterDialog) -> int:
        dialog.archive.setCurrentIndex(1)
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(FilterDialog, "exec", archived)
    qtbot.mouseClick(b.filters, LEFT)
    ready(qtbot, ui)
    assert b.model.rows[0].number == 2
    qtbot.mouseClick(b.table.viewport(), LEFT, pos=b.table.visualRect(b.model.index(0, 1)).center())
    qtbot.mouseClick(b.grid_mode, LEFT)
    assert b.grid.currentIndex().row() == 0
    qtbot.keyClick(b.grid, Qt.Key.Key_Return)
    ready(qtbot, ui)
    assert visits == [1, 1, 2]
    assert b.empty_title.text() == "No matching products"
    qtbot.mouseClick(b.empty_action, LEFT)
    ready(qtbot, ui)
    assert len(b.model.rows) == 2


def test_filters_search_table_preferences_and_restart(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    ui = launch()
    ui.resize(720, 480)
    ui.activate(Request(tmp_path, "Catalog"))
    ready(qtbot, ui)
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Tray", category="Home", materials=("Oak",),
                                     collections=("Gifts",), favorite=True, tags=("Dílna",)))
    catalog.create(Metadata("Tray", category="Home", materials=("PLA",), favorite=True))
    catalog.create(Metadata("Bowl", category="Home", materials=("Oak",), tags=("Dílna",)))
    b = ui.browser
    b.reload()
    ready(qtbot, ui)
    assert b.model.rowCount() == 3

    def apply_filters(dialog: FilterDialog) -> int:
        show(dialog)
        dialog.favorite.click()
        for group in ("category", "material"):
            dialog.groups.setCurrentRow(FACETS.index(group))
            box = dialog.lists[group]
            box.setCurrentRow(0)
            if group == "category":
                qtbot.mouseClick(box.viewport(), LEFT, pos=box.visualItemRect(box.item(0)).center())
            else:
                qtbot.keyClick(box, Qt.Key.Key_Space)
            assert box.item(0).checkState() == Qt.CheckState.Checked
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(FilterDialog, "exec", apply_filters)
    qtbot.mouseClick(b.filters, LEFT)
    ready(qtbot, ui)
    assert b.model.rows == (product,)
    b.search.setText("pla")
    qtbot.keyClick(b.search, Qt.Key.Key_Return)
    ready(qtbot, ui)
    assert b.model.rowCount() == 0
    assert b.reset.isVisible()

    class SelectFirst(QMenu):
        def exec(self, point: QPoint) -> QAction:
            return self.actions()[0]

    monkeypatch.setattr("makerhub.ui.browser.QMenu", SelectFirst)
    qtbot.mouseClick(ui.collections_nav, LEFT)
    ready(qtbot, ui)
    assert b.query == Query(filters=(("collection", ("Gifts",)),))
    b.search.setText("dÍLnA")
    qtbot.waitUntil(lambda: b.query.search == "dÍLnA")
    ready(qtbot, ui)
    assert b.model.rows == (product,)
    qtbot.mouseClick(b.table_mode, LEFT)
    header = b.table.horizontalHeader()
    qtbot.mouseClick(header.viewport(), LEFT, pos=QPoint(header.sectionViewportPosition(1) + 10, 8))
    ready(qtbot, ui)
    assert b.view.sort == "number"
    b.table.setColumnWidth(0, 307)
    assert ui.close()
    ui = launch()
    ready(qtbot, ui)
    b = ui.browser
    assert b.query == Query()
    assert b.table.isVisible() and b.table.columnWidth(0) == 307
    assert b.view.sort == "number"
    assert [row.number for row in b.model.rows] == [1, 2, 3]


def test_review_picker_drop_cover_and_reopen(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Catalog"))
    ready(qtbot, ui)
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Tray"))
    detail = Detail(ui, catalog, ui.jobs, product)
    detail.tabs.setCurrentWidget(detail.gallery)
    show(detail)
    panel = detail.gallery
    red, blue, bad = (tmp_path / name for name in ("red.jpg", "blue.png", "broken.png"))
    Image.new("RGB", (30, 20), "red").save(red)
    Image.new("RGB", (20, 30), "blue").save(blue)
    bad.write_bytes(b"bad")
    original = blue.read_bytes()
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: ([str(red), str(bad)], ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: YES)
    attempts = []

    def review(dialog: ImportPreview) -> int:
        show(dialog)
        attempts.append(len(dialog.preview.rejected))
        assert dialog.selection()[0].source == (red if len(attempts) < 3 else blue)
        box = dialog.files
        qtbot.mouseClick(box.viewport(), LEFT, pos=box.visualItemRect(box.item(0)).center())
        assert not dialog.submit.isEnabled()
        qtbot.keyClick(box, Qt.Key.Key_Space)
        assert dialog.submit.isEnabled()
        if len(attempts) == 1:
            dialog.reject()
        else:
            qtbot.mouseClick(dialog.submit, LEFT)
        return dialog.result()

    monkeypatch.setattr(ImportPreview, "exec", review)
    qtbot.mouseClick(panel.add, LEFT)
    assert not panel.photos
    qtbot.mouseClick(panel.add, LEFT)
    assert len(panel.photos) == 1
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(blue))])
    move = QDragEnterEvent(QPointF(10, 10), Qt.DropAction.MoveAction, mime, LEFT,
                           Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(panel, move)
    assert not move.isAccepted()
    args = (Qt.DropAction.CopyAction, mime, LEFT, Qt.KeyboardModifier.NoModifier)
    enter = QDragEnterEvent(QPointF(10, 10), *args)
    QApplication.sendEvent(panel, enter)
    assert enter.isAccepted()
    drop = QDropEvent(QPointF(10, 10), *args)
    QApplication.sendEvent(panel, drop)
    assert drop.isAccepted() and attempts == [1, 1, 0]
    assert len(panel.photos) == 2 and detail.product.cover.id == panel.photos[0].id
    assert "Auto cover" in panel.list.item(0).text()
    qtbot.mouseClick(panel.actions["cover"], LEFT)
    qtbot.mouseClick(panel.actions["earlier"], LEFT)
    assert detail.product.cover.name == blue.name == panel.photos[0].name
    panel.list.setCurrentRow(1)
    qtbot.mouseClick(panel.actions["remove"], LEFT)
    assert len(panel.photos) == 1
    ready(qtbot, ui)
    assert not panel.picture.pixmap().isNull()
    detail.accept()
    assert ui.close()
    ui = launch()
    ready(qtbot, ui)
    row, = ui.browser.model.rows
    assert row.cover.name == blue.name and row.id in ui.browser.model.photos
    assert blue.read_bytes() == original


def test_cancel_waits_for_worker_and_keeps_window_usable(launch: Launch, qtbot: QtBot) -> None:
    ui = launch()
    clicked = Event()

    def cancel() -> None:
        dialog = ui.findChild(_BatchDialog)
        assert dialog and dialog.isVisible() and dialog.isModal()
        qtbot.mouseClick(dialog.cancel, LEFT)
        assert dialog.isVisible() and not dialog.cancel.isEnabled()
        clicked.set()

    def work(update: Progress) -> None:
        update(0, 3)
        assert clicked.wait(3)
        if not update(1, 3):
            raise CatalogError("Cancelled")

    QTimer.singleShot(20, cancel)
    with pytest.raises(CatalogError, match="Cancelled"):
        ui.jobs.batch(ui, "Checking photos…", work)
    assert clicked.is_set() and not ui.jobs._callbacks
    assert ui.chooser.create.isEnabled()
