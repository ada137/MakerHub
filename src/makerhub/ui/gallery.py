from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QPixmap
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMessageBox,
    QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import Candidate, CatalogError, Photo, Preview, Product
from makerhub.services.catalog import Catalog
from makerhub.services.gallery import Gallery
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import CheckList, button, label


class ImportPreview(QDialog):
    def __init__(self, parent: QWidget, preview: Preview) -> None:
        super().__init__(parent)
        self.setWindowTitle("Review photos")
        self.resize(540, 385)
        self.preview = preview
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        layout.addWidget(label("Review photos", "section"))
        layout.addWidget(label(f"{len(preview.accepted)} available   ·   {len(preview.rejected)} skipped",
                               "muted"))
        self.files = CheckList()
        self.files.setAccessibleName("Photos to import")
        for item in preview.accepted:
            note = "   ·   Duplicate content" if item.duplicate else ""
            row = QListWidgetItem(f"{item.photo.name}    {item.photo.size:,} bytes{note}", self.files)
            row.setToolTip(f"{item.source}{note}")
            row.setCheckState(Qt.CheckState.Checked)
        for name, message in preview.rejected:
            row = QListWidgetItem(f"{name}   ·   Skipped — {message}", self.files)
            row.setToolTip(row.text())
            row.setFlags(Qt.ItemFlag.ItemIsEnabled)
        layout.addWidget(self.files)
        layout.addWidget(label("MakerHub copies the selected originals into this library.", "fine", wrap=True))
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.submit = button("Import selected", "primary")
        self.submit.clicked.connect(self.accept)
        self.files.itemChanged.connect(self._selection)
        self._selection()
        actions.addWidget(self.submit)
        layout.addLayout(actions)

    def selection(self) -> tuple[Candidate, ...]:
        return tuple(candidate for i, candidate in enumerate(self.preview.accepted)
                     if self.files.item(i).checkState() == Qt.CheckState.Checked)

    def _selection(self) -> None:
        self.submit.setEnabled(bool(self.selection()))


class Picture(QLabel):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("picture")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(160, 155)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self._request = 0

    def _start(self, message: str) -> int:
        self._request += 1
        self.setText(message)
        self.setAccessibleName(message)
        return self._request

    def _show(self, data: bytes | None, name: str, missing: str) -> None:
        pixmap = QPixmap()
        if data and pixmap.loadFromData(data, "PNG"):
            scale = self.devicePixelRatioF()
            preview = pixmap.scaled(
                round(252 * scale), round(216 * scale), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            preview.setDevicePixelRatio(scale)
            self.setPixmap(preview)
            self.setAccessibleName(name)
        else:
            self.setText(missing)
            self.setAccessibleName(missing)

    def load(self, photo: Photo | None, gallery: Gallery, jobs: Jobs) -> None:
        token = self._start("Loading…" if photo else "No photo")
        if not photo:
            return

        def done(data: bytes | None, error: str) -> None:
            if token == self._request:
                self._show(data, photo.name, "Photo unavailable")

        jobs.submit(lambda: gallery.preview(photo), done)

    def load_cover(self, product: Product, catalog: Catalog, jobs: Jobs) -> None:
        if product.cover or not product.has_files:
            self.load(product.cover, catalog.gallery, jobs)
            return
        token = self._start("Loading preview…")
        jobs.thumbnail(lambda update: catalog.cover(product, update), lambda: token == self._request,
                       lambda data, error: self._show(data, "Automatic file preview", "No preview"))

    def stop(self) -> None:
        self._request += 1


class GalleryPanel(QWidget):
    changed = Signal()

    def __init__(self, gallery: Gallery, jobs: Jobs) -> None:
        super().__init__()
        self.gallery = gallery
        self.jobs = jobs
        self.pid = ""
        self.photos: tuple[Photo, ...] = ()
        self.setAcceptDrops(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        row = QHBoxLayout()
        self.hint = label("Drop photos here or use Add photos.", "muted", wrap=True)
        row.addWidget(self.hint, 1)
        self.add = button("Add photos…", "primary")
        self.add.clicked.connect(self._pick)
        row.addWidget(self.add)
        layout.addLayout(row)
        content = QHBoxLayout()
        self.list = QListWidget()
        self.list.setAccessibleName("Gallery order")
        self.list.setAcceptDrops(False)
        self.list.currentRowChanged.connect(self._selection)
        content.addWidget(self.list, 1)
        self.picture = Picture()
        self.picture.setFixedWidth(266)
        content.addWidget(self.picture)
        layout.addLayout(content, 1)
        self.actions = {}
        tools = QHBoxLayout()
        for code, text in (("earlier", "Move up"), ("later", "Move down"),
                           ("cover", "Use as cover"), ("remove", "Remove…")):
            item = button(text)
            item.clicked.connect(lambda checked=False, action=code: self.change(action))
            tools.addWidget(item)
            self.actions[code] = item
        layout.addLayout(tools)
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        layout.addWidget(self.error)

    def display(self, product: Product) -> None:
        self.pid = product.id
        editable = product.archived_at is None
        self.add.setEnabled(editable)
        self.setAcceptDrops(editable)
        self.hint.setText("Drop photos here or use Add photos." if editable else "Restore to change photos.")
        self.error.hide()
        gallery, pid = self.gallery, self.pid
        self._populate(self.jobs.call(self, lambda: gallery.photos(pid)))

    def _populate(self, photos: tuple[Photo, ...], selected: str = "") -> None:
        self.photos = photos
        self.list.blockSignals(True)
        self.list.clear()
        index = 0
        auto_cover = not any(photo.cover for photo in photos)
        for i, photo in enumerate(photos):
            prefix = "Cover   ·   " if photo.cover else ""
            if auto_cover and i == 0:
                prefix = "Auto cover   ·   "
            item = QListWidgetItem(prefix + photo.name, self.list)
            item.setToolTip(f"{photo.name}   ·   {photo.size:,} bytes")
            if photo.id == selected:
                index = i
        self.list.setCurrentRow(index)
        self.list.blockSignals(False)
        self._selection(self.list.currentRow())

    def _selection(self, index: int) -> None:
        current = self.photos[index] if 0 <= index < len(self.photos) else None
        enabled = self.add.isEnabled() and current is not None
        self.actions["earlier"].setEnabled(enabled and index > 0)
        self.actions["later"].setEnabled(enabled and index < len(self.photos)-1)
        self.actions["cover"].setEnabled(enabled and not current.cover)
        self.actions["remove"].setEnabled(enabled)
        self.picture.load(current, self.gallery, self.jobs)

    def _pick(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add photos", "", "Photos (*.jpg *.jpeg *.png *.webp);;All files (*)"
        )
        self.import_files(tuple(Path(p) for p in paths))

    def _accept_copy(self, event: QDropEvent) -> bool:
        urls = event.mimeData().urls()
        if (not self.add.isEnabled() or not (event.possibleActions() & Qt.DropAction.CopyAction)
                or not urls or any(not url.isLocalFile() or url.host() for url in urls)):
            event.ignore()
            return False
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        return True

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        self._accept_copy(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if self._accept_copy(event):
            self.import_files(tuple(Path(url.toLocalFile()) for url in event.mimeData().urls()))

    def import_files(self, paths: tuple[Path, ...]) -> None:
        if not paths or not self.add.isEnabled():
            return
        self.error.hide()
        pid, gallery = self.pid, self.gallery
        try:
            preview = self.jobs.batch(self, "Checking photos…", lambda update: gallery.inspect(pid, paths, update))
            dialog = ImportPreview(self, preview)
            approved = dialog.exec() == QDialog.DialogCode.Accepted
            items = dialog.selection()
            dialog.deleteLater()
            if not approved or not items:
                return
            result = self.jobs.batch(
                self, "Importing photos…", lambda update: gallery.import_photos(pid, items, update)
            )
            self._populate(result, items[0].photo.id)
            self.changed.emit()
        except CatalogError as exc:
            self._failed(exc)

    def change(self, action: str) -> None:
        index = self.list.currentRow()
        if index < 0 or not self.add.isEnabled():
            return
        if action == "remove" and QMessageBox.question(
            self, "Remove photo?", "Remove this photo from the gallery? The managed original will be retained.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        self.error.hide()
        photo, gallery = self.photos[index], self.gallery
        try:
            result = self.jobs.call(self, lambda: gallery.change(photo.product_id, photo.id, action))
            self._populate(result, photo.id)
            self.changed.emit()
        except CatalogError as exc:
            self._failed(exc)

    def _failed(self, error: CatalogError) -> None:
        self.error.setText(str(error))
        self.error.show()
