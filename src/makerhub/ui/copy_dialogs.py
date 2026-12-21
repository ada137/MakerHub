"""Require a destination preview and per-file decisions before publication."""

from pathlib import Path

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLineEdit, QMessageBox, QVBoxLayout, QWidget

from makerhub.domain.assets import CopyPlan, CopyResult
from makerhub.ui.file_dialogs import Form, row_values, table
from makerhub.ui.widgets import ChoiceBox, ElidedLabel, button, label

_ACTIONS = {"copy": "Copy", "skip": "Skip", "rename": "Rename", "overwrite": "Overwrite…"}


class CopyReview(Form):
    def __init__(self, parent: QWidget, plan: CopyPlan) -> None:
        super().__init__(parent, "Copy production set" if plan.production else "Copy selected files", 775, 535)
        self.plan = plan
        self.choices: dict[str, str] = {}
        self.target = plan.destination.folder / plan.destination.subfolder
        bar = QHBoxLayout()
        bar.addWidget(label("Destination"))
        self.path = QLineEdit(str(self.target))
        self.path.setAccessibleName("Copy destination")
        self.path.setReadOnly(True)
        self.path.setCursorPosition(0)
        self.path.setToolTip(str(self.target))
        bar.addWidget(self.path, 1)
        self.change = button("Change folder…")
        self.change.clicked.connect(lambda: self.done(2))
        bar.addWidget(self.change)
        self.body.addLayout(bar)
        info = "A redirected Desktop or other folder may sync outside this computer."
        if plan.destination.subfolder:
            info = f"Set folder    {plan.destination.subfolder}\n{info}"
        self.body.addWidget(label(info, "muted", wrap=True))
        self.table = table(("File", "Bytes", "State", "Action"), "Files to copy")
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 145)
        self.table.setColumnWidth(3, 110)
        self.table.setRowCount(len(plan.items))
        for i, item in enumerate(plan.items):
            action = "copy" if item.state == "Ready" else "skip"
            self.choices[item.asset.id] = action
            row_values(self.table, i, (item.relative, f"{item.asset.size:,}", item.state, _ACTIONS[action]))
        self.body.addWidget(self.table, 1)
        controls = QHBoxLayout()
        self.action = ChoiceBox()
        self.action.setAccessibleName("Selected file action")
        self.action.setMinimumWidth(140)
        controls.addWidget(self.action)
        self.explanation = ElidedLabel("muted")
        controls.addWidget(self.explanation, 1)
        self.body.addLayout(controls)
        self.buttons("Copy files")
        self.table.itemSelectionChanged.connect(self._selection)
        self.action.currentIndexChanged.connect(self._set_action)
        self.table.selectRow(0)
        self._selection()

    def _selection(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.plan.items[row]
        self.action.blockSignals(True)
        self.action.clear()
        actions = ["skip"]
        if item.state == "Ready":
            actions.insert(0, "copy")
        if item.suggestion:
            actions.append("rename")
        if item.previous:
            actions.append("overwrite")
        for code in actions:
            self.action.addItem(_ACTIONS[code], code)
        self.action.setCurrentIndex(actions.index(self.choices[item.asset.id]))
        self.action.setEnabled(len(actions) > 1)
        self.action.blockSignals(False)
        self._set_action()

    def _set_action(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        item, code = self.plan.items[row], self.action.currentData()
        self.choices[item.asset.id] = code
        self.table.item(row, 3).setText(_ACTIONS[code])
        if code == "skip" and item.suggestion:
            hint = "Existing name. Choose Rename to keep both copies."
        elif code == "skip" and item.state != "Ready":
            hint = "Check this file before copying."
        elif code == "overwrite":
            hint = "Requires confirmation for this previous export."
        else:
            hint = item.suggestion if code == "rename" else item.relative
        self.explanation.display(hint)
        count = sum(choice != "skip" for choice in self.choices.values())
        self.submit.setEnabled(count > 0)
        self.submit.setText(f"Copy {count:,} file{'s' if count != 1 else ''}")

    def accept(self) -> None:
        for item in self.plan.items:
            if self.choices[item.asset.id] == "overwrite":
                path = self.target / Path(item.relative)
                confirmed = QMessageBox.question(
                    self, "Replace this previous export?",
                    f"Overwrite this verified MakerHub export?\n\n{path}\n\n"
                    "The copy will stop for this file if it has changed.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel,
                )
                if confirmed != QMessageBox.StandardButton.Yes:
                    return
        super().accept()


class CopySummary(QDialog):
    def __init__(self, parent: QWidget, report: tuple[CopyResult, ...]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Copy results")
        self.resize(685, 385)
        body = QVBoxLayout(self)
        body.setContentsMargins(22, 20, 22, 20)
        body.setSpacing(12)
        counts = [f"{sum(r.state == s for r in report)} {s.lower()}"
                  for s in ("Copied", "Skipped", "Failed", "Cancelled")]
        body.addWidget(label("    ·    ".join(counts), "section"))
        listing = table(("File", "Result"), "Copy results")
        listing.setRowCount(len(report))
        for i, result in enumerate(report):
            row_values(listing, i, (result.name, result.state))
        body.addWidget(listing, 1)
        info = QLineEdit()
        info.setReadOnly(True)
        info.setAccessibleName("Selected copy outcome")
        listing.itemSelectionChanged.connect(lambda: info.setText(report[listing.currentRow()].detail))
        listing.selectRow(0)
        body.addWidget(info)
        close = button("Close", "primary")
        close.clicked.connect(self.accept)
        body.addWidget(close)
