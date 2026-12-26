"""Inventory of materials and reusable, offline machine profiles."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QInputDialog, QMessageBox, QVBoxLayout, QWidget

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import number
from makerhub.domain.production import Equipment, MaterialEntry, Supply, amount
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.resource_forms import MachineForm, MaterialForm, MaterialMovementForm, edit
from makerhub.ui.widgets import ElidedLabel, button, label


def rate(value: int | None, code: str) -> str:
    return f"{number(value, 6, trim=True)} {code}" if value is not None else "Unknown"


class ResourcePage(QWidget):
    changed = Signal()

    def __init__(self, jobs: Jobs, title: str, columns: tuple[str, ...]) -> None:
        super().__init__()
        self.jobs = jobs
        self.catalog: Catalog | None = None
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(23, 22, 23, 16)
        self.body.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(label(title, "title"), 1)
        self.modify = button("Edit…")
        self.add = button(f"+  New {title[:-1].lower()}", "primary")
        self.add.clicked.connect(lambda: self._edit(False))
        self.modify.clicked.connect(lambda: self._edit(True))
        top.addWidget(self.modify)
        top.addWidget(self.add)
        self.body.addLayout(top)
        self.hint = label("", "muted", wrap=True)
        self.body.addWidget(self.hint)
        self.rows = table(columns, title)
        self.rows.itemSelectionChanged.connect(self._selection)
        self.rows.cellActivated.connect(lambda *_: self.modify.click())
        self.body.addWidget(self.rows, 1)
        self.detail = ElidedLabel("muted")
        self.body.addWidget(self.detail)
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)

    def start(self, catalog: Catalog, selected: str = "") -> None:
        self.catalog = catalog
        self.prod = catalog.production
        self.error.hide()
        try:
            self.data = self.jobs.call(self, self.prod.resources)
            self.rows.blockSignals(True)
            self.rows.clearSelection()
            self.rows.setRowCount(0)
            self._fill(selected)
            self.rows.blockSignals(False)
            self._selection()
            self.rows.setFocus()
        except CatalogError as exc:
            self.rows.blockSignals(False)
            self._fail(exc)

    def detach(self) -> None:
        self.catalog = None
        self.rows.setRowCount(0)
        self.detail.display("")

    def _fail(self, exc: CatalogError) -> None:
        self.error.setText(str(exc))
        self.error.show()

    def _refresh(self, mid: str) -> None:
        self.start(self.catalog, mid)
        self.changed.emit()


class Machines(ResourcePage):
    def __init__(self, jobs: Jobs) -> None:
        super().__init__(jobs, "Machines", ("Name", "Technology", "Power", "Hourly rate", "Status"))
        self.rows.setColumnWidth(1, 154)
        self.rows.setColumnWidth(3, 144)
        self.hint.setText("Save machine rates for recipes and jobs. Past jobs keep their original costs.")
        self.archive = button("Archive")
        self.archive.clicked.connect(self._archive)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(self.archive)
        self.body.addLayout(row)
        self.current: Equipment | None = None

    def _fill(self, selected: str) -> None:
        self.rows.setRowCount(len(self.data.machines))
        index = 0
        for n, m in enumerate(self.data.machines):
            row_values(self.rows, n, (m.name, m.technology, f"{m.watts} W" if m.watts is not None else "Unknown",
                                      rate(m.hourly, self.data.currency.code), "Archived" if m.archived else "Active"))
            if m.id == selected:
                index = n
        self.rows.selectRow(index)

    def _selection(self) -> None:
        row = self.rows.currentRow()
        self.current = m = self.data.machines[row] if self.catalog and row >= 0 else None
        self.modify.setEnabled(bool(m and not m.archived))
        self.archive.setEnabled(bool(m))
        self.archive.setText("Restore" if m and m.archived else "Archive")
        self.detail.display("    ·    ".join(filter(None, (m.model, "Includes energy" if m.inclusive else
                            "Electricity billed separately", m.notes))) if m else "Add your first machine to begin.")

    def _edit(self, existing: bool) -> None:
        dialog = MachineForm(self, self.data, self.current if existing else None)
        if mid := edit(dialog, dialog.value, self.jobs, self.prod.save_machine):
            self._refresh(mid)

    def _archive(self) -> None:
        m = self.current
        if not m:
            return
        if not m.archived and QMessageBox.question(
            self, "Archive machine?", "This machine will be unavailable for new jobs until restored. "
            "Historical records will stay available.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.jobs.call(self, lambda: self.prod.archive_machine(m.id, not m.archived))
            self._refresh(m.id)
        except CatalogError as exc:
            self._fail(exc)


class Materials(ResourcePage):
    def __init__(self, jobs: Jobs) -> None:
        super().__init__(jobs, "Materials", ("Name", "Type", "On hand", "Unit price", "Status"))
        self.rows.setColumnWidth(2, 137)
        self.rows.setColumnWidth(3, 163)
        self.hint.setText("Choose a material to see its locations and history. Record an opening balance or receipt.")
        self.current: Supply | None = None
        self.entries: tuple[MaterialEntry, ...] = ()
        actions = QHBoxLayout()
        actions.addWidget(label("Movement history", "section"), 1)
        self.place = button("Add location…")
        self.place.clicked.connect(self._place)
        self.post = button("Record movement…", "primary")
        self.post.clicked.connect(self._post)
        actions.addWidget(self.place)
        actions.addWidget(self.post)
        self.body.addLayout(actions)
        self.history = table(("Location", "Date", "Reason", "Change", "Balance"), "Material history")
        for col, width in enumerate((119, 145, 130, 130), 1):
            self.history.setColumnWidth(col, width)
        self.history.itemSelectionChanged.connect(self._entry)
        self.body.addWidget(self.history, 1)
        bottom = QHBoxLayout()
        self.note = ElidedLabel("muted")
        bottom.addWidget(self.note, 1)
        self.reverse = button("Reverse…")
        self.reverse.clicked.connect(self._reverse)
        bottom.addWidget(self.reverse)
        self.body.addLayout(bottom)

    def _place(self) -> None:
        name, ok = QInputDialog.getText(self, "Stock location", "Name of new or archived location")
        if ok and self.catalog:
            try:
                self.jobs.call(self, lambda: self.catalog.workshop.location(name))
                self._refresh(self.current.profile.id if self.current else "")
            except CatalogError as exc:
                self._fail(exc)

    def _fill(self, selected: str) -> None:
        self.rows.setRowCount(len(self.data.supplies))
        index = 0
        for n, supply in enumerate(self.data.supplies):
            p = supply.profile
            price = rate(p.rate, self.data.currency.code)
            state = "Low stock" if supply.low else "In stock" if supply.total else "Empty"
            row_values(self.rows, n, (p.name, p.kind, amount(supply.total, p.unit), f"{price} / {p.unit}", state))
            if p.id == selected:
                index = n
        self.rows.selectRow(index)

    def _selection(self) -> None:
        row = self.rows.currentRow()
        self.current = supply = self.data.supplies[row] if self.catalog and row >= 0 else None
        self.modify.setEnabled(bool(supply))
        self.post.setEnabled(bool(supply))
        self.history.setRowCount(0)
        self.entries = ()
        self._entry()
        if not supply:
            self.detail.display("Add a material profile to start tracking its stock.")
            return
        p = supply.profile
        balances = [f"{v.name}   {amount(v.balance, p.unit)}" for v in supply.places if v.balance or v.id == p.location]
        limit = f"Low at {amount(p.threshold, p.unit)}" if p.threshold is not None else ""
        self.detail.display("    ·    ".join(filter(None, (p.supplier, *balances, limit))))
        try:
            history = self.jobs.call(self, lambda: self.prod.history(p.id))
        except CatalogError as exc:
            self._fail(exc)
            return
        self.entries = history[::-1]
        self.history.setRowCount(len(history))
        total = 0
        for i, entry in enumerate(history):
            move = entry.move
            total += move.delta
            row_values(self.history, len(history)-1-i, (
                entry.location_name, move.day.isoformat(), move.reason.title() + (" · reversed" if entry.reversed else ""),
                amount(move.delta, p.unit), amount(total, p.unit)))
        self.history.selectRow(0)
        self._entry()

    def _entry(self) -> None:
        index = self.history.currentRow()
        entry = self.entries[index] if 0 <= index < len(self.entries) else None
        self.reverse.setEnabled(bool(entry and not entry.reversed and not entry.move.reversal_of
                                     and entry.move.reason != "job"))
        self.note.display("   ·   ".join(filter(None, (entry.reference, entry.move.note,
                          "Reverse in Production" if entry.move.reason == "job" else ""))) if entry else "")

    def _edit(self, existing: bool) -> None:
        dialog = MaterialForm(self, self.data, self.current.profile if existing else None)
        if mid := edit(dialog, dialog.value, self.jobs, self.prod.save_material):
            self._refresh(mid)

    def _post(self) -> None:
        dialog = MaterialMovementForm(self, self.current, not self.entries)
        if edit(dialog, dialog.value, self.jobs, self.prod.post_material):
            self._refresh(self.current.profile.id)

    def _reverse(self) -> None:
        entry = self.entries[self.history.currentRow()]
        text, ok = QInputDialog.getText(self, "Reverse movement",
            f"Reason for posting {amount(-entry.move.delta, self.current.profile.unit)} at {entry.location_name}")
        if ok:
            try:
                move = entry.correction(text)
                self.jobs.call(self, lambda: self.prod.post_material(move))
                self._refresh(move.material)
            except CatalogError as exc:
                self._fail(exc)
