"""Product metadata entry and combined catalog filters."""

import csv
from io import StringIO

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QListWidgetItem, QMenu, QMessageBox, QPlainTextEdit, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import (
    FACETS, GROUPS, STATUSES, CatalogError, Choices, Metadata, Product, Query, key,
)
from makerhub.services.catalog import Catalog
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import CheckList, ChoiceBox, button, label

LABELS = {"category": "Category", "technology": "Technologies", "tag": "Tags",
          "material": "Materials", "collection": "Collections", "status": "Status", "stock": "Stock"}


def encode_names(values: tuple[str, ...]) -> str:
    output = StringIO()
    csv.writer(output).writerow(values)
    return output.getvalue().strip()


class Names(QWidget):
    """Comma-separated editable names with shortcuts to reuse existing values."""

    def __init__(self, caption: str, options: tuple[str, ...], current: tuple[str, ...]) -> None:
        super().__init__()
        self.options = options
        self.field = QLineEdit(encode_names(current))
        self.field.setAccessibleName(caption)
        self.field.setPlaceholderText("Separate names with commas")
        self.setFocusProxy(self.field)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.field)
        self.pick = button("Choose…")
        self.pick.setAccessibleName(f"Choose {caption.lower()}")
        self.pick.setEnabled(bool(options))
        self.pick.clicked.connect(self._pick)
        row.addWidget(self.pick)

    def set_options(self, values: tuple[str, ...]) -> None:
        self.options = values
        self.pick.setEnabled(bool(values))

    def names(self) -> tuple[str, ...]:
        try:
            values = next(csv.reader([self.field.text()], skipinitialspace=True, strict=True))
        except csv.Error as exc:
            self.field.setFocus()
            raise CatalogError("Check the quotation marks in the list of names.") from exc
        return tuple(v.strip() for v in values if v.strip())

    def _pick(self) -> None:
        try:
            current = self.names()
        except CatalogError as exc:
            QMessageBox.warning(self, "Check names", str(exc))
            return
        selected = {key(v) for v in current}
        menu = QMenu(self)
        for option in self.options:
            action = menu.addAction(option.replace("&", "&&"))
            action.setData(option)
            action.setCheckable(True)
            action.setChecked(key(option) in selected)
        action = menu.exec(self.mapToGlobal(self.rect().bottomLeft()))
        if action:
            name = action.data()
            values = tuple(v for v in current if key(v) != key(name)) if key(name) in selected else (*current, name)
            self.field.setText(encode_names(values))
        menu.deleteLater()


def _form(tabs: QTabWidget, title: str) -> QFormLayout:
    page = QWidget()
    tabs.addTab(page, title)
    layout = QFormLayout(page)
    layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    layout.setContentsMargins(20, 20, 20, 20)
    layout.setSpacing(12)
    return layout


class ProductForm(QDialog):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, choices: Choices,
                 product: Product | None = None) -> None:
        super().__init__(parent)
        self.catalog, self.jobs, self.product = catalog, jobs, product
        self.saved: Product | None = None
        self.setWindowTitle("Edit product" if product else "New product")
        self.resize(620, 510)
        data = product.metadata if product else Metadata("")
        available = dict(choices)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(14)
        layout.addWidget(label(self.windowTitle(), "section"))
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        main = _form(self.tabs, "Overview")
        self.name = QLineEdit(data.name)
        self.name.setPlaceholderText("Product name")
        self.description = QPlainTextEdit(data.description)
        self.status = ChoiceBox()
        self.status.addItems([status.title() for status in STATUSES])
        self.status.setCurrentText(data.status.title())
        self.favorite = QCheckBox("Favorite")
        self.favorite.setChecked(data.favorite)
        self.category = ChoiceBox()
        self.category.setEditable(True)
        self.category.addItems(["", *available["category"]])
        self.category.setCurrentText(data.category)
        self.category.lineEdit().setPlaceholderText("Choose or type a category")
        main.addRow("&Name *", self.name)
        main.addRow("&Status", self.status)
        main.addRow("&Category", self.category)
        main.addRow("&Description", self.description)
        main.addRow("", self.favorite)

        groups = _form(self.tabs, "Organization")
        self.names: dict[str, Names] = {}
        for table, field in GROUPS.items():
            editor = Names(LABELS[table], available[table], getattr(data, field))
            self.names[field] = editor
            groups.addRow(LABELS[table], editor)
        groups.addRow(label('Type new names or reuse existing ones. Put names containing a comma '
                             'in double quotes.', "fine", wrap=True))
        extra = _form(self.tabs, "Source and notes")
        self.url = QLineEdit(data.source_url)
        self.author = QLineEdit(data.author)
        self.license = QLineEdit(data.license)
        self.notes = QPlainTextEdit(data.notes)
        for title, field in (("Source URL", self.url), ("Author", self.author),
                             ("License", self.license), ("Notes", self.notes)):
            extra.addRow(title, field)

        self.message = label("", "notice", wrap=True)
        layout.addWidget(self.message)
        self.message.hide()
        actions = QHBoxLayout()
        actions.addStretch()
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        self.submit = button("Save changes" if product else "Create product", "primary")
        self.submit.setDefault(True)
        self.submit.clicked.connect(self._save)
        actions.addWidget(self.submit)
        layout.addLayout(actions)
        self.initial = self._metadata()
        self.name.setFocus()

    def _metadata(self) -> Metadata:
        return Metadata(
            self.name.text(), description=self.description.toPlainText(), category=self.category.currentText(),
            status=self.status.currentText().lower(), favorite=self.favorite.isChecked(),
            source_url=self.url.text(), author=self.author.text(), license=self.license.text(),
            notes=self.notes.toPlainText(), **{k: field.names() for k, field in self.names.items()},
        )

    def _save(self) -> None:
        try:
            data = self._metadata().validated()
            pid = self.product.id if self.product else None
            self.saved = self.jobs.call(
                self, lambda: self.catalog.update(pid, data) if pid else self.catalog.create(data)
            )
        except CatalogError as exc:
            self.message.setText(str(exc))
            self.message.show()
            if "label" in str(exc) or "quotation" in str(exc):
                self.tabs.setCurrentIndex(1)
            else:
                self.tabs.setCurrentIndex(0)
                self.name.setFocus()
            return
        self.accept()

    def reject(self) -> None:
        try:
            changed = self.initial != self._metadata()
        except CatalogError:
            changed = True
        if changed and QMessageBox.question(
            self, "Discard changes?", "Discard the unsaved product changes?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Discard:
            return
        super().reject()


class FilterDialog(QDialog):
    def __init__(self, parent: QWidget, choices: Choices, query: Query) -> None:
        super().__init__(parent)
        self.setWindowTitle("Filter products")
        self.resize(550, 460)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)
        layout.addWidget(label("Filter products", "section"))
        layout.addWidget(label("Match any selection in each group and all selected groups.", "muted", wrap=True))
        visibility = QHBoxLayout()
        self.archive = ChoiceBox()
        self.archive.setAccessibleName("Archive visibility")
        self.archive.addItems(["Current products", "Archived only", "All products"])
        self.archive.setCurrentIndex(("live", "archived", "all").index(query.archive))
        visibility.addWidget(self.archive)
        visibility.addStretch()
        self.favorite = QCheckBox("Favorites only")
        self.favorite.setChecked(query.favorites)
        visibility.addWidget(self.favorite)
        layout.addLayout(visibility)
        row = QHBoxLayout()
        self.groups = QListWidget()
        self.groups.setAccessibleName("Filter group")
        self.groups.setFixedWidth(170)
        stack = QStackedWidget()
        row.addWidget(self.groups)
        row.addWidget(stack, 1)
        layout.addLayout(row, 1)
        self.lists: dict[str, QListWidget] = {}
        for group in FACETS:
            self.groups.addItem(LABELS[group])
            items = CheckList()
            self.lists[group] = items
            items.setAccessibleName(LABELS[group])
            stack.addWidget(items)
            for name in dict(choices)[group]:
                item = QListWidgetItem(name.title() if group == "status" else name, items)
                item.setData(Qt.ItemDataRole.UserRole, name)
                checked = name in dict(query.filters).get(group, ())
                item.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
            if not items.count():
                empty = QListWidgetItem("No values assigned yet", items)
                empty.setFlags(Qt.ItemFlag.NoItemFlags)
            items.itemChanged.connect(self._counts)
        self.groups.currentRowChanged.connect(stack.setCurrentIndex)
        self.groups.setCurrentRow(0)
        self._counts()
        actions = QHBoxLayout()
        clear = button("Clear filters")
        clear.clicked.connect(self._reset)
        actions.addWidget(clear)
        actions.addStretch()
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        actions.addWidget(cancel)
        apply = button("Apply filters", "primary")
        apply.clicked.connect(self.accept)
        actions.addWidget(apply)
        layout.addLayout(actions)

    def _counts(self) -> None:
        selected = dict(self.values())
        for i, group in enumerate(FACETS):
            count = len(selected.get(group, ()))
            self.groups.item(i).setText(LABELS[group] + (f"  ({count})" if count else ""))

    def _reset(self) -> None:
        self.archive.setCurrentIndex(0)
        self.favorite.setChecked(False)
        for items in self.lists.values():
            for i in range(items.count()):
                item = items.item(i)
                if item.checkState() == Qt.CheckState.Checked:
                    item.setCheckState(Qt.CheckState.Unchecked)

    def values(self) -> Choices:
        result = []
        for group, items in self.lists.items():
            names = tuple(items.item(i).data(Qt.ItemDataRole.UserRole) for i in range(items.count())
                          if items.item(i).checkState() == Qt.CheckState.Checked)
            if names:
                result.append((group, names))
        return tuple(result)

    def query(self, search: str) -> Query:
        return Query(search, self.values(), self.favorite.isChecked(),
                     ("live", "archived", "all")[self.archive.currentIndex()])
