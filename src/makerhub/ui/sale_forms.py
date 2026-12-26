"""Sale basket, linked partial returns and a shared confirmation before posting."""

from dataclasses import dataclass
from uuid import uuid4

from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QWidget,
)

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.costing import Costs, Currency, parse
from makerhub.domain.inventory import Stock
from makerhub.domain.sales import Receipt, Return, ReturnLine, Review, Sale, SaleLine, Totals
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import Form, TargetProduct, options, row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.resource_forms import Editor, choose, date_field, decimal, edit
from makerhub.ui.widgets import button, label


def _amounts(unit: Currency, totals: Totals) -> str:
    return (f"Revenue {unit.display(totals.revenue)}    ·    Cost {unit.display(totals.cost)}"
            f"    ·    Est. margin {unit.display(totals.margin)}")


def _header(request: Sale | Return) -> str:
    return "    ·    ".join(filter(None, (request.day.isoformat(), request.reference, request.note)))


def summary(receipt: Receipt, review: Review | None = None) -> str:
    unit, money = receipt.currency, receipt.currency.display
    lines = [f"Sale {receipt.id[:8]}    ·    {_header(receipt.sale)}"]
    if review and review.refund:
        credit = review.refund
        lines.extend(("\nRETURN    ·    " + _header(credit.request),
                      f"Refund {money(credit.totals.revenue)}    ·    Cost reversed {money(credit.totals.cost)}"))
        for part, refund in zip(credit.request.lines, credit.amounts, strict=True):
            sold = receipt.items[part.number-1]
            lines.append(f"{part.number}. {sold.name}    ·    {part.quantity:,} to {sold.place}    ·    {money(refund)}")
        lines.extend(("\nAFTER RETURN", _amounts(unit, receipt.with_refund(credit).net)))
    else:
        lines.extend(("", _amounts(unit, receipt.original)))
        if receipt.original.cost is None:
            lines.append("Unknown unit cost on one or more lines. Estimated margin is unavailable.")
        remaining = receipt.remaining
        for n, item in enumerate(receipt.items, 1):
            line = item.line
            lines.append(f"\n{n}. {item.name}    ·    {item.display_id}    ·    {item.place}")
            lines.append(f"{line.quantity:,} × {money(line.unit_price)}    ·    Discount {money(line.discount)}"
                         f"    ·    Revenue {money(line.revenue)}")
            if item.unit_cost is None:
                lines.append("Unit cost unknown at sale")
            else:
                margin = line.revenue - item.unit_cost * line.quantity
                lines.append(f"Unit cost {money(item.unit_cost)} ({item.source})    ·    Est. margin {money(margin)}")
            if receipt.returns:
                lines.append(f"Remaining to return {remaining[n-1]:,}")
        for credit in receipt.returns:
            lines.append(f"\nRETURN {credit.request.operation[:8]}    ·    {_header(credit.request)}")
            for part, refund in zip(credit.request.lines, credit.amounts, strict=True):
                lines.append(f"Line {part.number}    ·    {part.quantity:,} returned    ·    {money(refund)}")
            lines.append(f"Refund {money(credit.totals.revenue)}    ·    Cost reversed {money(credit.totals.cost)}")
        if receipt.returns:
            lines.extend(("\nAFTER RETURNS", _amounts(unit, receipt.net)))
    if review:
        lines.append("\nSTOCK AFTER POSTING")
        lines.extend(f"{c.name}    ·    {c.place}    {c.before:,} → {c.after:,}" for c in review.changes)
    return "\n".join(lines)


class ReceiptForm(Form):
    def __init__(self, parent: QWidget, receipt: Receipt, review: Review | None = None) -> None:
        returning = review and review.refund
        title = "Confirm return" if returning else "Confirm sale" if review else "Sale record"
        super().__init__(parent, title, 725, 515)
        self.text = QPlainTextEdit(summary(receipt, review))
        self.text.setReadOnly(True)
        self.text.setAccessibleName(title)
        self.body.addWidget(self.text, 1)
        if review:
            self.body.addWidget(label("This changes local records and stock. No payment or refund is sent.",
                                      "muted", wrap=True))
            self.buttons("Record return" if returning else "Record sale")
        else:
            self.submit = button("Close")
            self.submit.clicked.connect(self.accept)
            self.body.addWidget(self.submit)


class PostingForm(Form):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, title: str) -> None:
        super().__init__(parent, title, 805, min(580, parent.screen().availableGeometry().height()-60))
        self.catalog, self.jobs = catalog, jobs
        self.saved: Receipt | None = None
        self.token = uuid4().hex
        header = QHBoxLayout()
        self.day, self.reference, self.note = date_field(), QLineEdit(), QLineEdit()
        for caption, widget in (("Business date", self.day), ("Reference", self.reference), ("Note", self.note)):
            widget.setAccessibleName(caption)
            header.addWidget(label(caption))
            header.addWidget(widget)
        self.body.addLayout(header)

    def value(self) -> Sale | Return:
        raise NotImplementedError

    def accept(self) -> None:
        try:
            request = self.value()
            sales = self.catalog.sales
            review = self.jobs.call(self, lambda: sales.preview(request))
            confirm = ReceiptForm(self, review.receipt, review)
            try:
                if not confirm.exec():
                    return
            finally:
                confirm.deleteLater()
            self.saved = self.jobs.call(self, lambda: sales.post(request, expected=review))
        except CatalogError as exc:
            QMessageBox.warning(self, "Check transaction", str(exc))
            return
        super().accept()


@dataclass(frozen=True)
class BasketItem:
    product: Product
    place: str
    line: SaleLine


class LineForm(Editor):
    def __init__(self, parent: QWidget, product: Product, stock: Stock, costs: Costs,
                 previous: SaleLine | None) -> None:
        super().__init__(parent, "Edit sale line" if previous else "Add sale line", 500, 395)
        self.product, self.stock, self.unit = product, stock, costs.currency
        self.body.addWidget(label(f"{product.display_id}    ·    {product.metadata.name}", "muted", wrap=True))
        self.place = options({p.id: p.name for p in stock.locations}, "Stock location")
        choose(self.place, previous.location if previous else stock.default)
        self.qty = QLineEdit(str(previous.quantity) if previous else "1")
        self.price = decimal(previous.unit_price if previous else costs.sale, self.unit.digits)
        self.price.setPlaceholderText("Required")
        self.discount = decimal(previous.discount if previous else 0, self.unit.digits)
        self.discount.setPlaceholderText("0")
        fields = QFormLayout()
        fields.addRow("&Location", self.place)
        fields.addRow("&Quantity", self.qty)
        fields.addRow(f"Unit &price ({self.unit.code})", self.price)
        fields.addRow(f"Line &discount ({self.unit.code})", self.discount)
        self.body.addLayout(fields)
        self.hint = label("", "muted", wrap=True)
        self.body.addWidget(self.hint)
        self.buttons("Apply" if previous else "Add to sale")
        self.place.currentIndexChanged.connect(self._preview)
        for field in (self.qty, self.price, self.discount):
            field.textChanged.connect(self._preview)
        self._preview()

    def value(self) -> BasketItem:
        price = parse(self.price.text(), self.unit.digits, "unit price")
        if price is None:
            raise CatalogError("Enter a unit price. Use zero for a free item.")
        line = SaleLine(self.product.id, self.place.currentData(), parse(self.qty.text(), 0, "quantity") or 0,
                        price, parse(self.discount.text(), self.unit.digits, "line discount") or 0)
        line.validate()
        return BasketItem(self.product, self.place.currentText(), line)

    def _preview(self) -> None:
        available = self.stock.locations[self.place.currentIndex()].balance
        try:
            amount = self.value().line.revenue
            info = f"Line total {self.unit.display(amount)}"
        except CatalogError as exc:
            info = str(exc)
        self.hint.setText(f"Available here {available:,}    ·    {info}")


class SaleForm(PostingForm):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, unit: Currency) -> None:
        super().__init__(parent, catalog, jobs, "New sale")
        self.unit = unit
        self.items: list[BasketItem] = []
        bar = QHBoxLayout()
        self.code = QLineEdit()
        self.code.setPlaceholderText("Scan a label or paste a product ID")
        self.code.setAccessibleName("Product code to add")
        self.code.returnPressed.connect(self._scan)
        self.scan = button("Add by ID…")
        self.scan.clicked.connect(self._scan)
        self.add = button("Choose product…")
        self.add.clicked.connect(self._pick)
        bar.addWidget(self.code, 1)
        bar.addWidget(self.scan)
        bar.addWidget(self.add)
        self.body.addLayout(bar)
        self.rows = table(("Product", "Location", "Quantity", "Unit price", "Discount", "Line total"), "Sale lines")
        for col, width in enumerate((116, 87, 105, 105, 111), 1):
            self.rows.setColumnWidth(col, width)
        self.rows.cellActivated.connect(lambda *_: self._edit())
        self.body.addWidget(self.rows, 1)
        self.total = label("", "section")
        self.modify, self.remove = button("Edit line…"), button("Remove")
        self.modify.clicked.connect(self._edit)
        self.remove.clicked.connect(self._remove)
        actions = QHBoxLayout()
        actions.addWidget(self.modify)
        actions.addWidget(self.remove)
        actions.addStretch()
        actions.addWidget(self.total)
        self.body.addLayout(actions)
        self.body.addWidget(label("Discount is a fixed amount for the whole line. Review costs and stock before saving.",
                                  "muted", wrap=True))
        self.buttons("Review sale")
        self._fill()
        self.code.setFocus()

    def _fill(self, row: int = 0) -> None:
        self.rows.setRowCount(len(self.items))
        money = self.unit.display
        for i, item in enumerate(self.items):
            line = item.line
            row_values(self.rows, i, (item.product.metadata.name, item.place, str(line.quantity),
                                      money(line.unit_price), money(line.discount), money(line.revenue)))
        self.total.setText("Total    " + money(sum(i.line.revenue for i in self.items)))
        for b in (self.modify, self.remove, self.submit):
            b.setEnabled(bool(self.items))
        if self.items:
            self.rows.selectRow(min(row, len(self.items)-1))

    def _scan(self) -> None:
        code = self.code.text()
        try:
            self.line(self.jobs.call(self, lambda: self.catalog.lookup(code)))
            self.code.clear()
        except CatalogError as exc:
            QMessageBox.warning(self, "Check product code", str(exc))
            self.code.selectAll()
        self.code.setFocus()

    def _pick(self) -> None:
        picker = TargetProduct(self, self.catalog, self.jobs, None, "Choose product for sale")
        if picker.exec() and picker.selected:
            self.line(picker.selected)
        picker.deleteLater()

    def _edit(self) -> None:
        n = self.rows.currentRow()
        if n >= 0:
            self.line(self.items[n].product, n)

    def _remove(self) -> None:
        n = self.rows.currentRow()
        if n >= 0:
            self.items.pop(n)
            self._fill(n)

    def line(self, product: Product, index: int | None = None) -> None:
        if product.archived_at is not None:
            QMessageBox.warning(self, "Archived product", "Restore the product before selling it.")
            return
        shop, pid = self.catalog.workshop, product.id
        try:
            stock, costs = self.jobs.call(self, lambda: (shop.stock(pid), shop.costs(pid)))
            previous = self.items[index].line if index is not None else None
            dialog = LineForm(self, product, stock, costs, previous)
            if value := edit(dialog, dialog.value):
                if index is None:
                    self.items.append(value)
                    index = len(self.items)-1
                else:
                    self.items[index] = value
                self._fill(index)
        except CatalogError as exc:
            QMessageBox.warning(self, "Check product", str(exc))

    def value(self) -> Sale:
        return Sale(tuple(i.line for i in self.items), self.day.date().toPython(),
                    self.reference.text(), self.note.text(), self.token)


class ReturnForm(PostingForm):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, receipt: Receipt, *, full: bool) -> None:
        super().__init__(parent, catalog, jobs, "Reverse remaining sale" if full else "Return items")
        self.receipt = receipt
        hint = "Return all remaining pieces." if full else "Enter the pieces to return on each line."
        self.body.addWidget(label(f"Sale {receipt.id[:8]}    ·    {hint} Stock returns to the original locations.",
                                  "muted", wrap=True))
        self.rows = table(("Product", "Location", "Sold", "Remaining", "Return", "Refund"), "Return quantities")
        self.rows.setColumnWidth(5, 125)
        self.rows.verticalHeader().setDefaultSectionSize(46)
        self.rows.setRowCount(len(receipt.items))
        self.body.addWidget(self.rows, 1)
        self.quantities = []
        for n, (item, left) in enumerate(zip(receipt.items, receipt.remaining, strict=True)):
            row_values(self.rows, n, (item.name, item.place, str(item.line.quantity), str(left), "", ""))
            amount = QLineEdit(str(left) if full else "0")
            amount.setAccessibleName(f"Return quantity for line {n+1}, {item.name}")
            amount.setReadOnly(full or not left)
            amount.textChanged.connect(self._preview)
            self.rows.setCellWidget(n, 4, amount)
            self.quantities.append(amount)
        self.total = label("", "section", wrap=True)
        self.body.addWidget(self.total)
        self.buttons("Review return")
        self._preview()

    def value(self) -> Return:
        lines = tuple(ReturnLine(n, q) for n, field in enumerate(self.quantities, 1)
                      if (q := parse(field.text(), 0, "return quantity")))
        return Return(self.receipt.id, lines, self.day.date().toPython(),
                      self.reference.text(), self.note.text(), self.token)

    def _preview(self) -> None:
        money = self.receipt.currency.display
        for n in range(len(self.quantities)):
            self.rows.item(n, 5).setText("—")
        try:
            credit = self.receipt.refund(self.value())
        except CatalogError as exc:
            self.total.setText(str(exc))
            self.submit.setEnabled(False)
            return
        for part, amount in zip(credit.request.lines, credit.amounts, strict=True):
            self.rows.item(part.number-1, 5).setText(money(amount))
        self.total.setText(f"Refund    {money(credit.totals.revenue)}")
        self.submit.setEnabled(True)
