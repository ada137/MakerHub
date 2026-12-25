"""Exercise the actual Files command, automatic covers, keyboard and Windows rendering."""

from collections.abc import Callable
from io import BytesIO
import os
from pathlib import Path
from threading import Event
from time import monotonic
from zipfile import ZipFile

import pytest
from PIL import Image
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QMouseEvent, QWheelEvent
from PySide6.QtWidgets import QApplication, QDialog, QPushButton
from pytestqt.qtbot import QtBot

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import Metadata
from makerhub.domain.models import Theme
from makerhub.domain.previews import Rendered
from makerhub.services.library import Request
from makerhub.ui import preview
from makerhub.ui.detail import Detail
from makerhub.ui.jobs import _BatchDialog
from makerhub.ui.preview import PreviewDialog
from makerhub.ui.window import MainWindow

Launch = Callable[[], MainWindow]
_MODEL = b"""v -1 -1 0
v 1 -1 0
v 1 1 0
v -1 1 0
v 0 0 2
f 4 3 2 1
f 1 2 5
f 2 3 5
f 3 4 5
f 4 1 5
"""


def _idle(ui: MainWindow, qtbot: QtBot) -> None:
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading or ui.jobs._callbacks), timeout=10000)


def _library(launch: Launch, tmp_path: Path, qtbot: QtBot, theme: Theme = Theme.LIGHT) -> MainWindow:
    ui = launch()
    ui._select_theme(theme)
    ui.activate(Request(tmp_path, "Catalog"))
    _idle(ui, qtbot)
    return ui


def _add(ui: MainWindow, path: Path, data: bytes = _MODEL) -> str:
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Demo part"))
    path.write_bytes(data)
    catalog.files.import_files(product.id, catalog.files.review([path]).accepted)
    return product.id


def _show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_file_preview_fallback_and_automatic_covers(
    launch: Launch, tmp_path: Path, qtbot: QtBot, theme: Theme, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ui = _library(launch, tmp_path, qtbot, theme)
    path = tmp_path / "pyramid.obj"
    pid = _add(ui, path)
    ui.browser.reload()
    _idle(ui, qtbot)
    assert pid in ui.browser.model.photos
    assert ui.browser.model.index(0, 0).data(Qt.ItemDataRole.DecorationRole)
    catalog = ui.manager.catalog
    detail = Detail(ui, catalog, ui.jobs, catalog.get(pid))
    _show(detail)
    _idle(ui, qtbot)
    assert not detail.cover.pixmap().isNull()
    detail.tabs.setCurrentWidget(detail.files)
    monkeypatch.setattr(preview, "graphics_available", lambda: False)
    shown = []

    def inspect(dialog: PreviewDialog) -> int:
        _show(dialog)
        shown.append(dialog.hint.text())
        assert not dialog.canvas and dialog.controls.isHidden()
        if "Static" in shown[-1]:
            assert not dialog.still.pixmap().isNull()
        else:
            assert dialog.still.text() == "No preview"
        dialog.accept()
        return 1

    monkeypatch.setattr(PreviewDialog, "exec", inspect)
    detail.files.preview.click()
    assert "Static preview" in shown[-1] and path.read_bytes() == _MODEL
    qtbot.keyClick(detail.files.table, Qt.Key.Key_Return)
    assert len(shown) == 2 and "Static preview" in shown[-1]
    other = tmp_path / "part.step"
    other.write_bytes(b"unsupported")
    catalog.files.import_files(pid, catalog.files.review([other]).accepted)
    detail.files.display(catalog.get(pid))
    detail.files.table.selectRow(1)
    detail.files.preview.click()
    assert "no supported preview" in shown[-1]
    detail.reject()
    detail.deleteLater()
    _idle(ui, qtbot)


def test_plate_static_view(launch: Launch, tmp_path: Path, qtbot: QtBot) -> None:
    ui = _library(launch, tmp_path, qtbot)
    img, package = BytesIO(), BytesIO()
    Image.new("RGB", (240, 200), "purple").save(img, "PNG")
    with ZipFile(package, "w") as archive:
        archive.writestr("Metadata/plate_1.png", img.getvalue())
    pid = _add(ui, tmp_path / "plate.3mf", package.getvalue())
    files = ui.manager.catalog.files
    asset, = files.list(pid)
    dialog = PreviewDialog(ui, asset, files.preview(pid, asset.id))
    _show(dialog)
    assert "Saved 3MF" in dialog.hint.text() and not dialog.still.pixmap().isNull()
    assert not dialog.canvas and dialog.controls.isHidden()
    dialog.accept()


def test_background_interrupt_and_user_cancel(
    launch: Launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch,
) -> None:
    ui = _library(launch, tmp_path, qtbot)
    pid = _add(ui, tmp_path / "pending.obj")
    catalog = ui.manager.catalog
    began, stopped = Event(), Event()

    def slow(data: bytes, kind: str, view: bool, meter: Meter) -> Rendered:
        began.set()
        try:
            until = monotonic() + 4
            while monotonic() < until:
                meter.tick()
                stopped.wait(0.01)
            raise AssertionError("Cancellation not sent")
        finally:
            stopped.set()

    monkeypatch.setattr(catalog.files.previews, "render", slow)
    ui.browser.reload()
    qtbot.waitUntil(began.is_set)
    ui.browser.search.setText("unrelated")
    qtbot.waitUntil(stopped.is_set, timeout=1600)
    _idle(ui, qtbot)
    assert not ui.browser.model.rows and not ui.browser.model.photos
    began.clear()
    stopped.clear()
    detail = Detail(ui, catalog, ui.jobs, catalog.get(pid))
    _show(detail)
    detail.tabs.setCurrentWidget(detail.files)
    _idle(ui, qtbot)
    began.clear()
    stopped.clear()
    beats = []
    timer = QTimer(detail)

    def cancel() -> None:
        beats.append(1)
        dialog = QApplication.activeModalWidget()
        if isinstance(dialog, _BatchDialog) and began.is_set() and len(beats) >= 3:
            dialog.cancel.click()

    timer.timeout.connect(cancel)
    timer.start(20)
    monkeypatch.setattr(PreviewDialog, "exec", lambda *_: pytest.fail("Cancelled preview opened"))
    detail.files.preview.click()
    timer.stop()
    assert stopped.is_set() and len(beats) >= 3 and detail.files.error.isHidden()
    detail.reject()


@pytest.mark.skipif(os.environ.get("MAKERHUB_DESKTOP_TEST") != "1", reason="Requires native Windows OpenGL")
@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_native_render_and_navigation(
    launch: Launch, tmp_path: Path, qtbot: QtBot, theme: Theme,
) -> None:
    from makerhub.ui.model_canvas import Camera

    ui = _library(launch, tmp_path, qtbot, theme)
    pid = _add(ui, tmp_path / "pyramid.obj")
    files = ui.manager.catalog.files
    asset, = files.list(pid)
    result = files.preview(pid, asset.id)
    assert result.faces == 6
    dialog = PreviewDialog(ui, asset, result)
    with qtbot.waitExposed(dialog):
        dialog.show()
    qtbot.waitUntil(lambda: bool(dialog.canvas and dialog.canvas.ready))
    canvas = dialog.canvas
    assert canvas and canvas.isValid()
    first = canvas.grabFramebuffer()
    assert not first.isNull() and first.pixelColor(first.width() // 2, first.height() // 2) != first.pixelColor(4, 4)
    qtbot.keyClick(canvas, Qt.Key.Key_Left)
    assert canvas.camera.yaw != Camera().yaw and canvas.grabFramebuffer() != first
    qtbot.keyClick(canvas, Qt.Key.Key_Up, Qt.KeyboardModifier.ShiftModifier)
    qtbot.keyClick(canvas, Qt.Key.Key_Plus)
    assert canvas.camera.y < 0 and canvas.camera.zoom > Camera().zoom
    qtbot.keyClick(canvas, Qt.Key.Key_F)
    assert canvas.camera.y == 0 and canvas.camera.yaw != Camera().yaw and canvas.camera.zoom == Camera().zoom
    qtbot.keyClick(canvas, Qt.Key.Key_R)
    assert canvas.camera == Camera()
    pos = QPointF(100, 100)
    for button in (Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton):
        qtbot.mousePress(canvas, button, pos=pos.toPoint())
        moved = pos + QPointF(60, 30)
        event = QMouseEvent(QEvent.Type.MouseMove, moved, moved, Qt.MouseButton.NoButton, button,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(canvas, event)
        qtbot.mouseRelease(canvas, button, pos=moved.toPoint())
    assert canvas.camera.x == 60 and canvas.camera.pitch != Camera().pitch
    event = QWheelEvent(pos, pos, QPoint(), QPoint(0, 120), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.ScrollUpdate, False)
    QApplication.sendEvent(canvas, event)
    assert canvas.camera.zoom > Camera().zoom
    controls = {item.text(): item for item in dialog.controls.findChildren(QPushButton)}
    controls["Fit"].click()
    assert canvas.camera.x == 0 and canvas.camera.zoom == Camera().zoom
    controls["Reset"].click()
    assert canvas.camera == Camera() and canvas.grabFramebuffer() == first
    canvas.failed.emit()
    qtbot.waitUntil(lambda: dialog.canvas is None)
    assert not dialog.still.pixmap().isNull() and dialog.controls.isHidden()
    dialog.accept()
    dialog.deleteLater()
