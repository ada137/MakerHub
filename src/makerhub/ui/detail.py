from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QMessageBox, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError, Product
from makerhub.services.catalog import Catalog
from makerhub.ui.attachments import FilesPanel
from makerhub.ui.gallery import GalleryPanel, Picture
from makerhub.ui.jobs import Jobs
from makerhub.ui.stock import StockPanel
from makerhub.ui.production import ProductionPanel
from makerhub.ui.sales import SalesPanel
from makerhub.ui.costs import CostsPanel
from makerhub.ui.product_form import ProductForm
from makerhub.ui.widgets import ElidedLabel, button, label


def local_date(micros: int) -> str:
    return datetime.fromtimestamp(micros / 1_000_000).strftime("%d %b %Y, %H:%M")


def _overview(product: Product) -> str:
    data = product.metadata
    lines = [data.description] if data.description else []
    for title, value in (
        ("Category", data.category), ("Technologies", ", ".join(data.technologies)),
        ("Collections", ", ".join(data.collections)), ("Tags", ", ".join(data.tags)),
        ("Materials", ", ".join(data.materials)), ("Source", data.source_url), ("Author", data.author),
        ("License", data.license), ("Notes", data.notes),
        ("Created", local_date(product.created_at)), ("Updated", local_date(product.updated_at)),
        ("UUID", product.uuid),
    ):
        if value:
            lines.append(f"{title}    {value}")
    return "\n\n".join(lines)


class Detail(QDialog):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, product: Product) -> None:
        super().__init__(parent)
        self.catalog, self.jobs = catalog, jobs
        self.changed = False
        self.setWindowTitle("Product details")
        area = self.screen().availableGeometry()
        self.resize(min(865, area.width() - 24), min(625, area.height() - 54))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        top = QHBoxLayout()
        heading = QVBoxLayout()
        self.title = ElidedLabel("title")
        self.identity = label("", "muted")
        self.identity.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        heading.addWidget(self.title)
        heading.addWidget(self.identity)
        top.addLayout(heading, 1)
        self.favorite = button("Favorite")
        self.favorite.clicked.connect(self._favorite)
        top.addWidget(self.favorite)
        self.edit = button("Edit product", "primary")
        self.edit.clicked.connect(self._edit)
        top.addWidget(self.edit)
        layout.addLayout(top)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        overview = QWidget()
        row = QHBoxLayout(overview)
        row.setContentsMargins(18, 18, 18, 18)
        self.cover = Picture()
        self.cover.setFixedWidth(266)
        row.addWidget(self.cover)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setAccessibleName("Product metadata")
        row.addWidget(self.text, 1)
        self.tabs.addTab(overview, "Overview")
        self.files = FilesPanel(catalog.files, jobs)
        self.files.changed.connect(self._content_changed)
        self.tabs.addTab(self.files, "Files")
        self.gallery = GalleryPanel(catalog.gallery, jobs)
        self.gallery.changed.connect(self._content_changed)
        self.tabs.addTab(self.gallery, "Images")
        self.stock = StockPanel(catalog.workshop, jobs)
        self.costs = CostsPanel(catalog.workshop, jobs)
        self.stock.changed.connect(self._content_changed)
        self.costs.changed.connect(self._content_changed)
        self.tabs.addTab(self.stock, "Stock")
        self.tabs.addTab(self.costs, "Costs")
        self.production = ProductionPanel(jobs, catalog)
        self.production.changed.connect(self._content_changed)
        self.tabs.addTab(self.production, "Production")
        self.sales = SalesPanel(jobs, catalog)
        self.sales.changed.connect(self._content_changed)
        self.tabs.addTab(self.sales, "Sales")
        self.tabs.currentChanged.connect(self._tab_changed)
        self.error = label("", "notice", wrap=True)
        layout.addWidget(self.error)
        self.error.hide()
        actions = QHBoxLayout()
        self.archive = button("Archive…")
        self.archive.clicked.connect(self._archive)
        self.duplicate = button("Duplicate…")
        self.duplicate.clicked.connect(self._duplicate)
        actions.addWidget(self.archive)
        actions.addWidget(self.duplicate)
        self.label_button = button("Label…")
        self.label_button.setAccessibleName("Preview, save or print product label")
        self.label_button.clicked.connect(self._label)
        actions.addWidget(self.label_button)
        actions.addStretch()
        close = button("Close")
        close.clicked.connect(self.accept)
        actions.addWidget(close)
        layout.addLayout(actions)
        self.finished.connect(self._stop)
        self._display(product, refresh_gallery=True)

    def _stop(self) -> None:
        self.cover.stop()
        self.gallery.picture.stop()
        self.jobs.interrupt_previews()

    def _tab_changed(self, index: int) -> None:
        if index == 0:
            self.cover.load_cover(self.product, self.catalog, self.jobs)
            return
        self.cover.stop()
        self.jobs.interrupt_previews()
        if self.tabs.widget(index) == self.files:
            self.files.activate()
        elif self.tabs.widget(index) in (self.stock, self.costs, self.production, self.sales):
            panel = self.tabs.widget(index)
            try:
                panel.display(self.product)
                panel.setEnabled(True)
            except CatalogError as exc:
                panel.setEnabled(False)
                self._failed(exc)

    def _display(self, product: Product, *, refresh_gallery: bool = False) -> None:
        self.product = product
        data = product.metadata
        self.title.display(data.name)
        archived = product.archived_at is not None
        suffix = "    ·    Archived" if archived else ""
        self.identity.setText(f"{product.display_id}    ·    {data.status.title()}{suffix}")
        self.favorite.setText("★  Favorite" if data.favorite else "☆  Favorite")
        self.favorite.setEnabled(not archived)
        self.edit.setEnabled(not archived)
        self.archive.setText("Restore" if archived else "Archive…")
        self.text.setPlainText(_overview(product))
        if self.tabs.currentIndex() == 0:
            self.cover.load_cover(product, self.catalog, self.jobs)
        if refresh_gallery:
            self.files.display(product)
            self.gallery.display(product)
        else:
            self.files.product = product
        if self.tabs.currentWidget() in (self.stock, self.costs, self.production, self.sales):
            self._tab_changed(self.tabs.currentIndex())
        self.tabs.setTabText(self.tabs.indexOf(self.files), f"Files ({len(self.files.rows)})")
        self.tabs.setTabText(self.tabs.indexOf(self.gallery), f"Images ({len(self.gallery.photos)})")

    def _failed(self, exc: CatalogError) -> None:
        self.error.setText(str(exc))
        self.error.show()

    def _content_changed(self) -> None:
        self.changed = True
        pid = self.product.id
        try:
            self._display(self.jobs.call(self, lambda: self.catalog.get(pid)))
        except CatalogError as exc:
            self._failed(exc)

    def _label(self) -> None:
        from makerhub.ui.labels import LabelDialog

        pid = self.product.id
        try:
            costs = self.jobs.call(self, lambda: self.catalog.workshop.costs(pid))
            dialog = LabelDialog(self, self.catalog, self.jobs, self.product, costs)
            dialog.exec()
            dialog.deleteLater()
        except CatalogError as exc:
            self._failed(exc)

    def _edit(self) -> None:
        try:
            choices = self.jobs.call(self, self.catalog.choices)
            dialog = ProductForm(self, self.catalog, self.jobs, choices, self.product)
            if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved:
                self.changed = True
                self._display(dialog.saved)
            dialog.deleteLater()
        except CatalogError as exc:
            self._failed(exc)

    def _favorite(self) -> None:
        product = self.product
        try:
            self._display(self.jobs.call(self, lambda: self.catalog.favorite(product.id, not product.metadata.favorite)))
            self.changed = True
        except CatalogError as exc:
            self._failed(exc)

    def _duplicate(self) -> None:
        confirm = QMessageBox.question(
            self, "Duplicate product?",
            "Create a new draft with the same name, description, labels, source and notes? "
            "Files, links, photos, stock, costs and favorite status stay with the original.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            try:
                pid = self.product.id
                result = self.jobs.call(self, lambda: self.catalog.duplicate(pid))
                self.changed = True
                self.tabs.setCurrentIndex(0)
                self._display(result, refresh_gallery=True)
            except CatalogError as exc:
                self._failed(exc)

    def _archive(self) -> None:
        archive = self.product.archived_at is None
        if archive and QMessageBox.question(
            self, "Archive product?", "Hide this product from the current catalog? "
            "Metadata, photos, files, stock history and costs stay in the library. "
            "You can restore this product from Archived only.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            pid = self.product.id
            self.product = self.jobs.call(self, lambda: self.catalog.archive(pid, archive))
            self.changed = True
            self.accept()
        except CatalogError as exc:
            self._failed(exc)
