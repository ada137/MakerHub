"""Validated form commands. Read controls on the GUI thread before sending immutable values."""

from collections.abc import Callable
from typing import Any
from uuid import uuid4

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox, QDateEdit, QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QWidget,
)

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import UNITS, number, parse
from makerhub.domain.production import (
    Equipment, MaterialMove, MaterialProfile, Resources, Supply, amount, compatible, convert_price,
    display_amount, quantity,
)
from makerhub.ui.file_dialogs import Form, options
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ChoiceBox, label


def date_field() -> QDateEdit:
    widget = QDateEdit(QDate.currentDate())
    widget.setCalendarPopup(True)
    widget.setDisplayFormat("yyyy-MM-dd")
    return widget


def choose(box: ChoiceBox, code: str | None) -> None:
    if code is not None:
        box.setCurrentIndex(box.findData(code))


def decimal(value: int | None, digits: int = 6) -> QLineEdit:
    field = QLineEdit(number(value, digits, trim=True))
    field.setPlaceholderText("Unknown")
    return field


def suggested(names: tuple[str, ...], current: str) -> ChoiceBox:
    box = ChoiceBox()
    box.setEditable(True)
    box.addItems(list(names))
    box.setCurrentText(current)
    return box


def locations(data: Resources, selected: str | None = None) -> ChoiceBox:
    box = options({p.id: p.name for p in data.locations}, "Location")
    choose(box, selected)
    return box


class Editor(Form):
    command: Callable[[], Any]
    result_value: Any = None

    def accept(self) -> None:
        try:
            self.result_value = self.command()
        except CatalogError as exc:
            QMessageBox.warning(self, "Check details", str(exc))
            return
        super().accept()


def edit[T](dialog: Editor, value: Callable[[], T], jobs: Jobs | None = None,
            save: Callable[[T], Any] | None = None) -> Any:
    def apply() -> Any:
        request = value()
        if jobs and save:
            return jobs.call(dialog, lambda: save(request))
        return request

    dialog.command = apply
    try:
        if dialog.exec():
            return dialog.result_value
        return None
    finally:
        dialog.deleteLater()


class MaterialForm(Editor):
    def __init__(self, parent: QWidget, data: Resources, profile: MaterialProfile | None = None) -> None:
        super().__init__(parent, "Edit material" if profile else "New material", 510, 485)
        self.mid = profile.id if profile else ""
        fields = QFormLayout()
        self.body.addLayout(fields)
        self.name = suggested(data.labels, profile.name if profile else "")
        self.name.lineEdit().setPlaceholderText("Choose a catalog name or enter a new one")
        self.kind = QLineEdit(profile.kind if profile else "")
        self.kind.setPlaceholderText("Filament, resin, plywood…")
        self.supplier = QLineEdit(profile.supplier if profile else "")
        self.unit = options({u: u for u in (compatible(profile.unit) if profile else UNITS)}, "Price unit")
        choose(self.unit, profile.unit if profile else "kg")
        self.rate = decimal(profile.rate if profile else None)
        self.threshold = QLineEdit()
        self.threshold.setPlaceholderText("No alert")
        if profile and profile.threshold is not None:
            self.threshold.setText(display_amount(profile.threshold, profile.unit))
        self.location = locations(data, profile.location if profile else None)
        fields.addRow("&Name", self.name)
        fields.addRow("&Type", self.kind)
        fields.addRow("&Supplier", self.supplier)
        fields.addRow("&Unit", self.unit)
        fields.addRow(f"&Price per unit ({data.currency.code})", self.rate)
        fields.addRow("&Low at or below", self.threshold)
        fields.addRow("&Default location", self.location)
        self.body.addWidget(label("The unit applies to both price and threshold. Stock comes from movements. "
                                  "Changing a name also updates the catalog label.", "muted", wrap=True))
        self.buttons("Save material")
        self.previous_unit = self.unit.currentData()
        self.unit.currentIndexChanged.connect(self._changed)

    def _changed(self) -> None:
        source, target = self.previous_unit, self.unit.currentData()
        threshold = self.threshold.text().strip()
        try:
            rate = convert_price(parse(self.rate.text(), 6, "price"), source, target)
            if threshold:
                threshold = display_amount(quantity(threshold, source, target, zero=True), target)
        except CatalogError as exc:
            self.unit.blockSignals(True)
            choose(self.unit, source)
            self.unit.blockSignals(False)
            QMessageBox.warning(self, "Check unit change", str(exc))
            return
        self.previous_unit = target
        self.rate.setText(number(rate, 6, trim=True))
        self.threshold.setText(threshold)

    def value(self) -> MaterialProfile:
        unit = self.unit.currentData()
        threshold = quantity(self.threshold.text(), unit, unit, zero=True) if self.threshold.text().strip() else None
        return MaterialProfile(self.name.currentText(), self.kind.text(), unit, self.location.currentData(),
                               parse(self.rate.text(), 6, "price"), self.supplier.text(), threshold, self.mid)


class MachineForm(Editor):
    def __init__(self, parent: QWidget, data: Resources, machine: Equipment | None = None) -> None:
        super().__init__(parent, "Edit machine" if machine else "New machine", 520, 485)
        base = machine or Equipment("", "3D printing")
        self.mid = base.id
        fields = QFormLayout()
        self.body.addLayout(fields)
        self.name = QLineEdit(base.name)
        self.tech = suggested(data.technologies, base.technology)
        self.model = QLineEdit(base.model)
        self.watts = decimal(base.watts, 0)
        self.hourly = decimal(base.hourly)
        self.inclusive = QCheckBox("Hourly rate includes electricity")
        self.inclusive.setChecked(base.inclusive)
        self.notes = QLineEdit(base.notes)
        fields.addRow("&Name", self.name)
        fields.addRow("&Technology", self.tech)
        fields.addRow("&Model", self.model)
        fields.addRow("Nominal &power (W)", self.watts)
        fields.addRow(f"&Hourly rate ({data.currency.code})", self.hourly)
        fields.addRow("", self.inclusive)
        fields.addRow("N&otes", self.notes)
        self.body.addWidget(label("For separate electricity costs, enter the wear rate here and the price per kWh "
                                  "when completing a job. Machine settings are for reference only.", "muted", wrap=True))
        self.buttons("Save machine")

    def value(self) -> Equipment:
        return Equipment(self.name.text(), self.tech.currentText(), self.model.text(),
                         parse(self.watts.text(), 0, "power"), parse(self.hourly.text(), 6, "hourly rate"),
                         self.inclusive.isChecked(), self.notes.text(), self.mid)


class MaterialMovementForm(Editor):
    def __init__(self, parent: QWidget, supply: Supply, opening: bool) -> None:
        super().__init__(parent, "Record material movement", 520, 430)
        self.supply = supply
        self.operation = uuid4().hex
        profile = supply.profile
        self.body.addWidget(label(profile.name, "muted"))
        self.place = options({p.id: p.name for p in supply.places}, "Material location")
        choose(self.place, profile.location)
        self.reason = options({"opening": "Opening", "receipt": "Receipt", "use": "Use",
                               "add": "Adjustment · add", "remove": "Adjustment · remove"}, "Reason")
        choose(self.reason, "opening" if opening else "receipt")
        self.qty = QLineEdit()
        self.qty.setAccessibleName("Quantity")
        self.unit = options({u: u for u in compatible(profile.unit)}, "Movement unit")
        choose(self.unit, profile.unit)
        self.note = QLineEdit()
        self.day = date_field()
        fields = QFormLayout()
        self.body.addLayout(fields)
        row = QHBoxLayout()
        row.addWidget(self.qty, 2)
        row.addWidget(self.unit, 1)
        fields.addRow("&Location", self.place)
        fields.addRow("&Reason", self.reason)
        fields.addRow("Quantity", row)
        fields.addRow("&Date", self.day)
        fields.addRow("&Note", self.note)
        self.balance = label("", "section", wrap=True)
        self.body.addWidget(self.balance)
        self.buttons("Record movement")
        for field in (self.place, self.reason, self.unit):
            field.currentIndexChanged.connect(self._balance)
        self.qty.textChanged.connect(self._balance)
        self._balance()

    def _delta(self) -> int:
        value = quantity(self.qty.text(), self.unit.currentData(), self.supply.profile.unit)
        return -value if self.reason.currentData() in ("use", "remove") else value

    def _balance(self) -> None:
        before = self.supply.places[self.place.currentIndex()].balance
        unit = self.unit.currentData()
        text = f"Available here    {amount(before, unit)}"
        try:
            after = before + self._delta()
            text += f"    →    {amount(after, unit)}"
            if after < 0:
                text += "    ·    Shortage"
        except CatalogError:
            pass
        self.balance.setText(text)

    def value(self) -> MaterialMove:
        reason = self.reason.currentData()
        if reason in ("add", "remove"):
            reason = "adjustment"
        return MaterialMove(self.supply.profile.id, self.place.currentData(), reason, self._delta(),
                            self.day.date().toPython(), self.note.text(), operation=self.operation)
