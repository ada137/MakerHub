"""A local file preview with a static image whenever graphics are unavailable."""

from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QOpenGLContext, QPixmap, QResizeEvent, QShowEvent
from PySide6.QtWidgets import QApplication, QDialog, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from makerhub.domain.assets import Asset
from makerhub.domain.previews import Rendered
from makerhub.ui.widgets import ElidedLabel, button, label

if TYPE_CHECKING:
    from makerhub.ui.model_canvas import ModelCanvas


def graphics_available() -> bool:
    if QApplication.platformName() != "windows":
        return False
    context = QOpenGLContext()
    return context.create() and context.isValid() and context.format().majorVersion() >= 2


class PreviewDialog(QDialog):
    def __init__(self, parent: QWidget, asset: Asset, result: Rendered | None, error: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle("File preview")
        area = self.screen().availableGeometry()
        self.resize(min(860, area.width() - 32), min(660, area.height() - 64))
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 18, 20, 16)
        self.body.setSpacing(12)
        top = QHBoxLayout()
        name = ElidedLabel("section")
        name.display(asset.name)
        top.addWidget(name, 1)
        meta = f"{asset.kind}    ·    {asset.size:,} bytes"
        if result and result.faces:
            meta = f"{asset.kind}    ·    {result.faces:,} triangles"
        top.addWidget(label(meta, "muted"))
        self.body.addLayout(top)
        self.image = QPixmap()
        self.still = QLabel()
        self.still.setObjectName("picture")
        self.still.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.still.setTextFormat(Qt.TextFormat.PlainText)
        self.still.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.still.setMinimumSize(260, 200)
        self.still.setAccessibleName(f"Preview of {asset.name}")
        self.body.addWidget(self.still, 1)
        self.hint = label("", "muted", wrap=True)
        self.body.addWidget(self.hint)
        actions = QHBoxLayout()
        self.body.addLayout(actions)
        self.controls = QWidget()
        row = QHBoxLayout(self.controls)
        row.setContentsMargins(0, 0, 0, 0)
        self.canvas: ModelCanvas | None = None
        for title, key in (("Zoom out", "−"), ("Zoom in", "+"), ("Fit", "F"), ("Reset", "R")):
            item = button(title)
            item.setToolTip(f"{title} ({key})")
            item.clicked.connect(lambda checked=False, cmd=title: self._command(cmd))
            row.addWidget(item)
        self.controls.hide()
        actions.addWidget(self.controls)
        actions.addStretch()
        close = button("Close")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        self.finished.connect(self._release)
        if not result or not self.image.loadFromData(result.image, "PNG"):
            self.still.setText("No preview")
            self.hint.setText(error or "This file has no supported preview.")
        elif not result.vertices:
            self.hint.setText("Static SVG preview" if asset.kind == "SVG" else
                              "Saved 3MF image  ·  This preview may show only one plate.")
        else:
            self._interactive(result.vertices)

    def _interactive(self, vertices: bytes) -> None:
        try:
            if graphics_available():
                from makerhub.ui.model_canvas import ModelCanvas

                self.canvas = ModelCanvas(vertices)
                self.canvas.failed.connect(self._fallback, Qt.ConnectionType.QueuedConnection)
                self.body.insertWidget(1, self.canvas, 1)
                self.still.hide()
                self.controls.show()
                self.hint.setText("Drag to rotate  ·  Right-drag to pan  ·  Scroll to zoom\n"
                                  "Arrows rotate  ·  Shift + arrows pan  ·  + / − zoom  ·  F fits  ·  R resets")
                self.canvas.setFocus()
                return
        except (RuntimeError, ImportError, OSError):
            pass
        self._fallback()

    def _command(self, name: str) -> None:
        if self.canvas:
            self.canvas.command(name)

    def _release(self) -> None:
        if self.canvas:
            self.canvas.release()

    def _fallback(self) -> None:
        if self.canvas:
            self.canvas.hide()
            self._release()
            self.canvas.deleteLater()
            self.canvas = None
        self.controls.hide()
        self.hint.setText("Static preview  ·  Interactive graphics are unavailable.")
        self.still.show()
        self.body.activate()
        self._scale()

    def _scale(self) -> None:
        if not self.image.isNull() and not self.still.isHidden():
            self.still.setPixmap(self.image.scaled(
                self.still.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            ))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._scale()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self, self._check)

    def _check(self) -> None:
        if self.canvas and not self.canvas.isValid():
            self._fallback()
        self._scale()
