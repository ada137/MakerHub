"""Library preferences and cost controls shared by production forms."""

from dataclasses import astuple
from uuid import uuid4

from PySide6.QtWidgets import QCheckBox, QFormLayout, QLineEdit, QMessageBox, QWidget

from makerhub.domain.catalog import CatalogError
from makerhub.domain.costing import Currency, Estimate, parse
from makerhub.domain.production import CostReview, JobRecord, ProductionSettings
from makerhub.services.production import Production
from makerhub.ui.file_dialogs import Form
from makerhub.ui.jobs import Jobs
from makerhub.ui.resource_forms import Editor, date_field, decimal
from makerhub.ui.widgets import ChoiceBox, label


class ProductionPreferences(Editor):
    def __init__(self, parent: QWidget, rules: ProductionSettings) -> None:
        super().__init__(parent, "Production settings", 535, 430)
        self.body.addWidget(label("Production in this library", "section"))
        self.fields = []
        titles = ("Require a recipe to plan a job", "Track production costs",
                  "Require an estimated cost to plan a job", "Require material consumption on completion",
                  "Require production time on completion", "Allow recording production without planning")
        for title, checked in zip(titles, astuple(rules), strict=True):
            option = QCheckBox(title)
            option.setChecked(checked)
            self.fields.append(option)
            self.body.addWidget(option)
        self.fields[2].setEnabled(rules.track_costs)
        self.fields[1].toggled.connect(self.fields[2].setEnabled)
        self.body.addWidget(label("Planning rules apply to new plans. Turning off tracking keeps previous prices "
                                  "and pauses the estimate requirement. New batches stay unpriced.",
                                  "muted", wrap=True))
        self.buttons("Save settings")

    def value(self) -> ProductionSettings:
        return ProductionSettings(*(item.isChecked() for item in self.fields))


def methods(*, skip: bool = True) -> ChoiceBox:
    choice = ChoiceBox()
    choice.addItem("Calculate from recorded inputs", "calculate")
    choice.addItem("Enter batch cost", "manual")
    if skip:
        choice.addItem("Skip for now", "skip")
    return choice


def totals(currency: Currency, result: Estimate, accepted: int) -> str:
    each = currency.display(result.unit) if accepted else "Unavailable"
    return f"Batch {currency.display(result.total)}   ·   Per accepted piece {each}"


class CostAdjustment(Form):
    def __init__(self, parent: QWidget, jobs: Jobs, prod: Production, saved: JobRecord) -> None:
        super().__init__(parent, "Production cost", 570, 405)
        self.jobs, self.prod, self.saved = jobs, prod, saved
        self.operation = uuid4().hex
        self.body.addWidget(label(saved.job.product_name + "   ·   " + saved.job.summary, "section", wrap=True))
        self.body.addWidget(label("Current    " + totals(saved.currency, saved.estimate, saved.job.accepted),
                                  "muted", wrap=True))
        form = QFormLayout()
        self.method = methods(skip=False)
        self.method.setCurrentIndex(1)
        self.total = decimal(saved.estimate.total, saved.currency.digits)
        self.reason = QLineEdit()
        self.day = date_field()
        form.addRow("&Source", self.method)
        form.addRow(f"&Batch ({saved.currency.code})", self.total)
        form.addRow("&Reason", self.reason)
        form.addRow("&Date", self.day)
        self.method.currentIndexChanged.connect(lambda: self.total.setEnabled(self.method.currentData() == "manual"))
        self.body.addLayout(form)
        self.body.addWidget(label("Calculation uses recorded quantities and times with current profile rates. "
                                  "A manual total replaces the calculated amount. Previous revisions are kept.",
                                  "muted", wrap=True))
        self.buttons("Review cost")

    def accept(self) -> None:
        try:
            total = None
            if self.method.currentData() == "manual":
                total = parse(self.total.text(), self.saved.currency.digits, "batch cost")
                if total is None:
                    raise CatalogError("Enter a batch cost, including 0 if appropriate.")
            reason, day = self.reason.text(), self.day.date().toPython()
            review = self.jobs.call(self, lambda: self.prod.preview_cost(
                self.saved.job.id, total, reason, day=day, operation=self.operation))
            if review.previous != self.saved:
                raise CatalogError("The record changed. Reopen this job.")
            if not self._confirm(review):
                return
            self.jobs.call(self, lambda: self.prod.adjust_cost(review))
        except CatalogError as exc:
            QMessageBox.warning(self, "Check costs", str(exc))
            return
        super().accept()

    def _confirm(self, review: CostReview) -> bool:
        unit, accepted = self.saved.currency, self.saved.job.accepted
        summary = (f"Old    {totals(unit, self.saved.estimate, accepted)}\n"
                   f"New    {totals(unit, review.result, accepted)}\n\n"
                   "Stock, sales and previously adopted estimates stay unchanged.")
        buttons = QMessageBox.StandardButton
        return QMessageBox.question(self, "Save this cost revision?", summary, buttons.Yes | buttons.Cancel,
                                    buttons.Cancel) == buttons.Yes
