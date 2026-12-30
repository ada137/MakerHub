"""Separate planning, actual entry and confirmation. Historical details use only saved costs."""

from dataclasses import replace
from datetime import date
from uuid import uuid4

from PySide6.QtWidgets import (
    QFormLayout, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit, QTabWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import number, parse
from makerhub.domain.job_costs import planned_cost
from makerhub.domain.production import (
    Actuals, Balance, Job, JobRecord, Plan, ProductionSettings, Quote, Recipe, Resources, Step, Use, Work,
    amount, cost_source,
)
from makerhub.services.production import Production
from makerhub.ui.file_dialogs import Form
from makerhub.ui.jobs import Jobs
from makerhub.ui.production_costs import methods, totals
from makerhub.ui.recipes import Duration, Inputs, duration, machines
from makerhub.ui.resource_forms import Editor, date_field, decimal, locations
from makerhub.ui.widgets import ChoiceBox, button, label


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
    def __init__(self, parent: QWidget, product: str, recipes: tuple[Recipe, ...], data: Resources,
                 location: str, pins: dict[str, str], selected: str | None, job: Job | None,
                 rules: ProductionSettings, *, name: str) -> None:
        super().__init__(parent, "Edit job" if job else "Plan job", 640,
                         min(600, parent.screen().availableGeometry().height()-65))
        changed = job is not None and product != job.product
        caption = (f"{job.product_name}  →  {name}  ·  Choose a new recipe and estimate if needed."
                   if changed else name)
        self.body.addWidget(label(caption, "muted", wrap=True))
        self.operation = uuid4().hex
        self.job, self.product, self.data, self.pins = job, product, data, pins
        self.recipes = {recipe.id: recipe for recipe in recipes}
        self.rules = rules
        self.version = ChoiceBox()
        self.version.addItem("No recipe", None)
        for recipe in recipes:
            self.version.addItem(recipe.title, recipe.id)
        self.version.setCurrentIndex(max(0, self.version.findData(selected)))
        self.count = QLineEdit(str(job.planned) if job else "1")
        self.place = locations(data, location)
        self.place.setEnabled(not job or not job.posted)
        self.day = date_field()
        self.notes = QLineEdit(job.notes if job else "")
        if job:
            self.day.setDate(job.day)
        form = QFormLayout()
        form.addRow("&Planned pieces", self.count)
        form.addRow("&Finished stock location", self.place)
        form.addRow("&Business date", self.day)
        form.addRow("&Recipe", self.version)
        form.addRow("&Notes", self.notes)
        required = not job and rules.require_estimate and rules.track_costs
        self.cost = methods(skip=not required)
        self.total = decimal(job.estimate_total if job and not changed and job.estimate_method == "manual" else None,
                             data.currency.digits)
        if rules.track_costs:
            self.cost.setCurrentIndex(self.cost.findData(job.estimate_method if job and not changed
                                                        else "calculate" if required else "skip"))
            form.addRow("&Estimate", self.cost)
            form.addRow(f"Estimated batch ({data.currency.code})", self.total)
            self.cost.currentIndexChanged.connect(self._details)
            self.total.textChanged.connect(self._details)
        self.body.addLayout(form)
        self.details = QPlainTextEdit()
        self.details.setAccessibleName("Recipe details")
        self.details.setReadOnly(True)
        self.body.addWidget(self.details)
        self.version.currentIndexChanged.connect(self._details)
        self.count.textChanged.connect(self._details)
        self._details()
        self.body.addWidget(label("Accepted pieces enter inventory each time you save progress.", "muted", wrap=True))
        self.buttons("Save changes" if job else "Plan job")

    def _details(self) -> None:
        names = {m.id: m.name for m in self.data.machines}
        description = []
        recipe = self.recipes.get(self.version.currentData())
        try:
            count = pieces(self.count, "planned pieces")
        except CatalogError:
            count = 0
        for n, step in enumerate(recipe.steps if recipe else (), 1):
            machine = names.get(step.machine, "Manual")
            description.append(f"{n}. {step.name}  ·  {machine}  ·  {duration(step.seconds)} per batch")
            if step.settings:
                description.append(step.settings)
            for part in step.materials:
                profile = self.data.supply(part.material).profile
                description.append(f"{profile.name}  ·  {amount(part.quantity, profile.unit)} per piece"
                                   f"  ·  {amount(part.quantity * count, profile.unit)} planned")
            description.extend(self.pins.get(r, r) for r in step.revisions)
        if not recipe:
            description.append("Add details later. You can attach a recipe or record actual inputs at completion.")
        if self.rules.track_costs:
            manual = self.cost.currentData() == "manual"
            self.total.setEnabled(manual)
            try:
                if self.cost.currentData() == "calculate":
                    result = planned_cost(self.data, recipe, count)
                    description.insert(0, "Estimated   ·   " + totals(self.data.currency, result, count))
                    if result.missing:
                        description.append("Missing    " + ", ".join(result.missing))
                elif manual:
                    value = parse(self.total.text(), self.data.currency.digits, "estimate")
                    description.insert(0, "Estimated batch   ·   " + self.data.currency.display(value))
            except CatalogError as exc:
                description.insert(0, str(exc))
        self.details.setPlainText("\n".join(description))

    def value(self) -> Plan:
        count = pieces(self.count, "planned pieces")
        method = self.cost.currentData() if self.rules.track_costs else "skip"
        total = parse(self.total.text(), self.data.currency.digits, "estimate") if method == "manual" else None
        result = Plan(self.product, count, self.place.currentData(), self.day.date().toPython(),
                      self.version.currentData(), self.notes.text(), method, total)
        result.validate()
        if self.job and self.job.recipe and self.job.recipe != result.recipe:
            if QMessageBox.question(self, "Replace job recipe?",
                    "This replaces the selected job’s steps and pinned files. The earlier version stays intact.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                raise CatalogError("The recipe has not changed.")
        if self.job and count < min(self.job.planned, self.job.accepted):
            if QMessageBox.question(self, "Lower the target?",
                    f"{self.job.accepted:,} already accepted. Lower the target to {count:,} and keep all output?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                raise CatalogError("The target has not changed.")
        return result


class ActualStep(QWidget):
    def __init__(self, step: Step, data: Resources, planned: int, tracking: bool) -> None:
        super().__init__()
        self.step, self.data = step, data
        self.calculate = tracking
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
        if tracking:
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
        self.energy.setEnabled(self.calculate and billable)
        if not billable:
            self.energy.clear()
        self.energy.setPlaceholderText("Unknown" if billable else "No separate energy charge")

    def set_calculation(self, enabled: bool) -> None:
        self.calculate = enabled
        self._rate()

    def value(self) -> Work:
        energy = parse(self.energy.text(), 6, "electricity price") if self.calculate else None
        return Work(self.step.id, self.machine.currentData() or None, self.duration.value(), self.settings.text(),
                    tuple(self.inputs.items), energy)


def job_text(review: Quote | JobRecord, recipe: Recipe | None, pins: dict[str, str],
             places: dict[str, str], *, tracking: bool = True) -> str:
    actual, job, currency = review.actuals, review.job, review.currency
    lines = [
        f"{job.product_name}  ·  {job.title}  ·  Job {job.id[:8]}",
        f"Completion {review.day.isoformat()}  ·  {job.place}  ·  Planned {job.planned:,}",
        f"Accepted {actual.good:,}  ·  Rejected {actual.rejected:,}  ·  Time {duration(sum(w.seconds for w in actual.steps))}",
    ]
    if job.notes:
        lines.append("Plan notes    " + job.notes)
    if actual.note:
        lines.append(actual.note)
    if not actual.good:
        lines.append("All pieces rejected. Material use is recorded without adding finished stock.")
    if isinstance(review, Quote):
        delta = actual.good - job.accepted
        lines.append(f"Finished stock change {delta:+,} at {job.place}")
        if delta < 0:
            lines.append(f"Confirm correction of {-delta:,} pieces. Sales are unchanged.")
        lines.extend(("\nSTOCK AFTER COMPLETION", balances_text(review.balances)))
    elif review.correction:
        lines.extend(("\nREVERSED", review.correction))
    if tracking:
        source = review.source if isinstance(review, JobRecord) else cost_source(review.estimate, actual.manual_total)
        lines.extend(("\nCOSTS", f"{source}   ·   {totals(currency, review.estimate, actual.good)}"))
        if job.estimate_total is not None:
            lines.append("Estimated at planning   ·   " + currency.display(job.estimate_total))
        if review.estimate.missing:
            lines.append("Unknown inputs    " + ", ".join(review.estimate.missing))
        if isinstance(review, JobRecord) and review.history:
            lines.append("At completion   ·   " + totals(currency, review.original, actual.good))
            for change in review.history:
                lines.append(f"{change.day}   ·   {change.source}   ·   {change.reason}   ·   "
                             + totals(currency, change.estimate, actual.good))
        if actual.method != "skip":
            lines.append(f"Labor {currency.display(actual.labor)}  ·  Consumables {currency.display(actual.consumables)}"
                         f"  ·  Other {currency.display(actual.other)}")

    def rate(value: int | None) -> str:
        return f"{number(value, 6, trim=True)} {currency.code}" if value is not None else "Unknown"

    machines_used = iter(review.batch.machines)
    materials = iter(review.batch.materials)
    steps = recipe.steps if recipe else tuple(Step("Actual inputs") for _ in actual.steps)
    for n, (step, work) in enumerate(zip(steps, actual.steps, strict=True), 1):
        lines.append(f"\n{n}. {step.name}  ·  {duration(work.seconds)}")
        if work.machine and not work.seconds:
            lines.append("Machine time unavailable")
        if work.machine and work.seconds:
            machine = next(machines_used)
            power = "Unknown" if machine.watts is None else str(machine.watts)
            energy = ("energy included" if machine.includes_energy else
                      f"{power} W  ·  {rate(machine.kwh_rate)}/kWh")
            lines.append(f"{machine.label}  ·  {rate(machine.hourly)}/h  ·  {energy}"
                         if tracking and actual.method != "skip" else machine.label)
        if work.settings:
            lines.append(work.settings)
        for use in work.uses:
            part = next(materials)
            lines.append(f"{part.label}  ·  {amount(part.quantity, part.price_unit)} from "
                         f"{places.get(use.location, use.location)}" +
                         (f"  ·  {rate(part.rate)}/{part.price_unit}" if tracking and actual.method != "skip" else ""))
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
            self.body.addWidget(label("Confirm actual use and accepted output. Corrections reverse the entire job.",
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
    def __init__(self, parent: QWidget, jobs: Jobs, prod: Production, job: Job | Plan, recipe: Recipe | None,
                 data: Resources, pins: dict[str, str], rules: ProductionSettings, *, early: bool = False,
                 name: str = "") -> None:
        super().__init__(parent, "Record actual production", 750, min(625, parent.screen().availableGeometry().height()-65))
        self.jobs, self.prod, self.job, self.recipe = jobs, prod, job, recipe
        self.pins = pins
        self.places = {p.id: p.name for p in data.locations}
        self.operation = uuid4().hex
        self.rules = rules
        title = (f"{job.product_name}  ·  {job.title}  ·  Planned {job.planned:,}  ·  {job.place}"
                 if isinstance(job, Job) else f"Record production   ·   {name}")
        self.body.addWidget(label(title, "muted", wrap=True))
        self.tabs = QTabWidget()
        self.body.addWidget(self.tabs, 1)
        overview = QWidget()
        form = QFormLayout(overview)
        self.day = date_field()
        if isinstance(job, Plan):
            self.place = locations(data, job.location)
            form.addRow("&Business date", self.day)
            form.addRow("Stock &location", self.place)
            self.good, self.rejected = QLineEdit(), QLineEdit("0")
        else:
            form.addRow(label("Verify actual time and quantities. Input suggestions use the original target."
                              if recipe else "Record material use and duration under Actual inputs.",
                              "muted", wrap=True))
            form.addRow("Completion &date", self.day)
            self.good, self.rejected = QLineEdit(str(job.accepted)), QLineEdit(str(job.rejected or 0))
        self.digits = data.currency.digits
        self.note = QLineEdit("Enough pieces made" if early else "")
        self.note.setPlaceholderText("Required if accepted pieces differ from plan" if isinstance(job, Job)
                                     else "Required for an all-reject batch")
        form.addRow("&Accepted pieces", self.good)
        form.addRow("&Rejected pieces", self.rejected)
        form.addRow("&Reason or note", self.note)
        self.tabs.addTab(overview, "Output")
        self.extras = [decimal(0, self.digits) for _ in range(3)]
        self.method = methods()
        self.total = decimal(None, self.digits)
        if rules.track_costs:
            pricing = QWidget()
            prices = QFormLayout(pricing)
            prices.addRow("&Cost source", self.method)
            prices.addRow(f"Batch cost ({data.currency.code})", self.total)
            for title, field in zip(("Labor", "Consumables", "Other"), self.extras, strict=True):
                prices.addRow(f"{title} ({data.currency.code})", field)
            prices.addRow(label("A manual batch cost includes waste and replaces the calculated total. "
                                "Use a manual zero for a free batch.", "muted", wrap=True))
            self.tabs.addTab(pricing, "Costs")
            self.method.currentIndexChanged.connect(self._cost_fields)
        steps = recipe.steps if recipe else (Step("Actual inputs"),)
        self.steps = [ActualStep(s, data, job.planned, rules.track_costs) for s in steps]
        for n, page in enumerate(self.steps, 1):
            self.tabs.insertTab(n, page, f"{n}. {page.step.name.replace('&', '&&')}" if recipe else "Actual inputs")
        self._cost_fields()
        self.buttons("Review completion")

    def _cost_fields(self) -> None:
        method = self.method.currentData() if self.rules.track_costs else "skip"
        self.total.setEnabled(method == "manual")
        for field in self.extras:
            field.setEnabled(method == "calculate")
        for step in self.steps:
            step.set_calculation(method == "calculate")

    def value(self) -> Actuals:
        method = self.method.currentData() if self.rules.track_costs else "skip"
        work = tuple(s.value() for s in self.steps)
        if not self.recipe and work == (Work("", None, 0),):
            work = ()
        total = parse(self.total.text(), self.digits, "batch cost") if method == "manual" else None
        extras = (tuple(parse(e.text(), self.digits, "cost") for e in self.extras)
                  if method == "calculate" else (0, 0, 0))
        return Actuals(pieces(self.good, "accepted pieces"), pieces(self.rejected, "rejected pieces"),
                       work, *extras, self.note.text(), method, total)

    def accept(self) -> None:
        try:
            actual = self.value()
            if isinstance(self.job, Plan):
                plan = replace(self.job, day=self.day.date().toPython(), location=self.place.currentData(),
                               planned=actual.good or actual.rejected or 1)
                review = self.jobs.call(self, lambda: self.prod.direct(plan, actual, operation=self.operation))
            else:
                day = self.day.date().toPython()
                review = self.jobs.call(self, lambda: self.prod.preview(self.job.id, actual, day=day))
                if review.job != self.job:
                    raise CatalogError("This job changed. Reopen it before completing.")
            text = job_text(review, self.recipe, self.pins, self.places, tracking=review.tracking)
            confirm = RecordForm(self, text, review=True)
            try:
                if not confirm.exec():
                    return
            finally:
                confirm.deleteLater()
            self.jobs.call(self, lambda: self.prod.complete(review.job.id, actual, expected=review))
        except CatalogError as exc:
            QMessageBox.warning(self, "Check actual production", str(exc))
            return
        super().accept()
