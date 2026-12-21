"""Inventory view over the same paged, filtered product query as Library."""

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QFormLayout, QHBoxLayout, QLineEdit, QSpinBox, QVBoxLayout, QWidget

from makerhub.domain.catalog import CatalogError, Cursor, Product, Query, View
from makerhub.domain.costing import Currency
from makerhub.domain.inventory import STOCK_FILTERS
from makerhub.services.catalog import Catalog
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import Form, row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ChoiceBox, button, label


class CurrencyDialog(Form):
    def __init__(self, parent: QWidget, unit: Currency) -> None:
        super().__init__(parent, "Library currency", 440, 290)
        self.code = QLineEdit(unit.code)
        self.code.setMaxLength(3)
        self.digits = QSpinBox()
        self.digits.setRange(0, 4)
        self.digits.setValue(unit.digits)
        fields = QFormLayout()
        fields.addRow("&Currency code", self.code)
        fields.addRow("&Decimal places", self.digits)
        self.body.addLayout(fields)
        self.body.addWidget(label("Use a three-letter code. The currency and precision lock with the first "
                                  "monetary entry, including zero.", "muted", wrap=True))
        self.buttons("Set currency")
        self.code.textChanged.connect(self._validate)

    def _validate(self) -> None:
        code = self.code.text().strip()
        self.submit.setEnabled(len(code) == 3 and code.isascii() and code.isalpha())

    def value(self) -> Currency:
        return Currency(self.code.text().upper(), self.digits.value())


class Inventory(QWidget):
    changed = Signal()

    def __init__(self, jobs: Jobs) -> None:
        super().__init__()
        self.jobs = jobs
        self.catalog: Catalog | None = None
        self.rows: tuple[Product, ...] = ()
        self.history: list[Cursor | None] = [None]
        self.cursor: Cursor | None = None
        body = QVBoxLayout(self)
        body.setContentsMargins(23, 22, 23, 18)
        body.setSpacing(12)
        body.addWidget(label("Inventory", "title"))
        body.addWidget(label("Finished products across all locations. Select a product to record a movement.",
                             "muted", wrap=True))
        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setAccessibleName("Find inventory")
        self.search.setPlaceholderText("Search products, tags or IDs")
        self.search.setClearButtonEnabled(True)
        self.filter = ChoiceBox()
        self.filter.setAccessibleName("Stock filter")
        self.filter.setMinimumWidth(155)
        self.filter.addItems(["All stock", *STOCK_FILTERS])
        top.addWidget(self.search, 1)
        top.addWidget(self.filter)
        body.addLayout(top)
        self.summary = label("", "fine")
        body.addWidget(self.summary)
        self.table = table(("Product", "ID", "On hand", "Reorder at", "Unit cost"), "Finished inventory")
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(4, 125)
        body.addWidget(self.table, 1)
        foot = QHBoxLayout()
        self.open = button("Manage stock…", "primary")
        self.prev, self.next = button("Previous"), button("Next")
        foot.addWidget(self.open)
        foot.addStretch()
        foot.addWidget(self.prev)
        foot.addWidget(self.next)
        body.addLayout(foot)
        self.timer = QTimer(self, interval=180, singleShot=True)
        self.timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.timer.start())
        self.search.returnPressed.connect(self.refresh)
        self.filter.currentIndexChanged.connect(lambda: self.refresh())
        self.open.clicked.connect(self._open)
        self.table.itemActivated.connect(lambda _: self._open())
        self.next.clicked.connect(self._next)
        self.prev.clicked.connect(self._prev)

    def start(self, catalog: Catalog) -> None:
        if self.catalog is not catalog:
            self.catalog = None
            self.search.clear()
            self.filter.setCurrentIndex(0)
            self.catalog = catalog
        self.refresh()
        self.search.setFocus()

    def detach(self) -> None:
        self.catalog = None
        self.timer.stop()
        self.rows = ()
        self.table.setRowCount(0)

    def refresh(self, reset: bool = True) -> None:
        self.timer.stop()
        if not self.catalog:
            return
        if reset:
            self.history = [None]
        filters = (("stock", (self.filter.currentText(),)),) if self.filter.currentIndex() else ()
        catalog, query, after = self.catalog, Query(self.search.text(), filters), self.history[-1]
        try:
            page = self.jobs.call(self, lambda: catalog.browse(query, View(sort="stock"), after))
        except CatalogError as exc:
            self.summary.setText(str(exc))
            self.rows = ()
            self.table.setRowCount(0)
            self.open.setEnabled(False)
            return
        if not page.rows and after:
            self._prev()
            return
        self.summary.setText(f"{page.count:,} products    ·    Lowest stock first" if page.count
                             else "No matching products. Try another filter or add a product in Library.")
        self.rows, self.cursor = page.rows, page.next_cursor
        self.next.setVisible(bool(self.cursor))
        self.prev.setVisible(len(self.history) > 1)
        self.table.setRowCount(len(self.rows))
        for i, p in enumerate(self.rows):
            row_values(self.table, i, (p.metadata.name, p.display_id,
                                       f"{p.stock:,}" + (" · Low" if p.low_stock else ""),
                                       str(p.threshold) if p.threshold is not None else "—",
                                       Currency(p.currency, p.digits).display(p.cost)))
        if self.rows:
            self.table.selectRow(0)
        self.open.setEnabled(bool(self.rows))

    def _next(self) -> None:
        if self.cursor:
            self.history.append(self.cursor)
            self.refresh(False)

    def _prev(self) -> None:
        if len(self.history) > 1:
            self.history.pop()
            self.refresh(False)

    def _open(self) -> None:
        i = self.table.currentRow()
        if self.catalog and 0 <= i < len(self.rows):
            try:
                dialog = Detail(self, self.catalog, self.jobs, self.rows[i])
                dialog.tabs.setCurrentWidget(dialog.stock)
                dialog.exec()
                if dialog.changed:
                    self.refresh(False)
                    self.changed.emit()
                dialog.deleteLater()
            except CatalogError as exc:
                self.summary.setText(str(exc))
