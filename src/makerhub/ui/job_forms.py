"""Separate planning, actual entry and confirmation. Historical details use only saved costs."""

from datetime import date
from uuid import uuid4

from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import number, parse
from makerhub.domain.production import Actuals, Balance, Job, JobRecord, Quote, Recipe, Resources, Step, Use, Work, amount
from makerhub.services.production import Production
from makerhub.ui.file_dialogs import Form
from makerhub.ui.jobs import Jobs
from makerhub.ui.recipes import Duration, Inputs, duration, machines
from makerhub.ui.resource_forms import Editor, date_field, decimal, locations
from makerhub.ui.widgets import button, label


def balances_text(changes: tuple[Balance, ...]) -> str:
    lines = []
    for change in changes:
        def show(value: int) -> str:
            return f"{value:,} pieces" if change.unit == "finished" else amount(value, change.unit)
        lines.append(f"{change.item}  ·  {change.location}     {show(change.before)}  →  {show(change.after)}")
    return "\n".join(lines) or "No stock changes."


def pieces(field: QLineEdit, name: str) -> int:
    result = parse(field.text(), 0, name)
    if result is None:
        raise CatalogError(f"Enter {name}. Use 0 for none.")
    return result


class PlanForm(Editor):
    def __init__(self, parent: QWidget, recipe: Recipe, data: Resources, location: str, pins: dict[str, str]) -> None:
        super().__init__(parent, "Plan production", 620, 480)
        self.operation = uuid4().hex
        self.body.addWidget(label(recipe.title, "section", wrap=True))
        self.count = QLineEdit("1")
        self.place = locations(data, location)
        self.day = date_field()
        form = QFormLayout()
        form.addRow("&Planned pieces", self.count)
        form.addRow("&Finished stock location", self.place)
        form.addRow("&Business date", self.day)
        self.body.addLayout(form)
        names = {m.id: m.name for m in data.machines}
        description = []
        for n, step in enumerate(recipe.steps, 1):
            machine = names.get(step.machine, "Manual")
            description.append(f"{n}. {step.name}  ·  {machine}  ·  {duration(step.seconds)}")
            if step.settings:
                description.append(step.settings)
            for part in step.materials:
                profile = data.supply(part.material).profile
                description.append(f"{profile.name}  ·  {amount(part.quantity, profile.unit)} per piece")
            description.extend(pins.get(r, r) for r in step.revisions)
        self.details = QPlainTextEdit("\n".join(description))
        self.details.setAccessibleName("Recipe details")
        self.details.setReadOnly(True)
        self.body.addWidget(self.details)
        self.body.addWidget(label("Planning saves the job. Stock changes only after completion.", "muted"))
        self.buttons("Plan job")

    def value(self) -> tuple[int, str, date]:
        return pieces(self.count, "planned pieces"), self.place.currentData(), self.day.date().toPython()


class ActualStep(QWidget):
    def __init__(self, step: Step, data: Resources, planned: int) -> None:
        super().__init__()
        self.step, self.data = step, data
        layout = QVBoxLayout(self)
        self.machine = machines(data, step.machine)
        self.duration = Duration(step.seconds)
        self.settings = QLineEdit(step.settings)
        self.energy = decimal(None)
        self.energy.setPlaceholderText("Unknown")
        fields = QFormLayout()
        fields.addRow("&Machine", self.machine)
        fields.addRow("Actual &time", self.duration)
        fields.addRow("Actual &settings", self.settings)
        fields.addRow(f"Electricity ({data.currency.code}/kWh)", self.energy)
        layout.addLayout(fields)
        self.machine.currentIndexChanged.connect(self._rate)
        self._rate()
        uses = tuple(Use(p.material, data.supply(p.material).profile.location, p.quantity * planned)
                     for p in step.materials)
        self.inputs = Inputs(data, uses, actual=True)
        layout.addWidget(self.inputs, 1)

    def _rate(self) -> None:
        mid = self.machine.currentData()
        billable = any(m.id == mid and not m.inclusive and not m.archived for m in self.data.machines)
        self.energy.setEnabled(billable)
        if not billable:
            self.energy.clear()
        self.energy.setPlaceholderText("Unknown" if billable else "No separate energy charge")

    def value(self) -> Work:
        return Work(self.step.id, self.machine.currentData() or None, self.duration.value(), self.settings.text(),
                    tuple(self.inputs.items), parse(self.energy.text(), 6, "electricity price"))


def job_text(review: Quote | JobRecord, recipe: Recipe, pins: dict[str, str], places: dict[str, str]) -> str:
    actual, job, currency = review.actuals, review.job, review.currency
    lines = [
        f"{job.product_name}  ·  {job.title}  ·  Job {job.id[:8]}",
        f"{job.day.isoformat()}  ·  {job.place}  ·  Planned {job.planned:,}",
        f"Good {actual.good:,}  ·  Rejected {actual.rejected:,}  ·  Time {duration(sum(w.seconds for w in actual.steps))}",
    ]
    if actual.note:
        lines.append(actual.note)
    if not actual.good:
        lines.append("All pieces rejected. Material use is recorded without adding finished stock.")
    if isinstance(review, Quote):
        lines.extend(("\nSTOCK AFTER COMPLETION", balances_text(review.balances)))
    elif review.correction:
        lines.extend(("\nREVERSED", review.correction))
    each = "Unavailable" if not actual.good else currency.display(review.estimate.unit)
    lines.extend(("\nCOSTS", f"Batch {currency.display(review.estimate.total)}  ·  Per good piece {each}"))
    if review.estimate.missing:
        lines.append("Unknown inputs    " + ", ".join(review.estimate.missing))
    lines.append(f"Labor {currency.display(actual.labor)}  ·  Consumables {currency.display(actual.consumables)}"
                 f"  ·  Other {currency.display(actual.other)}")

    def rate(value: int | None) -> str:
        return f"{number(value, 6, trim=True)} {currency.code}" if value is not None else "Unknown"

    machines_used = iter(review.batch.machines)
    materials = iter(review.batch.materials)
    for n, (step, work) in enumerate(zip(recipe.steps, actual.steps, strict=True), 1):
        lines.append(f"\n{n}. {step.name}  ·  {duration(work.seconds)}")
        if work.machine:
            machine = next(machines_used)
            power = "Unknown" if machine.watts is None else str(machine.watts)
            energy = ("energy included" if machine.includes_energy else
                      f"{power} W  ·  {rate(machine.kwh_rate)}/kWh")
            lines.append(f"{machine.label}  ·  {rate(machine.hourly)}/h  ·  {energy}")
        if work.settings:
            lines.append(work.settings)
        for use in work.uses:
            part = next(materials)
            lines.append(f"{part.label}  ·  {amount(part.quantity, part.price_unit)} from "
                         f"{places.get(use.location, use.location)}  ·  {rate(part.rate)}/{part.price_unit}")
        lines.extend(pins.get(r, r) for r in step.revisions)
    return "\n".join(lines)


class RecordForm(Form):
    def __init__(self, parent: QWidget, text: str, *, review: bool) -> None:
        super().__init__(parent, "Confirm completion" if review else "Production record", 720, 535)
        self.summary = QPlainTextEdit(text)
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName("Job summary")
        self.body.addWidget(self.summary)
        if review:
            self.body.addWidget(label("Confirm actual use and good output. Corrections reverse the entire job.",
                                      "muted", wrap=True))
            self.buttons("Complete job")
        else:
            actions = QHBoxLayout()
            actions.addStretch()
            self.submit = button("Close")
            self.submit.clicked.connect(self.accept)
            actions.addWidget(self.submit)
            self.body.addLayout(actions)


class ReverseJobForm(Editor):
    def __init__(self, parent: QWidget, job: Job, changes: tuple[Balance, ...]) -> None:
        super().__init__(parent, "Reverse entire job", 665, 465)
        self.summary = QPlainTextEdit(f"{job.product_name}  ·  {job.title}  ·  Job {job.id[:8]}\n\n"
                                      f"STOCK AFTER REVERSAL\n{balances_text(changes)}")
        self.summary.setReadOnly(True)
        self.summary.setAccessibleName("Stock after reversal")
        self.body.addWidget(self.summary, 1)
        self.body.addWidget(label("The original job and costs stay in history. If you selected its cost as the "
                                  "product estimate, it stays selected until you change it.", "muted", wrap=True))
        form = QFormLayout()
        self.day = date_field()
        self.reason = QLineEdit()
        form.addRow("&Reversal date", self.day)
        form.addRow("&Reason", self.reason)
        self.body.addLayout(form)
        self.buttons("Reverse job")
        self.submit.setEnabled(False)
        self.reason.textChanged.connect(lambda text: self.submit.setEnabled(bool(text.strip())))

    def value(self) -> tuple[str, date]:
        return self.reason.text().strip(), self.day.date().toPython()


class CompletionForm(Form):
    def __init__(self, parent: QWidget, jobs: Jobs, prod: Production, job: Job, recipe: Recipe,
                 data: Resources, pins: dict[str, str]) -> None:
        super().__init__(parent, "Record actual production", 750, min(625, parent.screen().availableGeometry().height()-65))
        self.jobs, self.prod, self.job, self.recipe = jobs, prod, job, recipe
        self.pins = pins
        self.places = {p.id: p.name for p in data.locations}
        self.body.addWidget(label(f"{job.product_name}  ·  {job.title}  ·  Planned {job.planned:,}  ·  {job.place}",
                                  "muted", wrap=True))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        overview = QWidget()
        form = QFormLayout(overview)
        form.addRow(label("Verify each step’s actual time, settings and quantities. Starting values come from the plan.",
                          "muted", wrap=True))
        self.good, self.rejected = QLineEdit(str(job.planned)), QLineEdit("0")
        self.extras = [decimal(0, data.currency.digits) for _ in range(3)]
        self.digits = data.currency.digits
        self.note = QLineEdit()
        self.note.setPlaceholderText("Required if total output differs from plan")
        form.addRow("&Good pieces", self.good)
        form.addRow("&Rejected pieces", self.rejected)
        for title, field in zip(("Labor", "Consumables", "Other"), self.extras, strict=True):
            form.addRow(f"{title} ({data.currency.code})", field)
        form.addRow("&Note", self.note)
        self.tabs.addTab(overview, "Output and costs")
        self.steps = [ActualStep(s, data, job.planned) for s in recipe.steps]
        for n, page in enumerate(self.steps, 1):
            self.tabs.addTab(page, f"{n}. {page.step.name.replace('&', '&&')}")
        self.buttons("Review completion")

    def value(self) -> Actuals:
        return Actuals(pieces(self.good, "good pieces"),
                       pieces(self.rejected, "rejected pieces"),
                       tuple(s.value() for s in self.steps),
                       *(parse(e.text(), self.digits, "cost") for e in self.extras), self.note.text())

    def accept(self) -> None:
        try:
            actual = self.value()
            review = self.jobs.call(self, lambda: self.prod.preview(self.job.id, actual))
            confirm = RecordForm(self, job_text(review, self.recipe, self.pins, self.places), review=True)
            try:
                if not confirm.exec():
                    return
            finally:
                confirm.deleteLater()
            self.jobs.call(self, lambda: self.prod.complete(self.job.id, actual, expected=review))
        except CatalogError as exc:
            QMessageBox.warning(self, "Check actual production", str(exc))
            return
        super().accept()
