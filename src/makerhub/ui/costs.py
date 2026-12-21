"""Batch input editor with explicit incomplete estimates and an independent price."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QTabWidget, QTableWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.costing import (
    UNITS, Batch, Costs, Currency, Machine, Material, estimate, number, parse,
)
from makerhub.services.workshop import Workshop
from makerhub.ui.file_dialogs import Form, options, row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import button, label


def _amount(value: int | None, digits: int = 6) -> QLineEdit:
    field = QLineEdit(number(value, digits, trim=True))
    field.setPlaceholderText("Unknown")
    return field


def _rate(value: int | None) -> str:
    return number(value, 6, trim=True) or "Unknown"


def _lines(batch: Batch | None) -> list[tuple[str, ...]]:
    if batch is None:
        return []
    rows = []
    for item in batch.materials:
        unit = next(k for k, v in UNITS.items() if v == (UNITS[item.price_unit][0], 1))
        rows.append((item.label, f"{_rate(item.quantity)} {unit}", f"{_rate(item.rate)} / {item.price_unit}", "—"))
    for machine in batch.machines:
        energy = ("Included" if machine.includes_energy
                  else f"{number(machine.watts, 0) or '?'} W · {_rate(machine.kwh_rate)} / kWh")
        rows.append((machine.label, f"{machine.seconds // 60} min {machine.seconds % 60} s",
                     f"{_rate(machine.hourly)} / h", energy))
    return rows


def _table() -> QTableWidget:
    grid = table(("Input", "Amount", "Rate", "Energy"), "Material and machine inputs")
    for col, width in enumerate((125, 135, 178), 1):
        grid.setColumnWidth(col, width)
    return grid


class LineEditor(Form):
    def __init__(self, parent: QWidget, unit: Currency, line: Material | Machine) -> None:
        material = isinstance(line, Material)
        super().__init__(parent, ("Material" if material else "Machine") + f" · {unit.code}", 460, 365)
        self.currency = unit
        self.line = line
        fields = QFormLayout()
        self.body.addLayout(fields)
        self.name = QLineEdit(line.label)
        fields.addRow("&Name", self.name)
        if isinstance(line, Material):
            units = {k: k for k in UNITS}
            self.quantity = _amount(line.quantity or None)
            self.unit = options(units, "Amount unit")
            self.unit.setCurrentText(next(k for k, v in UNITS.items() if v == (UNITS[line.price_unit][0], 1)))
            self.quote = options(units, "Price unit")
            self.quote.setCurrentText(line.price_unit)
            self.price = _amount(line.rate)
            fields.addRow("&Quantity", self.quantity)
            fields.addRow("Amount &unit", self.unit)
            fields.addRow("&Price", self.price)
            fields.addRow("Price &per", self.quote)
        else:
            self.minutes = QLineEdit(str(line.seconds // 60))
            self.seconds = QLineEdit(str(line.seconds % 60))
            self.hourly = _amount(line.hourly)
            self.included = QCheckBox("Hourly rate includes energy")
            self.watts = _amount(line.watts, 0)
            self.tariff = _amount(line.kwh_rate)
            fields.addRow("&Minutes", self.minutes)
            fields.addRow("&Extra seconds (0–59)", self.seconds)
            fields.addRow("&Hourly rate", self.hourly)
            fields.addRow(self.included)
            fields.addRow("&Power (W)", self.watts)
            fields.addRow("Price per &kWh", self.tariff)
            self.included.toggled.connect(self.watts.setDisabled)
            self.included.toggled.connect(self.tariff.setDisabled)
            self.included.setChecked(line.includes_energy)
        self.problem = label("Blank rates keep the estimate incomplete.", "muted", wrap=True)
        self.body.addWidget(self.problem)
        self.buttons("Use input")

    def accept(self) -> None:
        name = self.name.text().strip()
        try:
            if isinstance(self.line, Material):
                self.line = Material.from_units(name, parse(self.quantity.text(), 6, "quantity") or 0,
                                                self.unit.currentText(), self.quote.currentText(),
                                                parse(self.price.text(), 6, "price"))
            else:
                extra = parse(self.seconds.text(), 0, "seconds") or 0
                if extra >= 60:
                    raise CatalogError("Extra seconds must be less than 60.")
                seconds = (parse(self.minutes.text(), 0, "minutes") or 0) * 60 + extra
                included = self.included.isChecked()
                machine = Machine(name, seconds, parse(self.hourly.text(), 6, "hourly rate"), included,
                                  None if included else parse(self.watts.text(), 0, "power"),
                                  None if included else parse(self.tariff.text(), 6, "price per kWh"))
                estimate(Batch(1, machines=(machine,)), self.currency)
                self.line = machine
            super().accept()
        except CatalogError as exc:
            self.problem.setText(str(exc))


class CostEditor(Form):
    def __init__(self, parent: QWidget, saved: Costs) -> None:
        super().__init__(parent, f"Edit costs · {saved.currency.code}", 710, 530)
        self.unit = saved.currency
        batch = saved.batch or Batch(1)
        self.materials, self.machines = list(batch.materials), list(batch.machines)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(False)
        self.body.addWidget(self.tabs)
        prices, inputs = QWidget(), QWidget()
        self.tabs.addTab(prices, "Unit prices")
        self.tabs.addTab(inputs, "Batch estimate")
        first = QFormLayout(prices)
        self.mode = options({"manual": "Manual", "estimate": "Batch estimate"}, "Use cost from")
        self.mode.setCurrentIndex(self.mode.findData(saved.mode))
        self.manual = _amount(saved.manual, self.unit.digits)
        self.sale = _amount(saved.sale, self.unit.digits)
        first.addRow("Use &cost from", self.mode)
        first.addRow("&Manual unit cost", self.manual)
        first.addRow("Optional &sale price", self.sale)
        first.addRow(label("Both cost options are retained. The first monetary entry locks the library currency.",
                           "muted", wrap=True))
        second = QVBoxLayout(inputs)
        self.enabled = QCheckBox("Keep a batch estimate")
        self.enabled.setChecked(saved.batch is not None)
        self.enabled.setEnabled(saved.batch is None)
        second.addWidget(self.enabled)
        self.sheet = QWidget()
        second.addWidget(self.sheet, 1)
        layout = QVBoxLayout(self.sheet)
        layout.setContentsMargins(0, 0, 0, 0)
        self.grid = _table()
        layout.addWidget(self.grid, 1)
        actions = QHBoxLayout()
        self.material = button("+ Material")
        self.machine = button("+ Machine")
        self.edit = button("Edit…")
        self.remove = button("Remove")
        for action in (self.material, self.machine, self.edit, self.remove):
            actions.addWidget(action)
        layout.addLayout(actions)
        self.material.clicked.connect(lambda: self._line(Material("", 0, "g", None)))
        self.machine.clicked.connect(lambda: self._line(Machine("", 0, None, False)))
        self.edit.clicked.connect(lambda: self._line())
        self.remove.clicked.connect(self._remove)
        self.grid.itemDoubleClicked.connect(lambda _: self._line())
        fields = QHBoxLayout()
        layout.addLayout(fields)
        self.good = _amount(batch.good, 0)
        self.labor, self.consumables, self.other = (
            _amount(value, self.unit.digits) for value in (batch.labor, batch.consumables, batch.other)
        )
        for name, field in (("Good units", self.good), ("Labor", self.labor),
                            ("Consumables", self.consumables), ("Other", self.other)):
            column = QVBoxLayout()
            field.setAccessibleName(name)
            column.addWidget(label(name, "muted"))
            column.addWidget(field)
            fields.addLayout(column)
        layout.addWidget(label("Enter 0 for unused extras. An empty list means no material or machine charges.",
                               "fine", wrap=True))
        self.feedback = label("", "muted", wrap=True)
        self.body.addWidget(self.feedback)
        self.buttons("Save costs")
        for field in (self.manual, self.sale, self.good, self.labor, self.consumables, self.other):
            field.textChanged.connect(self._update)
        self.enabled.toggled.connect(self._update)
        self.mode.currentIndexChanged.connect(self._mode)
        self._update()

    def _mode(self) -> None:
        if self.mode.currentData() == "estimate":
            self.enabled.setChecked(True)
            self.tabs.setCurrentIndex(1)
        self._update()

    def _line(self, new: Material | Machine | None = None) -> None:
        i = self.grid.currentRow()
        if new is None and i < 0:
            return
        dialog = LineEditor(self, self.unit, new or (self.materials + self.machines)[i])
        if dialog.exec() == QDialog.DialogCode.Accepted:
            if isinstance(dialog.line, Material):
                if new:
                    self.materials.append(dialog.line)
                else:
                    self.materials[i] = dialog.line
            elif new:
                self.machines.append(dialog.line)
            else:
                self.machines[i - len(self.materials)] = dialog.line
            self._update()
        dialog.deleteLater()

    def _remove(self) -> None:
        i = self.grid.currentRow()
        if 0 <= i < len(self.materials):
            self.materials.pop(i)
        elif i >= len(self.materials):
            self.machines.pop(i - len(self.materials))
        self._update()

    def values(self) -> Costs:
        batch = None
        if self.enabled.isChecked():
            extras = [parse(f.text(), self.unit.digits, "cost") for f in (self.labor, self.consumables, self.other)]
            batch = Batch(parse(self.good.text(), 0, "good units") or 0,
                          tuple(self.materials), tuple(self.machines), *extras)
        return Costs(self.unit, self.mode.currentData(), parse(self.manual.text(), self.unit.digits, "manual cost"),
                     parse(self.sale.text(), self.unit.digits, "sale price"), batch)

    def _update(self) -> None:
        self.sheet.setEnabled(self.enabled.isChecked())
        rows = _lines(Batch(1, tuple(self.materials), tuple(self.machines)))
        self.grid.setRowCount(len(rows))
        for i, row in enumerate(rows):
            row_values(self.grid, i, row)
        self.edit.setEnabled(bool(rows))
        self.remove.setEnabled(bool(rows))
        if rows and self.grid.currentRow() < 0:
            self.grid.selectRow(0)
        self.submit.setEnabled(False)
        try:
            costs = self.values()
            result = costs.validate()
            info = f"Selected unit cost    {self.unit.display(costs.effective)}"
            if result and result.missing:
                info += "    ·    Missing " + ", ".join(result.missing)
            elif result:
                info += f"    ·    Batch {self.unit.display(result.total)}    ·    Unit {self.unit.display(result.unit)}"
            self.feedback.setText(info)
            self.submit.setEnabled(True)
        except CatalogError as exc:
            self.feedback.setText(str(exc))


class CostsPanel(QWidget):
    changed = Signal()

    def __init__(self, workshop: Workshop, jobs: Jobs) -> None:
        super().__init__()
        self.workshop, self.jobs = workshop, jobs
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(11)
        top = QHBoxLayout()
        self.selected = label("", "section", wrap=True)
        top.addWidget(self.selected, 1)
        self.edit = button("Edit costs…", "primary")
        self.edit.clicked.connect(self._edit)
        top.addWidget(self.edit)
        layout.addLayout(top)
        self.prices = label("", "muted", wrap=True)
        layout.addWidget(self.prices)
        self.grid = _table()
        layout.addWidget(self.grid, 1)
        self.extras = label("", "fine", wrap=True)
        self.result = label("", "muted", wrap=True)
        layout.addWidget(self.extras)
        layout.addWidget(self.result)

    def display(self, product: Product) -> None:
        self.pid = product.id
        self.saved = self.jobs.call(self, lambda: self.workshop.costs(self.pid))
        costs = self.saved
        self.edit.setEnabled(product.archived_at is None)
        money = costs.currency.display
        self.selected.setText(f"Unit cost    {money(costs.effective)}    ·    {costs.mode.title()}")
        self.prices.setText(f"Manual    {money(costs.manual)}      Sale price    {money(costs.sale)}")
        rows = _lines(costs.batch)
        self.grid.setRowCount(len(rows))
        for i, row in enumerate(rows):
            row_values(self.grid, i, row)
        self.grid.setVisible(bool(rows))
        self.extras.setText("")
        self.result.setText("Choose Edit costs to enter a price or calculate a batch estimate.")
        if batch := costs.batch:
            result = estimate(batch, costs.currency)
            self.extras.setText(f"Labor {money(batch.labor)}    ·    Consumables {money(batch.consumables)}"
                                f"    ·    Other {money(batch.other)}")
            self.result.setText("Incomplete estimate    ·    Missing " + ", ".join(result.missing)
                                if result.missing else f"Batch {money(result.total)}    ·    {batch.good} good units"
                                f"    ·    Estimate {money(result.unit)} each")

    def _edit(self) -> None:
        dialog = CostEditor(self, self.saved)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            try:
                values = dialog.values()
                self.jobs.call(self, lambda: self.workshop.save_costs(self.pid, values))
                self.changed.emit()
            except CatalogError as exc:
                self.result.setText(str(exc))
        dialog.deleteLater()
