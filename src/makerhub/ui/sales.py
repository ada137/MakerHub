"""Shared sales history for the workshop and product detail."""

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.sales import Receipt
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.sale_forms import PostingForm, ReceiptForm, ReturnForm, SaleForm
from makerhub.ui.widgets import ElidedLabel, button, label


class SalesPanel(QWidget):
    changed = Signal()

    def __init__(self, jobs: Jobs, catalog: Catalog | None = None) -> None:
        super().__init__()
        self.jobs, self.catalog = jobs, catalog
        self.product: Product | None = None
        self.items: tuple[Receipt, ...] = ()
        self.library = catalog is None
        body = QVBoxLayout(self)
        body.setContentsMargins(*((23, 22, 23, 16) if self.library else (14, 14, 14, 14)))
        body.setSpacing(12)
        top = QHBoxLayout()
        if self.library:
            top.addWidget(label("Sales", "title"), 1)
        else:
            top.addWidget(label("Sales containing this product", "section"), 1)
        self.new = button("+  New sale", "primary")
        self.new.clicked.connect(self._new)
        top.addWidget(self.new)
        body.addLayout(top)
        if self.library:
            scan = QHBoxLayout()
            self.code = QLineEdit()
            self.code.setAccessibleName("Product lookup")
            self.code.setPlaceholderText("Scan a label or paste a UUID or MH number")
            self.code.returnPressed.connect(self._lookup)
            self.find = button("Open product…")
            self.find.clicked.connect(self._lookup)
            scan.addWidget(self.code, 1)
            scan.addWidget(self.find)
            body.addLayout(scan)
        self.hint = label("", "muted", wrap=True)
        body.addWidget(self.hint)
        self.rows = table(("Products", "Date", "State", "Net sales", "Est. margin"), "Sales history")
        for col, width in enumerate((119, 124, 125, 125), 1):
            self.rows.setColumnWidth(col, width)
        self.rows.cellActivated.connect(lambda *_: self._view())
        self.rows.itemSelectionChanged.connect(self._selection)
        body.addWidget(self.rows, 1)
        self.info = ElidedLabel("muted")
        body.addWidget(self.info)
        self.error = label("", "notice", wrap=True)
        body.addWidget(self.error)
        bottom = QHBoxLayout()
        self.reverse = button("Reverse sale…")
        self.partial = button("Return items…")
        self.view = button("View sale…", "primary")
        self.reverse.clicked.connect(lambda: self._return(True))
        self.partial.clicked.connect(lambda: self._return(False))
        self.view.clicked.connect(self._view)
        bottom.addWidget(self.reverse)
        bottom.addStretch()
        bottom.addWidget(self.partial)
        bottom.addWidget(self.view)
        body.addLayout(bottom)
        self._selection()

    def start(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self._load()
        self.code.setFocus()

    def display(self, product: Product) -> None:
        self.product = product
        self._load()

    def detach(self) -> None:
        self.catalog = None
        self.items = ()
        self.rows.setRowCount(0)
        self.code.clear()
        self._selection()

    @property
    def current(self) -> Receipt | None:
        n = self.rows.currentRow()
        return self.items[n] if 0 <= n < len(self.items) else None

    def _fail(self, error: CatalogError) -> None:
        self.error.setText(str(error))
        self.error.show()

    def _load(self, selected: str = "") -> None:
        self.error.hide()
        if not selected and self.current:
            selected = self.current.id
        sales = self.catalog.sales
        pid = self.product.id if self.product else None
        self.new.setEnabled(not self.product or self.product.archived_at is None)
        try:
            self.items = self.jobs.call(self, lambda: sales.history(pid))
        except CatalogError as exc:
            self.items = ()
            self._fail(exc)
        self.hint.setText("Amounts cover each entire sale, less returns. Missing costs leave margin unknown."
                          if self.items else "No sales yet. New sales deduct stock only after confirmation.")
        self.rows.blockSignals(True)
        self.rows.setRowCount(len(self.items))
        index = 0
        for n, receipt in enumerate(self.items):
            if receipt.id == selected:
                index = n
            names = ", ".join(item.name for item in receipt.items)
            net, money = receipt.net, receipt.currency.display
            row_values(self.rows, n, (names, receipt.sale.day.isoformat(), receipt.state,
                                      money(net.revenue), money(net.margin)))
        if self.items:
            self.rows.selectRow(index)
        self.rows.blockSignals(False)
        self._selection()

    def _selection(self) -> None:
        item = self.current
        self.view.setEnabled(item is not None)
        self.partial.setEnabled(bool(item and any(item.remaining)))
        self.reverse.setEnabled(self.partial.isEnabled())
        self.info.display("    ·    ".join(filter(None, (f"Sale {item.id[:8]}", item.sale.reference,
                          item.sale.note))) if item else "")

    def _lookup(self) -> None:
        from makerhub.ui.detail import Detail

        text = self.code.text()
        catalog = self.catalog
        self.error.hide()
        try:
            product = self.jobs.call(self, lambda: catalog.lookup(text))
            dialog = Detail(self, catalog, self.jobs, product)
            dialog.exec()
            if dialog.changed:
                self._load()
                self.changed.emit()
            dialog.deleteLater()
            self.code.clear()
        except CatalogError as exc:
            self._fail(exc)
            self.code.selectAll()
        self.code.setFocus()

    def _run(self, form: PostingForm) -> None:
        if form.exec() and form.saved:
            self._load(form.saved.id)
            self.changed.emit()
        form.deleteLater()

    def _new(self) -> None:
        try:
            unit, _ = self.jobs.call(self, self.catalog.workshop.currency)
            dialog = SaleForm(self, self.catalog, self.jobs, unit)
            if self.product:
                product = self.product
                QTimer.singleShot(0, dialog, lambda: dialog.line(product) if dialog.isVisible() else None)
            self._run(dialog)
        except CatalogError as exc:
            self._fail(exc)

    def _view(self) -> None:
        if item := self.current:
            dialog = ReceiptForm(self, item)
            dialog.exec()
            dialog.deleteLater()

    def _return(self, full: bool) -> None:
        if item := self.current:
            self._run(ReturnForm(self, self.catalog, self.jobs, item, full=full))
