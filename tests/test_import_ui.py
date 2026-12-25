"""Exercise the real dialog and library queue, with isolated offline profiles."""

from collections.abc import Callable
import os
from pathlib import Path
from time import monotonic

import pytest
from PySide6.QtCore import QMimeData, QPointF, Qt, QTimer, QUrl
from PySide6.QtGui import QDropEvent
from PIL import Image
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata
from makerhub.domain.models import Theme
from makerhub.services.library import Request
from makerhub.ui.detail import Detail
from makerhub.ui.import_setup import local_paths
from makerhub.ui.import_wizard import BulkImport
from makerhub.ui.window import MainWindow

Launch = Callable[[], MainWindow]


def idle(ui: MainWindow, qtbot: QtBot) -> None:
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading or ui.jobs._callbacks), timeout=15000)


def start(launch: Launch, tmp_path: Path, qtbot: QtBot, theme: Theme = Theme.LIGHT) -> MainWindow:
    ui = launch()
    ui._select_theme(theme)
    ui.activate(Request(tmp_path, "Catalog"))
    idle(ui, qtbot)
    return ui


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_review_back_and_keyboard(launch: Launch, tmp_path: Path, qtbot: QtBot, theme: Theme,
                                  monkeypatch: pytest.MonkeyPatch) -> None:
    ui = start(launch, tmp_path, qtbot, theme)
    paths = tuple(tmp_path / name for name in ("01_Bird+house.dxf", "02_vase.ctb", "03_Díl.txt"))
    for path in paths:
        path.write_text(path.name, encoding="utf-8")
    visits = []

    def exercise(w: BulkImport) -> int:
        show(w)
        w.selection.add(paths)
        press = lambda control: qtbot.keyClick(control, Qt.Key.Key_Space)
        press(w.next)
        rev = w.review
        assert rev.groups.rowCount() == 3 and rev.groups.item(0, 0).text() == "Bird house"
        qtbot.keyClick(rev.groups, Qt.Key.Key_F2)
        editor = rev.groups.findChild(QLineEdit)
        assert editor is not None
        qtbot.keyClicks(editor, "Laser design")
        qtbot.keyClick(editor, Qt.Key.Key_Return)
        QApplication.processEvents()
        assert rev.plan.groups[0].name == "Laser design"
        press(w.back)
        press(w.next)
        assert rev.plan.groups[0].name == "Laser design"
        press(w.next)
        props = w.properties
        assert len(props.products.selectedItems()) == 3
        qtbot.keyClicks(props.fields["tags"].field, "group, test")
        press(props.apply)
        props.products.setCurrentRow(1)
        qtbot.keyClicks(props.fields["author"], "Maker")
        press(w.next)
        assert w.pages.currentIndex() == 3 and w.summary.rows.rowCount() == 3
        press(w.back)
        press(w.back)
        assert rev.plan.groups[1].metadata.author == "Maker"
        assert not rev.plan.groups[0].metadata.author
        assert all(g.metadata.tags == ("group", "test") for g in rev.plan.groups)
        assert ui.manager.catalog.browse().count == 0
        qtbot.keyClick(rev.groups, Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
        press(rev.merge)
        assert rev.groups.rowCount() == 2 and rev.files.rowCount() == 2
        rev.groups.setCurrentCell(1, 0)
        press(rev.exclude)
        assert rev.groups.rowCount() == 1 and len(rev.plan.skipped) == 1
        for _ in range(3):
            press(w.next)
        assert w.saved and w.pages.currentIndex() == 4 and w.receipt.rows.rowCount() == 3
        visits.append(w.report.results[0].product.id)
        qtbot.keyClick(w, Qt.Key.Key_Escape)
        return w.result()

    monkeypatch.setattr(BulkImport, "exec", exercise)
    ui.browser.bulk_import.click()
    idle(ui, qtbot)
    assert visits == [p.id for p in ui.browser.model.rows]
    assert len(ui.manager.catalog.files.list(visits[0])) == 2


def test_matches_attach_and_retry(launch: Launch, tmp_path: Path, qtbot: QtBot,
                                  monkeypatch: pytest.MonkeyPatch) -> None:
    from makerhub.domain.imports import Target

    ui = start(launch, tmp_path, qtbot)
    catalog = ui.manager.catalog
    target = catalog.create(Metadata("Demo"))
    paths = tuple(tmp_path / name for name in ("A.dxf", "B.dxf", "Demo.dxf"))
    for path in paths:
        path.write_bytes(b"identical")
    wizard = BulkImport(ui.browser, catalog, ui.jobs, paths=paths)
    show(wizard)
    wizard.next.click()
    rev = wizard.review
    assert rev.plan.unresolved == 2 and rev.keep.isVisible()
    rev.jump.click()
    assert rev.groups.currentRow() == 1 and rev.actions.currentIndex() == -1
    rev.skip_all.click()
    assert len(rev.plan.active) == 1
    rev.allow_all.click()
    assert len(rev.plan.active) == 3 and not rev.plan.unresolved
    rev.groups.setCurrentCell(1, 0)
    monkeypatch.setattr(wizard.selection, "choose", lambda: Target.from_product(target))
    rev.attach.click()
    assert rev.plan.groups[-1].target.id == target.id
    rev.keep.click()
    wizard.next.click()
    wizard.next.click()
    paths[2].write_bytes(b"new")
    wizard.next.click()
    assert len(wizard.report.unfinished) == 1
    wizard.next.click()
    assert len(rev.plan.groups) == 1 and not rev.plan.unresolved
    rev.keep.setChecked(True)
    for _ in range(3):
        wizard.next.click()
    assert not wizard.report.unfinished and catalog.browse().count == 3
    assert len(catalog.files.list(target.id)) == 1
    wizard.reject()
    idle(ui, qtbot)


@pytest.mark.parametrize("missing", [False, True])
def test_changed_link_clears_browser(launch: Launch, tmp_path: Path, qtbot: QtBot,
                                     monkeypatch: pytest.MonkeyPatch, missing: bool) -> None:
    ui = start(launch, tmp_path, qtbot)
    catalog = ui.manager.catalog
    svg = tmp_path / "demo.svg"
    svg.write_bytes(b'<svg width="20" height="20"><rect width="8" height="8" fill="red"/></svg>')
    product = catalog.create(Metadata("Demo"))
    catalog.files.import_files(product.id, catalog.files.review([svg]).accepted, mode="link")
    ui.browser.reload()
    idle(ui, qtbot)
    assert product.id in ui.browser.model.photos
    if missing:
        svg.unlink()
    else:
        svg.write_bytes(svg.read_bytes().replace(b"red", b"tan"))

    def close(dialog: Detail) -> int:
        show(dialog)
        dialog.tabs.setCurrentWidget(dialog.files)
        idle(ui, qtbot)
        dialog.reject()
        return 0

    monkeypatch.setattr(Detail, "exec", close)
    ui.browser.open_product(ui.browser.model.index(0, 0))
    idle(ui, qtbot)
    assert product.id not in ui.browser.model.photos
    assert not ui.browser.model.index(0, 0).data(Qt.ItemDataRole.DecorationRole)


def test_copy_only_drops_gallery_and_links(launch: Launch, tmp_path: Path, qtbot: QtBot) -> None:
    ui = start(launch, tmp_path, qtbot)
    catalog = ui.manager.catalog
    file = tmp_path / "Photo.png"
    Image.new("RGB", (32, 32), "purple").save(file)
    original = file.read_bytes()
    wizard = BulkImport(ui, catalog, ui.jobs)
    show(wizard)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(file))])
    for copy in (False, True):
        actions = Qt.DropAction.MoveAction
        if copy:
            actions |= Qt.DropAction.CopyAction
        event = QDropEvent(QPointF(5, 5), actions, data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier)
        wizard.dropEvent(event)
        assert event.isAccepted() == copy
        if copy:
            assert event.dropAction() == Qt.DropAction.CopyAction
    assert wizard.selection.paths.count() == 1
    wizard.next.click()
    idle(ui, qtbot)
    assert not wizard.review.picture.pixmap().isNull()
    wizard.review.photo.click()
    wizard.next.click()
    wizard.properties.fields["mode"].setCurrentIndex(1)
    wizard.next.click()
    assert wizard.summary.confirm.isVisible()
    assert wizard.plan.groups[0].required == len(original)
    wizard.summary.confirm.click()
    wizard.next.click()
    created = wizard.report.results[0].product
    assert created.cover and catalog.files.list(created.id)[0].path == file
    assert file.read_bytes() == original
    wizard.reject()
    idle(ui, qtbot)


def test_local_drops(tmp_path: Path) -> None:
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(tmp_path))])
    assert local_paths(data) == (tmp_path,)
    for url in ("file://server/path", "https://example.invalid/x", "file:relative.txt"):
        data.setUrls([QUrl(url)])
        assert local_paths(data) == ()


@pytest.mark.parametrize("mode", ["files", "folder"])
def test_hundreds_responsive(launch: Launch, tmp_path: Path, qtbot: QtBot, mode: str) -> None:
    ui = start(launch, tmp_path, qtbot)
    catalog = ui.manager.catalog
    folder = tmp_path / "set"
    folder.mkdir()
    for i in range(300):
        (folder / f"part_{i}.dxf").write_bytes(str(i).encode())
    wizard = BulkImport(ui, catalog, ui.jobs, paths=(folder,))
    show(wizard)
    wizard.selection.mode.setCurrentIndex(wizard.selection.mode.findData(mode))
    beats = []
    pulse = QTimer(wizard, interval=15)
    pulse.timeout.connect(lambda: beats.append(monotonic()))
    pulse.start()
    start_at = monotonic()
    wizard.next.click()
    scan = monotonic()
    assert sum(len(g.items) for g in wizard.review.plan.groups) == 300 and len(beats) >= 2
    wizard.next.click()
    wizard.next.click()
    beats.clear()
    begin = monotonic()
    wizard.next.click()
    pulse.stop()
    print(f"300 inputs ({mode}) · review {scan-start_at:.2f}s · save {monotonic()-begin:.2f}s · {len(beats)} UI ticks")
    assert len(beats) >= 2 and wizard.saved
    assert not wizard.report.unfinished
    if mode == "folder":
        assert len(catalog.files.list(wizard.report.results[0].product.id)) == 300
    else:
        assert catalog.browse().count == 300
    wizard.reject()
    idle(ui, qtbot)
