"""Editable proposals above the selected product's original files."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QHBoxLayout, QMessageBox, QTableWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.assets import ROLES
from makerhub.domain.catalog import CatalogError
from makerhub.domain.imports import Entry, Plan, attach, combine
from makerhub.ui.file_dialogs import options, row_values, table
from makerhub.ui.import_setup import Selection
from makerhub.ui.widgets import ElidedLabel, button, label


def first_file(entries: tuple[Entry, ...]) -> int:
    """Start with a decision, then a likely preview, then any included attachment."""
    def priority(index: int) -> int:
        item = entries[index]
        if item.action == "skip":
            return 9
        if item.problem or item.match and item.action == "add":
            return 0
        if item.photo:
            return 1
        ext = item.source.path.suffix.casefold()
        if ext == ".3mf":
            return 2
        if ext in (".stl", ".obj"):
            return 3
        if ext == ".svg":
            return 4
        return 5 if item.image else 6

    return min(range(len(entries)), key=priority)


def selected(view: QTableWidget) -> set[int]:
    return {i.row() for i in view.selectionModel().selectedRows()}


def show_skips(parent: QWidget, plan: Plan) -> None:
    dialog = QDialog(parent)
    dialog.setWindowTitle("Skipped items")
    dialog.resize(780, 400)
    layout = QVBoxLayout(dialog)
    rows = table(("Original path", "Reason"), "Excluded from this import")
    rows.setColumnWidth(1, 260)
    rows.setRowCount(len(plan.skipped))
    for n, pair in enumerate(plan.skipped):
        row_values(rows, n, pair)
    layout.addWidget(rows)
    close = button("Close")
    close.clicked.connect(dialog.accept)
    layout.addWidget(close, 0, Qt.AlignmentFlag.AlignRight)
    dialog.exec()
    dialog.deleteLater()


class ReviewPane(QWidget):
    def __init__(self, selection: Selection) -> None:
        super().__init__()
        self.selection = selection
        self.jobs, self.service = selection.jobs, selection.catalog.imports
        self.plan = Plan(())
        self.epoch = 0
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        head = QHBoxLayout()
        self.summary = label("", "section")
        head.addWidget(self.summary, 1)
        self.merge = button("Merge into first")
        self.merge.setToolTip("Keep the first new product’s details and all selected files")
        self.exclude = button("Exclude")
        self.skips = button("Skipped")
        self.merge.clicked.connect(lambda: self._group(True))
        self.exclude.clicked.connect(lambda: self._group(False))
        self.skips.clicked.connect(lambda: show_skips(self, self.plan))
        for control in (self.merge, self.exclude, self.skips):
            head.addWidget(control)
        body.addLayout(head)
        body.addWidget(label("Double-click a name or press F2 to edit. Select multiple rows to merge or exclude. "
                             "Adjust suggested categories and technologies in Properties.", "muted", wrap=True))
        self.groups = table(("Product name", "Files", "Category", "Technologies", "Original", "Warnings"),
                            "Proposed products")
        self.groups.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        triggers = QAbstractItemView.EditTrigger
        self.groups.setEditTriggers(triggers.DoubleClicked | triggers.EditKeyPressed)
        self.groups.horizontalHeader().setMinimumSectionSize(56)
        for col, width in enumerate((60, 154, 145, 172, 171), 1):
            self.groups.setColumnWidth(col, width)
        self.groups.itemSelectionChanged.connect(self._details)
        self.groups.currentCellChanged.connect(self._current)
        self.groups.cellChanged.connect(self._name)
        body.addWidget(self.groups, 3)
        decisions = QHBoxLayout()
        self.keep = QCheckBox("Keep matching names with separate IDs")
        self.jump = button("Next match")
        self.jump.clicked.connect(self._jump)
        self.skip_all = button("Skip all matches")
        self.allow_all = button("Import all matches anyway")
        self.skip_all.clicked.connect(lambda: self._matches("skip"))
        self.allow_all.clicked.connect(lambda: self._matches("allow"))
        decisions.addWidget(self.keep)
        decisions.addStretch()
        decisions.addWidget(self.jump)
        decisions.addWidget(self.skip_all)
        decisions.addWidget(self.allow_all)
        body.addLayout(decisions)
        self.path = ElidedLabel("muted")
        body.addWidget(self.path)
        lower = QHBoxLayout()
        self.files = table(("Original folder and file", "Role", "Gallery", "Identical content", "Action"),
                           "Files in current product")
        self.files.horizontalHeader().setMinimumSectionSize(60)
        for col, width in enumerate((143, 75, 141, 103), 1):
            self.files.setColumnWidth(col, width)
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.itemSelectionChanged.connect(self._preview)
        lower.addWidget(self.files, 1)
        self.picture = label("", "muted", wrap=True)
        self.picture.setFixedSize(144, 138)
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setAccessibleName("Selected file preview")
        lower.addWidget(self.picture)
        body.addLayout(lower, 2)
        tools = QHBoxLayout()
        self.roles = options(ROLES, "Role for selected files")
        self.roles.activated.connect(lambda: self._edit(role=self.roles.currentData()))
        self.photo = button("Add to gallery")
        self.photo.clicked.connect(self._gallery)
        self.actions = options({"add": "Include", "skip": "Skip", "allow": "Import anyway"}, "File action")
        self.actions.activated.connect(lambda: self._edit(action=self.actions.currentData()))
        self.actions.setPlaceholderText("Choose action")
        self.attach = button("Attach to existing…")
        self.attach.clicked.connect(self._attach)
        tools.addWidget(label("Selected files"))
        for control in (self.roles, self.actions, self.photo, self.attach):
            tools.addWidget(control)
        tools.addStretch()
        body.addLayout(tools)

    def set_plan(self, plan: Plan, index: int = 0, file: int = -1) -> None:
        self.plan = plan
        self.groups.blockSignals(True)
        self.groups.setRowCount(len(plan.groups))
        self.groups.clearSelection()
        for row, g in enumerate(plan.groups):
            matches = sum(bool(i.match) for i in g.items)
            warnings = [f"Name · {g.same_name}" if g.same_name else "",
                        f"Files matched · {matches}" if matches else "",
                        "Check sources" if any(i.problem for i in g.active) else ""]
            row_values(self.groups, row, (
                g.name, f"{len(g.active)}/{len(g.items)}", "Unchanged" if g.target else g.metadata.category,
                "Unchanged" if g.target else ", ".join(g.metadata.technologies),
                Path(g.original).name if not g.target else "Existing product", " · ".join(filter(None, warnings)),
            ))
            self.groups.item(row, 4).setToolTip(g.original)
            for column in range(0 if g.target else 1, self.groups.columnCount()):
                cell = self.groups.item(row, column)
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
        if plan.groups:
            self.groups.setCurrentCell(min(index, len(plan.groups)-1), 0)
        self.groups.blockSignals(False)
        self.keep.setChecked(plan.keep_names)
        self._summary()
        self._details(file)

    def _summary(self) -> None:
        plan = self.plan
        new = sum(g.target is None for g in plan.active)
        self.summary.setText(f"New {new}  ·  Updates {len(plan.active)-new}  ·  Unresolved matches {plan.unresolved}")
        self.skips.setText(f"Skipped ({len(plan.skipped)})")
        self.skips.setEnabled(bool(plan.skipped))
        self.keep.setVisible(any(g.same_name for g in plan.active))
        matches = any(i.match for g in plan.groups for i in g.items)
        self.jump.setVisible(matches)
        self.skip_all.setVisible(matches)
        self.allow_all.setVisible(matches)

    def reviewed(self) -> Plan:
        return replace(self.plan, keep_names=self.keep.isChecked())

    def _refresh(self, plan: Plan, index: int = 0, file: int = -1) -> None:
        try:
            checked, _ = self.jobs.call(self, lambda: self.service.inspect(plan))
        except CatalogError as exc:
            QMessageBox.warning(self, "Review files", str(exc))
            return
        self.set_plan(checked, index, file)

    def _name(self, row: int, column: int) -> None:
        if column:
            return
        groups = list(self.plan.groups)
        g = groups[row]
        groups[row] = replace(g, metadata=replace(g.metadata, name=self.groups.item(row, 0).text()))
        # Recheck on Next, after the editor has closed. Never refresh the grid inside its edit signal.
        self.plan = replace(self.plan, groups=tuple(groups), keep_names=False)
        self.keep.setChecked(False)

    def _current(self, row: int, col: int, old: int, old_col: int) -> None:
        if row != old and row in selected(self.groups):
            self._details()

    def _group(self, merge: bool) -> None:
        rows = selected(self.groups)
        if not rows:
            return
        plan = self.reviewed()
        chosen = tuple(plan.groups[n] for n in sorted(rows))
        groups = [g for n, g in enumerate(plan.groups) if n not in rows]
        skipped = plan.skipped
        if merge:
            try:
                groups.insert(min(rows), combine(chosen))
            except CatalogError as exc:
                QMessageBox.warning(self, "Merge products", str(exc))
                return
        else:
            skipped += tuple((str(i.source.path), "Excluded") for g in chosen for i in g.items)
        self._refresh(replace(plan, groups=tuple(groups), skipped=skipped), min(rows))

    def _jump(self) -> None:
        current = self.groups.currentRow(), self.files.currentRow()
        pending = self.plan.unresolved
        choices = [(n, f) for n, g in enumerate(self.plan.groups) for f, i in enumerate(g.items)
                   if i.match and (not pending or i.action == "add")]
        if choices:
            row, file = next((p for p in choices if p > current), choices[0])
            self.groups.setCurrentCell(row, 0)
            self.files.setCurrentCell(file, 0)
            self.files.setFocus()

    def _matches(self, action: str) -> None:
        plan = self.reviewed()
        groups = tuple(replace(g, items=tuple(replace(i, action=action) if i.match else i for i in g.items))
                       for g in plan.groups)
        self._refresh(replace(plan, groups=groups), max(0, self.groups.currentRow()))

    def _details(self, file: int = -1) -> None:
        chosen = selected(self.groups)
        self.merge.setEnabled(len(chosen) > 1 and not any(self.plan.groups[n].target for n in chosen))
        self.exclude.setEnabled(bool(chosen))
        row = self.groups.currentRow()
        self.files.blockSignals(True)
        entries = self.plan.groups[row].items if row in chosen else ()
        self.files.setRowCount(len(entries))
        self.files.clearSelection()
        for n, entry in enumerate(entries):
            action = {"skip": "Skip", "allow": "Import anyway", "add": "Decide" if entry.match else "Include"}
            gallery = "Copy" if entry.photo else "Off" if entry.image else "—"
            file_name = f"{entry.problem} · {entry.relative}" if entry.problem else entry.relative
            row_values(self.files, n, (file_name, ROLES[entry.role], gallery, entry.match, action[entry.action]))
            self.files.item(n, 0).setToolTip(str(entry.source.path))
        if entries:
            self.files.setCurrentCell(first_file(entries) if file < 0 else min(file, len(entries)-1), 0)
        self.files.blockSignals(False)
        self._preview()

    def _edit(self, **edits: str | bool) -> None:
        plan = self.reviewed()
        row, file = self.groups.currentRow(), self.files.currentRow()
        chosen = selected(self.files)
        if row < 0 or not chosen:
            return
        groups = list(plan.groups)
        items = tuple(replace(i, **edits) if n in chosen and ("photo" not in edits or i.image) else i
                      for n, i in enumerate(groups[row].items))
        groups[row] = replace(groups[row], items=items)
        self._refresh(replace(plan, groups=tuple(groups)), row, max(file, 0))

    def _gallery(self) -> None:
        self._edit(photo=self.add_photo)

    def _attach(self) -> None:
        target = self.selection.choose()
        if target:
            try:
                plan = attach(self.reviewed(), self.groups.currentRow(), selected(self.files), target)
                index = next(n for n, g in enumerate(plan.groups) if g.target and g.target.id == target.id)
                self._refresh(plan, index)
            except CatalogError as exc:
                QMessageBox.warning(self, "Attach files", str(exc))

    def stop(self) -> None:
        self.epoch += 1
        self.jobs.interrupt_previews()

    def _preview(self) -> None:
        self.stop()
        epoch = self.epoch
        row = self.groups.currentRow()
        chosen = selected(self.files)
        entries = self.plan.groups[row].items if row >= 0 else ()
        for widget in (self.actions, self.roles, self.attach):
            widget.setEnabled(bool(chosen))
        images = [entries[n] for n in chosen if entries[n].image]
        self.photo.setEnabled(bool(images))
        self.add_photo = not all(i.photo for i in images)
        self.photo.setText("Add to gallery" if self.add_photo or not images else "Remove gallery copy")
        for box, field in ((self.roles, "role"), (self.actions, "action")):
            values = {getattr(entries[n], field) for n in chosen}
            box.setCurrentIndex(box.findData(next(iter(values))) if len(values) == 1 else -1)
        if any(entries[n].match and entries[n].action == "add" for n in chosen):
            self.actions.setCurrentIndex(-1)
        self.path.display("")
        self.picture.clear()
        if not chosen:
            return
        item = entries[min(chosen)]
        self.path.display("   ·   ".join(filter(None, (str(item.source.path), item.match, item.problem))))
        self.picture.setText("Reading preview…")

        def display(raw: bytes | None, error: str) -> None:
            pix = QPixmap()
            if raw and pix.loadFromData(raw):
                self.picture.setPixmap(pix.scaled(self.picture.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
            else:
                self.picture.setText("No preview\nOriginal file kept")

        self.jobs.thumbnail(lambda update: self.service.thumbnail(item, update),
                            lambda: epoch == self.epoch and self.isVisible(), display)
