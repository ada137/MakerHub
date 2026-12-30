"""Recipe editing and the reusable material and machine controls for actual work."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidgetItem, QMessageBox, QPlainTextEdit, QSpinBox, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError, clean_name
from makerhub.domain.production import (
    Ingredient, Job, Recipe, RecipeEffect, RecipeReview, Resources, Step, Use, amount, compatible, display_amount, quantity,
)
from makerhub.services.production import Production
from makerhub.ui.jobs import Jobs
from makerhub.ui.file_dialogs import Form, options, row_values, table
from makerhub.ui.resource_forms import Editor, choose, edit, locations
from makerhub.ui.widgets import CheckList, ChoiceBox, button, label


def machines(data: Resources, selected: str | None) -> ChoiceBox:
    choices = {"": "Manual step", **{m.id: m.name for m in data.machines if not m.archived}}
    box = options(choices, "Machine")
    if selected and selected not in choices:
        box.addItem("Archived · choose replacement", selected)
    choose(box, selected)
    return box


def duration(seconds: int) -> str:
    return f"{seconds//3600}:{seconds//60%60:02}:{seconds%60:02}"


class Duration(QWidget):
    def __init__(self, value: int) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.hours, self.minutes, self.seconds = QSpinBox(), QSpinBox(), QSpinBox()
        for field, text, n, limit in ((self.hours, "h", value//3600, 99999),
                                      (self.minutes, "min", value//60%60, 59),
                                      (self.seconds, "s", value%60, 59)):
            field.setAccessibleName({"h": "Hours", "min": "Minutes", "s": "Seconds"}[text])
            field.setRange(0, limit)
            field.setSuffix(f" {text}")
            field.setValue(n)
            row.addWidget(field)
        self.setFocusProxy(self.hours)

    def value(self) -> int:
        return self.hours.value()*3600 + self.minutes.value()*60 + self.seconds.value()


class InputForm(Editor):
    def __init__(self, parent: QWidget, data: Resources, actual: bool, old: Ingredient | Use | None) -> None:
        super().__init__(parent, "Actual material use" if actual else "Material per planned piece", 480, 345)
        self.data, self.actual = data, actual
        self.material = options({s.profile.id: s.profile.name for s in data.supplies}, "Material")
        self.place = locations(data)
        self.qty = QLineEdit()
        self.qty.setAccessibleName("Quantity")
        self.unit = ChoiceBox()
        self.unit.setAccessibleName("Quantity unit")
        form = QFormLayout()
        form.addRow("&Material", self.material)
        if actual:
            form.addRow("&Location", self.place)
        line = QHBoxLayout()
        line.addWidget(self.qty, 2)
        line.addWidget(self.unit, 1)
        form.addRow("Quantity", line)
        self.body.addLayout(form)
        self.hint = label("", "muted", wrap=True)
        self.body.addWidget(self.hint)
        self.buttons("Apply")
        choose(self.material, old.material if old else None)
        self.material.currentIndexChanged.connect(self._select)
        self.place.currentIndexChanged.connect(self._available)
        self._select()
        if old:
            if isinstance(old, Use):
                choose(self.place, old.location)
            self.qty.setText(display_amount(old.quantity, self.unit.currentText()))

    def _select(self) -> None:
        profile = self.data.supply(self.material.currentData()).profile
        self.qty.clear()
        self.unit.clear()
        self.unit.addItems(list(compatible(profile.unit)))
        choose(self.place, profile.location)
        self._available()

    def _available(self) -> None:
        supply = self.data.supply(self.material.currentData())
        text = "Planned amounts are multiplied by the number of pieces."
        if self.actual:
            place = supply.places[self.place.currentIndex()]
            text = f"Available here    {amount(place.balance, supply.profile.unit)}. Include waste in actual use."
        self.hint.setText(text)

    def value(self) -> Ingredient | Use:
        mid = self.material.currentData()
        qty = quantity(self.qty.text(), self.unit.currentText(), self.data.supply(mid).profile.unit)
        if self.actual:
            return Use(mid, self.place.currentData(), qty)
        return Ingredient(mid, qty)


class Inputs(QWidget):
    def __init__(self, data: Resources, rows: tuple[Ingredient | Use, ...], *, actual: bool = False) -> None:
        super().__init__()
        self.data, self.actual, self.items = data, actual, list(rows)
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        actions = QHBoxLayout()
        actions.addWidget(label("Actual use · include waste" if actual else "Materials per piece", "section"), 1)
        self.add = button("Add material…")
        self.modify = button("Edit…")
        self.remove = button("Remove")
        self.add.setEnabled(bool(data.supplies))
        self.add.clicked.connect(lambda: self._edit(False))
        self.modify.clicked.connect(lambda: self._edit(True))
        self.remove.clicked.connect(self._remove)
        for b in (self.add, self.modify, self.remove):
            actions.addWidget(b)
        body.addLayout(actions)
        self.rows = table(("Material", "Quantity", "Location") if actual else ("Material", "Quantity"),
                          "Actual consumption" if actual else "Planned materials")
        self.rows.setColumnWidth(1, 150)
        if actual:
            self.rows.setColumnWidth(2, 160)
        self.rows.cellActivated.connect(lambda *_: self.modify.click())
        body.addWidget(self.rows, 1)
        if not data.supplies:
            body.addWidget(label("Save a profile in Materials to enable material selection.", "muted"))
        self._fill()

    def _fill(self, row: int = 0) -> None:
        self.rows.setRowCount(len(self.items))
        places = {p.id: p.name for p in self.data.locations}
        for n, item in enumerate(self.items):
            profile = self.data.supply(item.material).profile
            values = (profile.name, amount(item.quantity, profile.unit))
            if isinstance(item, Use):
                values += (places[item.location],)
            row_values(self.rows, n, values)
        self.rows.selectRow(max(0, min(row, len(self.items)-1)))
        self.modify.setEnabled(bool(self.items))
        self.remove.setEnabled(bool(self.items))

    def _edit(self, existing: bool) -> None:
        row = self.rows.currentRow()
        form = InputForm(self, self.data, self.actual, self.items[row] if existing else None)
        if value := edit(form, form.value):
            if existing:
                self.items[row] = value
            else:
                self.items.append(value)
            self._fill(row if existing else len(self.items)-1)

    def _remove(self) -> None:
        row = self.rows.currentRow()
        if row >= 0:
            self.items.pop(row)
            self._fill(row)


class StepForm(Editor):
    def __init__(self, parent: QWidget, data: Resources, pins: dict[str, str], step: Step | None) -> None:
        super().__init__(parent, "Recipe step", 705, min(675, parent.screen().availableGeometry().height()-65))
        self.data = data
        step = step or Step("")
        self.name = QLineEdit(step.name)
        self.machine = machines(data, step.machine)
        self.duration = Duration(step.seconds)
        self.settings = QLineEdit(step.settings)
        self.settings.setPlaceholderText("Temperature, speeds or instructions")
        form = QFormLayout()
        self.body.addLayout(form)
        form.addRow("&Name", self.name)
        form.addRow("&Machine", self.machine)
        form.addRow("&Planned time", self.duration)
        form.addRow("&Settings", self.settings)
        self.inputs = Inputs(data, step.materials)
        self.body.addWidget(self.inputs, 2)
        self.body.addWidget(label("Pin file revisions · snapshot external links in Files first", "muted", wrap=True))
        self.pins = CheckList()
        self.pins.setAccessibleName("Managed file revisions")
        for rid in dict.fromkeys((*step.revisions, *pins)):
            item = QListWidgetItem(pins.get(rid, "Archived · clear or replace this revision"), self.pins)
            item.setData(Qt.ItemDataRole.UserRole, rid)
            item.setCheckState(Qt.CheckState.Checked if rid in step.revisions else Qt.CheckState.Unchecked)
        self.pins.setVisible(bool(self.pins.count()))
        self.body.addWidget(self.pins, 1)
        self.buttons("Apply step")

    def value(self) -> Step:
        pins = tuple(self.pins.item(n).data(Qt.ItemDataRole.UserRole) for n in range(self.pins.count())
                     if self.pins.item(n).checkState() == Qt.CheckState.Checked)
        result = Step(self.name.text(), self.machine.currentData() or None, self.duration.value(),
                      self.settings.text(), tuple(self.inputs.items), pins)
        result.validate(self.data)
        return result


class RecipeForm(Editor):
    def __init__(self, parent: QWidget, data: Resources, pins: dict[str, str], recipe: Recipe | None,
                 *, title: str = "") -> None:
        super().__init__(parent, title or ("New recipe version" if recipe else "New recipe"), 765, 510)
        self.data, self.pins = data, pins
        self.steps = list(recipe.steps) if recipe else []
        self.name = QLineEdit(recipe.name if recipe else "")
        self.name.setAccessibleName("Recipe name")
        self.name.setPlaceholderText("Recipe name")
        self.body.addWidget(self.name)
        self.hint = label("Keep the name to create another version. Earlier recipes and jobs stay unchanged.",
                          "muted", wrap=True)
        self.body.addWidget(self.hint)
        self.rows = table(("Ordered steps", "Time", "Materials", "Files"), "Recipe steps")
        self.rows.cellActivated.connect(lambda *_: self.modify.click())
        self.body.addWidget(self.rows, 1)
        actions = QHBoxLayout()
        self.add, self.modify = button("Add step…"), button("Edit step…")
        self.up, self.down, self.remove = button("Up"), button("Down"), button("Remove")
        for widget in (self.add, self.modify, self.up, self.down, self.remove):
            actions.addWidget(widget)
        actions.addStretch()
        self.body.addLayout(actions)
        self.buttons("Save recipe")
        self.add.clicked.connect(lambda: self._step(False))
        self.modify.clicked.connect(lambda: self._step(True))
        self.remove.clicked.connect(lambda: self._move(0))
        self.up.clicked.connect(lambda: self._move(-1))
        self.down.clicked.connect(lambda: self._move(1))
        self.rows.itemSelectionChanged.connect(self._select)
        self._fill()

    def _select(self) -> None:
        row = self.rows.currentRow()
        for control in (self.modify, self.remove):
            control.setEnabled(row >= 0)
        self.up.setEnabled(row > 0)
        self.down.setEnabled(0 <= row < len(self.steps)-1)
        self.submit.setEnabled(bool(self.steps))

    def _fill(self, index: int = 0) -> None:
        self.rows.setRowCount(len(self.steps))
        for n, step in enumerate(self.steps):
            row_values(self.rows, n, (f"{n+1}.  {step.name}", duration(step.seconds),
                                      str(len(step.materials)), str(len(step.revisions))))
        self.rows.selectRow(min(index, len(self.steps)-1))
        self._select()

    def _step(self, existing: bool) -> None:
        row = self.rows.currentRow()
        form = StepForm(self, self.data, self.pins, self.steps[row] if existing else None)
        if step := edit(form, form.value):
            if existing:
                self.steps[row] = step
            else:
                self.steps.append(step)
            self._fill(row if existing else len(self.steps)-1)

    def _move(self, direction: int) -> None:
        row = self.rows.currentRow()
        if row >= 0:
            step = self.steps.pop(row)
            if direction:
                self.steps.insert(row+direction, step)
            self._fill(row+direction)

    def value(self) -> tuple[str, tuple[Step, ...]]:
        return clean_name(self.name.text(), "Recipe name"), tuple(self.steps)


class RecipeConfirmation(Form):
    def __init__(self, parent: QWidget, review: RecipeReview, pins: dict[str, str]) -> None:
        super().__init__(parent, "Review recipe changes", 720, 490)
        self.review = review
        self.body.addWidget(label(review.name + ("   ·   New version" if review.publish else "   ·   This job only"),
                                  "section", wrap=True))
        self.body.addWidget(label(self._effect(review.current), wrap=True))
        previous = review.previous.steps if review.previous else ()
        lines = []
        for title, steps in (("Previous", previous), ("Proposed", review.steps)):
            lines.append(f"{title}   ·   {duration(sum(s.seconds for s in steps))} per batch")
            for n, step in enumerate(steps, 1):
                files = ", ".join(pins.get(r, r) for r in step.revisions) or "No files"
                lines.append(f"{n}. {step.name}   ·   {files}")
        self.summary = QPlainTextEdit("\n".join(lines))
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName("Batch time and pinned file revisions")
        self.body.addWidget(self.summary, 1)
        self.others = CheckList()
        self.others.setAccessibleName("Update other planned jobs")
        if review.eligible:
            self.body.addWidget(label("Update other planned jobs", "section"))
            self.body.addWidget(label("Only checked jobs will also receive these steps and file revisions.",
                                      "muted", wrap=True))
            for effect in review.eligible:
                item = QListWidgetItem(self._effect(effect), self.others)
                item.setToolTip(item.text())
                item.setCheckState(Qt.CheckState.Unchecked)
            self.body.addWidget(self.others, 1)
        self.buttons("Publish and apply" if review.publish else "Apply to this job")

    def _effect(self, effect: RecipeEffect) -> str:
        job = effect.job
        text = f"{job.day}   ·   {job.id[:8]}   ·   {job.planned:,} pieces   ·   {job.place}"
        if self.review.tracking:
            price = self.review.currency.display
            if job.estimate_method == "manual":
                text += f"   ·   Manual estimate stays {price(job.estimate_total)}"
            elif job.estimate_method == "calculate":
                text += f"   ·   Estimated {price(job.estimate_total)} → {price(effect.calculated.total)}"
            else:
                text += f"   ·   Potential estimate {price(effect.calculated.total)} (skipped)"
        return text

    def selected(self) -> tuple[str, ...]:
        return tuple(effect.job.id for i, effect in enumerate(self.review.eligible)
                     if self.others.item(i).checkState() == Qt.CheckState.Checked)


class JobRecipeForm(RecipeForm):
    def __init__(self, parent: QWidget, data: Resources, pins: dict[str, str], recipe: Recipe | None,
                 prod: Production, jobs: Jobs, job: Job) -> None:
        super().__init__(parent, data, pins, recipe, title="Edit recipe for job")
        self.prod, self.jobs, self.job = prod, jobs, job
        self.scope = ChoiceBox()
        self.scope.addItems(["This job only", "Save as new version for this job and future jobs"])
        self.scope.setAccessibleName("Apply recipe changes to")
        self.body.insertWidget(1, self.scope)
        if not recipe:
            self.name.setText(job.product_name)
        self.hint.setText("Review the estimate and pinned files before applying. "
                          "A new version can also update selected plans.")
        self.submit.setText("Review changes…")

    def accept(self) -> None:
        try:
            self.result_value = self._apply()
        except CatalogError as exc:
            QMessageBox.warning(self, "Check recipe", str(exc))
            return
        if self.result_value:
            QDialog.accept(self)

    def _apply(self) -> Recipe | None:
        name, steps = self.value()
        publish = self.scope.currentIndex() == 1
        review = self.jobs.call(self, lambda: self.prod.preview_recipe(self.job, name, steps, publish=publish))
        dialog = RecipeConfirmation(self, review, self.pins)
        try:
            if not dialog.exec():
                return None
            selected = dialog.selected()
            return self.jobs.call(self, lambda: self.prod.apply_recipe(review, selected))
        finally:
            dialog.deleteLater()
