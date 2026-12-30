"""Inventory actions always show the affected location and the resulting balance."""

from datetime import datetime
from uuid import uuid4

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (
    QDateEdit, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.costing import parse
from makerhub.domain.inventory import Entry, Movement, OUTGOING, REASONS, Stock, check_balance
from makerhub.services.workshop import Workshop
from makerhub.ui.file_dialogs import Form, options, row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ChoiceBox, ElidedLabel, button, label


class MovementDialog(Form):
    def __init__(self, parent: QWidget, pid: str, stock: Stock, selected: str, *, removal: str = "") -> None:
        super().__init__(parent, removal or "Record movement", 515, 460)
        self.removal = removal
        self.pid, self.stock, self.operation = pid, stock, uuid4().hex
        fields = QFormLayout()
        self.body.addLayout(fields)
        self.place = options({p.id: p.name for p in stock.locations}, "Stock location")
        self.place.setCurrentIndex(self.place.findData(selected or stock.default))
        self.reason = options({k: k.title() for k in REASONS}, "Movement reason")
        self.amount = QLineEdit()
        self.amount.setPlaceholderText("Whole units")
        self.direction = options({"add": "Add", "remove": "Remove"}, "Adjustment direction")
        qty = QHBoxLayout()
        qty.addWidget(self.amount)
        qty.addWidget(self.direction)
        self.day = QDateEdit(QDate.currentDate())
        self.day.setCalendarPopup(True)
        self.day.setDisplayFormat("yyyy-MM-dd")
        self.reference, self.note = QLineEdit(), QLineEdit()
        fields.addRow("&Location", self.place)
        fields.addRow("&Reason", self.reason)
        quantity_label = label("&Quantity")
        quantity_label.setBuddy(self.amount)
        fields.addRow(quantity_label, qty)
        self.amount.setAccessibleName("Quantity")
        fields.addRow("&Date", self.day)
        fields.addRow("Re&ference", self.reference)
        fields.addRow("&Note", self.note)
        self.preview = label("", "section", wrap=True)
        self.body.addWidget(self.preview)
        self.info = label("", "muted", wrap=True)
        self.body.addWidget(self.info)
        self.buttons("Remove from stock" if removal else "Record movement")
        if removal:
            reason = {"Remove from stock": "adjustment", "Personal use": "use",
                      "Gift": "gift", "Prototype / testing": "use"}[removal]
            self.reason.setCurrentIndex(self.reason.findData(reason))
            self.reason.setEnabled(False)
            self.direction.setCurrentIndex(self.direction.findData("remove"))
        for box in (self.place, self.reason, self.direction):
            box.currentIndexChanged.connect(self._update)
        self.amount.textChanged.connect(self._update)
        self.note.textChanged.connect(self._update)
        self._update()

    def movement(self) -> Movement:
        reason = self.reason.currentData()
        qty = parse(self.amount.text(), 0, "quantity") or 0
        if reason in OUTGOING or (reason == "adjustment" and self.direction.currentData() == "remove"):
            qty = -qty
        note = self.note.text().strip()
        if self.removal and reason != "adjustment":
            note = f"{self.removal} · {note}" if note else self.removal
        return Movement(self.pid, self.place.currentData(), reason, qty, self.day.date().toPython(),
                        note, self.reference.text().strip(), operation=self.operation)

    def _update(self) -> None:
        reason = self.reason.currentData()
        self.direction.setVisible(reason == "adjustment" and not self.removal)
        self.note.setPlaceholderText("Required reason" if reason == "adjustment" else "Optional")
        place = self.stock.locations[self.place.currentIndex()]
        self.submit.setEnabled(False)
        self.preview.setText(f"{place.balance:,} on hand here")
        try:
            if reason == "opening" and any(e.movement.location == place.id for e in self.stock.entries):
                raise CatalogError("Opening must be first. Choose another reason.")
            if not self.amount.text().strip():
                self.info.setText("Enter the number of units for this movement.")
                return
            move = self.movement()
            balance = check_balance(place.balance, move.delta)
            check_balance(self.stock.total, move.delta)
            self.preview.setText(f"{place.balance:,}  →  {balance:,} units here")
            move.validate()
            self.submit.setEnabled(True)
            self.info.setText("Stock only. Use Sales to record revenue or a linked return."
                              if reason in ("sale", "return")
                              else "A saved movement stays in history. Reverse it to correct a mistake.")
        except CatalogError as exc:
            self.info.setText(str(exc))


class StockPanel(QWidget):
    changed = Signal()

    def __init__(self, workshop: Workshop, jobs: Jobs) -> None:
        super().__init__()
        self.workshop, self.jobs = workshop, jobs
        self.rows: list[Entry] = []
        body = QVBoxLayout(self)
        body.setContentsMargins(16, 16, 16, 16)
        body.setSpacing(10)
        head = QHBoxLayout()
        self.total = label("", "section")
        head.addWidget(self.total, 1)
        self.settings = button("Stock settings…")
        self.record = button("Record movement…", "primary")
        head.addWidget(self.settings)
        head.addWidget(self.record)
        body.addLayout(head)
        bar = QHBoxLayout()
        self.scope = ChoiceBox()
        self.scope.setAccessibleName("Balance by location")
        self.scope.setMinimumWidth(210)
        bar.addWidget(self.scope)
        bar.addWidget(label("Running balance in posting order • newest first", "fine", wrap=True), 1)
        body.addLayout(bar)
        self.table = table(("Location", "Date", "Reason", "Change", "Balance"), "Stock movements")
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 160)
        body.addWidget(self.table, 1)
        self.info = ElidedLabel("muted")
        body.addWidget(self.info)
        bottom = QHBoxLayout()
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        bottom.addWidget(self.error, 1)
        bottom.addStretch()
        self.reverse = button("Reverse…")
        bottom.addWidget(self.reverse)
        body.addLayout(bottom)
        self.scope.currentIndexChanged.connect(self._rows)
        self.table.itemSelectionChanged.connect(self._selected)
        self.record.clicked.connect(self._record)
        self.settings.clicked.connect(self._settings)
        self.reverse.clicked.connect(self._reverse)

    def display(self, product: Product) -> None:
        prior = self.scope.currentData() if getattr(self, "pid", None) == product.id else ""
        self.pid = product.id
        self.error.hide()
        self.stock = self.jobs.call(self, lambda: self.workshop.stock(self.pid))
        stock = self.stock
        self.record.setEnabled(product.archived_at is None)
        self.settings.setEnabled(product.archived_at is None)
        threshold = f"    ·    Reorder at {stock.threshold}" if stock.threshold is not None else ""
        self.total.setText(f"{stock.total:,} on hand{threshold}" + ("    ·    Low" if stock.low else ""))
        self.scope.blockSignals(True)
        self.scope.clear()
        self.scope.addItem("All locations", "")
        for p in stock.locations:
            self.scope.addItem(f"{p.name}   ·   {p.balance:,}", p.id)
        self.scope.setCurrentIndex(max(0, self.scope.findData(prior)))
        self.scope.blockSignals(False)
        self._rows()

    def _rows(self) -> None:
        lid = self.scope.currentData()
        selected = [e for e in self.stock.entries if not lid or e.movement.location == lid]
        self.rows = selected[::-1]
        self.table.blockSignals(True)
        self.table.setRowCount(len(selected))
        value = 0
        for i, entry in enumerate(selected):
            m = entry.movement
            value += m.delta
            reason = m.reason.title() + (" · reversed" if entry.reversed else "")
            row_values(self.table, len(selected) - i - 1, (entry.location_name, m.day.isoformat(),
                                                         reason, f"{m.delta:+,}", f"{value:,}"))
        self.table.blockSignals(False)
        if selected:
            self.table.selectRow(0)
        self._selected()

    def _selected(self) -> None:
        row = self.table.currentRow()
        entry = self.rows[row] if 0 <= row < len(self.rows) else None
        self.reverse.setEnabled(bool(entry and not entry.production and not entry.sale
                                     and not entry.reversed and not entry.movement.reversal_of))
        if not entry:
            self.info.display("No movements yet. Record an opening balance or production.")
            return
        day = datetime.fromtimestamp(entry.posted / 1_000_000).strftime("%d %b %Y, %H:%M")
        m = entry.movement
        self.info.display("    ·    ".join(filter(None, (f"Posted {day}", m.reference, m.note,
                                                         "Reverse in Production" if entry.production else
                                                         "Linked transaction in Sales" if entry.sale else ""))))

    def _fail(self, error: CatalogError) -> None:
        self.error.setText(str(error))
        self.error.show()

    def _post(self, move: Movement) -> None:
        try:
            self.jobs.call(self, lambda: self.workshop.post(move))
            self.scope.setCurrentIndex(0)
            self.changed.emit()
        except CatalogError as exc:
            self._fail(exc)

    def _record(self) -> None:
        dialog = MovementDialog(self, self.pid, self.stock, self.scope.currentData())
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self._post(dialog.movement())
        dialog.deleteLater()

    def _reverse(self) -> None:
        entry = self.rows[self.table.currentRow()]
        try:
            move = entry.correction()
            current = next((p.balance for p in self.stock.locations if p.id == move.location), None)
            if current is None:
                raise CatalogError("Restore this archived location before reversing.")
            after = check_balance(current, move.delta)
            if QMessageBox.question(
                self, "Reverse movement?",
                f"Post {move.delta:+,} at {entry.location_name}? The location will have {after:,} units. "
                "The original will remain in history.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
            ) == QMessageBox.StandardButton.Yes:
                self._post(move)
        except CatalogError as exc:
            self._fail(exc)

    def _settings(self) -> None:
        form = Form(self, "Stock settings", 490, 290)
        fields = QFormLayout()
        form.body.addLayout(fields)
        place = options({p.id: p.name for p in self.stock.locations}, "Default location")
        place.setEditable(True)
        place.setCurrentIndex(place.findData(self.stock.default))
        threshold = QLineEdit("" if self.stock.threshold is None else str(self.stock.threshold))
        threshold.setPlaceholderText("Blank disables the alert")
        fields.addRow("&Default location", place)
        fields.addRow("&Reorder at", threshold)
        form.body.addWidget(label("Choose a location or type a new one. The threshold covers all locations.",
                                  "muted", wrap=True))
        form.buttons("Save changes")
        if form.exec() == QDialog.DialogCode.Accepted:
            try:
                limit = parse(threshold.text(), 0, "threshold")
                name = place.currentText()
                self.jobs.call(self, lambda: self.workshop.configure(self.pid, name, limit, by_name=True))
                self.changed.emit()
            except CatalogError as exc:
                self._fail(exc)
        form.deleteLater()
