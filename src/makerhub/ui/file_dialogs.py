"""Review a product, file selection or revision before making a change."""

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QLineEdit, QListWidget,
    QListWidgetItem, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from makerhub.domain.assets import MODES, ROLES, Asset, Review, Revision, Source
from makerhub.domain.catalog import CatalogError, Cursor, Product, Query
from makerhub.services.catalog import Catalog
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import CheckList, ChoiceBox, ElidedLabel, button, label


def table(headings: tuple[str, ...], title: str) -> QTableWidget:
    widget = QTableWidget(0, len(headings))
    widget.setAccessibleName(title)
    widget.setHorizontalHeaderLabels(headings)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setShowGrid(False)
    widget.setWordWrap(False)
    widget.setAlternatingRowColors(True)
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(39)
    widget.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    widget.horizontalHeader().setMinimumSectionSize(87)
    return widget


def row_values(view: QTableWidget, row: int, values: tuple[str, ...]) -> None:
    for column, value in enumerate(values):
        item = QTableWidgetItem(value)
        item.setToolTip(value)
        view.setItem(row, column, item)


def options(values: dict[str, str], title: str) -> ChoiceBox:
    box = ChoiceBox()
    box.setAccessibleName(title)
    for code, name in values.items():
        box.addItem(name, code)
    return box


class Form(QDialog):
    def __init__(self, parent: QWidget, title: str, width: int = 645, height: int = 480) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(width, height)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(22, 20, 22, 20)
        self.body.setSpacing(12)
        self.body.addWidget(label(title, "section"))

    def buttons(self, title: str, extra: QPushButton | None = None) -> None:
        actions = QHBoxLayout()
        if extra:
            actions.addWidget(extra)
        actions.addStretch()
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.submit = button(title, "primary")
        self.submit.clicked.connect(self.accept)
        actions.addWidget(self.submit)
        self.body.addLayout(actions)


class TargetProduct(Form):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, selected: Product | None,
                 title: str = "Choose a product for import") -> None:
        super().__init__(parent, title)
        self.catalog, self.jobs, self.selected = catalog, jobs, selected
        self.rows: list[Product] = []
        self.after: Cursor | None = None
        self.search = QLineEdit()
        self.search.setAccessibleName("Find target product")
        self.search.setPlaceholderText("Search by product, tag or ID")
        self.body.addWidget(self.search)
        self.results = QListWidget()
        self.results.setAccessibleName(title)
        self.body.addWidget(self.results)
        self.more = button("More products")
        self.buttons("Continue", self.more)
        self.delay = QTimer(self, interval=180, singleShot=True)
        self.delay.timeout.connect(self.refresh)
        self.search.textChanged.connect(self._search_changed)
        self.search.returnPressed.connect(self.refresh)
        self.more.clicked.connect(lambda: self.refresh(True))
        self.results.currentRowChanged.connect(lambda index: self.submit.setEnabled(index >= 0))
        self.results.itemActivated.connect(self.accept)
        self.refresh()
        self.search.setFocus()

    def _search_changed(self) -> None:
        # Never accept a selection from the previous search while the query is pending.
        self.results.clear()
        self.rows.clear()
        self.more.hide()
        self.submit.setEnabled(False)
        self.delay.start()

    def refresh(self, more: bool = False) -> None:
        self.delay.stop()
        text = self.search.text()
        cursor = self.after if more else None
        if not more:
            self.results.clear()
            self.rows.clear()
        try:
            page = self.jobs.call(self, lambda: self.catalog.browse(Query(text), after=cursor))
        except CatalogError as exc:
            QMessageBox.warning(self, "Search unavailable", str(exc))
            return
        self.after = page.next_cursor
        self.more.setVisible(self.after is not None)
        entries = list(page.rows)
        if not more and self.selected and not text and self.selected not in entries:
            entries.insert(0, self.selected)
        for product in entries:
            if more and self.selected and product.id == self.selected.id and product in self.rows:
                continue
            self.rows.append(product)
            self.results.addItem(f"{product.metadata.name}    ·    {product.display_id}")
            if product == self.selected:
                self.results.setCurrentRow(len(self.rows) - 1)
        if not self.rows:
            empty = QListWidgetItem("No matching products. Create a product first.", self.results)
            empty.setFlags(Qt.ItemFlag.NoItemFlags)
        self.submit.setEnabled(bool(self.rows) and self.results.currentRow() >= 0)

    def accept(self) -> None:
        index = self.results.currentRow()
        if 0 <= index < len(self.rows):
            self.selected = self.rows[index]
            super().accept()


class ImportReview(Form):
    def __init__(self, parent: QWidget, review: Review, action: str) -> None:
        titles = {"add": "Review files", "revision": "Add revision",
                  "snapshot": "Create managed snapshot", "relink": "Review link target"}
        super().__init__(parent, titles[action], 690, 510)
        self.review = review
        self.action = action
        self.summary = label("", "muted")
        self.body.addWidget(self.summary)
        fields = QHBoxLayout()
        self.mode = options(MODES, "Storage mode")
        self.role = options(ROLES, "File role")
        if action == "add":
            fields.addWidget(label("Storage"))
            fields.addWidget(self.mode)
            fields.addSpacing(12)
            fields.addWidget(label("Role"))
            fields.addWidget(self.role, 1)
            self.body.addLayout(fields)
        self.hint = label("", "muted", wrap=True)
        self.body.addWidget(self.hint)
        self.items = CheckList()
        self.items.setAccessibleName("Files to import")
        for source in review.accepted:
            name = "/".join(filter(None, (source.group, source.path.name)))
            prefix = "Duplicate   ·   " if source.duplicate else ""
            row = QListWidgetItem(f"{prefix}{name}   ·   {source.size:,} bytes", self.items)
            row.setCheckState(Qt.CheckState.Checked)
            row.setToolTip(str(source.path))
        for path, error in review.rejected:
            row = QListWidgetItem(f"Skipped   ·   {error}   ·   {Path(path).name}", self.items)
            row.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            row.setToolTip(path)
        self.body.addWidget(self.items, 1)
        self.path = ElidedLabel("fine")
        self.body.addWidget(self.path)
        self.items.currentItemChanged.connect(
            lambda item, _: self.path.display(item.toolTip() if item else "")
        )
        self.items.setCurrentRow(0)
        self.note = QLineEdit()
        self.note.setPlaceholderText("Optional revision note")
        self.note.setAccessibleName("Revision note")
        self.body.addWidget(self.note)
        self.buttons("Relink" if action == "relink" else "Import selected")
        self.items.itemChanged.connect(self._selection)
        self.mode.currentIndexChanged.connect(self._selection)
        self._selection()

    def selected(self) -> tuple[Source, ...]:
        return tuple(s for i, s in enumerate(self.review.accepted)
                     if self.items.item(i).checkState() == Qt.CheckState.Checked)

    def _selection(self) -> None:
        selected = self.selected()
        self.summary.setText(f"{len(selected):,} selected    ·    {sum(i.size for i in selected):,} bytes"
                             f"    ·    {len(self.review.rejected):,} skipped")
        self.submit.setEnabled(bool(selected) and (self.action == "add" or len(selected) == 1))
        linked = self.mode.currentData() == "link" or self.action == "relink"
        self.note.setVisible(not linked)
        if linked:
            self.hint.setText("Keep the original in place. MakerHub saves a read-only link and checks for changes.")
        elif self.action == "snapshot":
            self.hint.setText("Create an independent managed file. The original link stays in this product.")
        elif self.action == "revision":
            self.hint.setText("This becomes the current revision. Earlier versions remain available.")
        else:
            self.hint.setText("Copy the selected originals into this library. Folder structure is kept for sets.")


class History(Form):
    def __init__(self, parent: QWidget, file: Asset, revisions: tuple[Revision, ...]) -> None:
        super().__init__(parent, "Revision history", 710, 455)
        self.revisions = revisions
        self.current = file.current
        self.table = table(("Original name", "Revision", "Date", "Bytes"), "File revisions")
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 159)
        self.table.setRowCount(len(revisions))
        selected = 0
        for i, rev in enumerate(revisions):
            tag = f"r{rev.number}"
            if rev == self.current:
                tag += "    Current"
                selected = i
            date = datetime.fromtimestamp(rev.created / 1_000_000).strftime("%d %b %Y, %H:%M")
            row_values(self.table, i, (rev.name, tag, date, f"{rev.size:,}"))
        self.body.addWidget(self.table, 1)
        self.note = ElidedLabel("muted")
        self.body.addWidget(self.note)
        self.hash = QLineEdit()
        self.hash.setReadOnly(True)
        self.hash.setAccessibleName("Revision SHA-256")
        self.body.addWidget(self.hash)
        self.add = button("Add revision…")
        self.add.clicked.connect(lambda: self.done(2))
        self.buttons("Make current", self.add)
        self.table.itemSelectionChanged.connect(self._selection)
        self.table.selectRow(selected)

    def _selection(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            revision = self.revisions[row]
            self.note.display(revision.note or "No revision note")
            self.hash.setText(revision.digest.hex())
            self.submit.setEnabled(revision != self.current)


class FileSettings(Form):
    def __init__(self, parent: QWidget, asset: Asset) -> None:
        super().__init__(parent, "File details", 600, 360)
        layout = QFormLayout()
        layout.setSpacing(10)
        self.role = options(ROLES, "File role")
        self.role.setCurrentIndex(self.role.findData(asset.role))
        self.state = options({"active": "Active", "archived": "Archived"}, "Visibility")
        self.state.setCurrentIndex(int(asset.archived))
        for title, text in (("Name", asset.name), ("Location", str(asset.path) if asset.path else "Managed copy"),
                            ("Folder", asset.group or "—"), ("Size", f"{asset.size:,} bytes"),
                            ("SHA-256", asset.digest.hex())):
            field = QLineEdit(text)
            field.setReadOnly(True)
            field.setAccessibleName(title)
            field.setCursorPosition(0)
            layout.addRow(title, field)
        layout.addRow("Role", self.role)
        layout.addRow("Visibility", self.state)
        self.body.addLayout(layout)
        self.body.addWidget(label("Archived files keep their history and are excluded from copies.", "fine"))
        self.buttons("Save changes")
