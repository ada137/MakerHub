"""Production queue shared by Library details and the workshop sidebar."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QMessageBox, QVBoxLayout, QWidget

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.production import Job, Recipe
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import TargetProduct, row_values, table
from makerhub.ui.job_forms import CompletionForm, PlanForm, RecordForm, ReverseJobForm, job_text
from makerhub.ui.jobs import Jobs
from makerhub.ui.recipes import RecipeForm
from makerhub.ui.resource_forms import edit
from makerhub.ui.widgets import ChoiceBox, ElidedLabel, button, label


class ProductionPanel(QWidget):
    changed = Signal()

    def __init__(self, jobs: Jobs, catalog: Catalog | None = None) -> None:
        super().__init__()
        self.jobs, self.catalog = jobs, catalog
        self.product: Product | None = None
        self.recipes: tuple[Recipe, ...] = ()
        self.items: tuple[Job, ...] = ()
        self.queue = catalog is None
        body = QVBoxLayout(self)
        body.setContentsMargins(*((23, 22, 23, 16) if self.queue else (14, 14, 14, 14)))
        body.setSpacing(12)
        top = QHBoxLayout()
        body.addLayout(top)
        if self.queue:
            top.addWidget(label("Production", "title"), 1)
            self.pick = button("Choose product…", "primary")
            top.addWidget(self.pick)
            self.pick.clicked.connect(self._pick)
            body.addWidget(label("Choose a product to create a recipe or plan a job. "
                                 "Select a planned job to enter actual usage and output.",
                                 "muted", wrap=True))
        else:
            top.addWidget(label("Recipe"))
            self.versions = ChoiceBox()
            self.versions.setAccessibleName("Recipe version")
            self.versions.setMinimumWidth(95)
            self.versions.setSizeAdjustPolicy(ChoiceBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            top.addWidget(self.versions, 1)
            self.add = button("New recipe…")
            self.version = button("New version…")
            self.plan = button("Plan job…", "primary")
            self.add.clicked.connect(lambda: self._recipe(False))
            self.version.clicked.connect(lambda: self._recipe(True))
            self.plan.clicked.connect(self._plan)
            for control in (self.add, self.version, self.plan):
                top.addWidget(control)
        self.count = label("", "muted", wrap=True)
        body.addWidget(self.count)
        self.rows = table(("Product / recipe" if self.queue else "Recipe", "Date", "State", "Planned",
                           "Good", "Rejected"), "Production jobs")
        for column, width in enumerate((119, 111, 89, 87, 92), 1):
            self.rows.setColumnWidth(column, width)
        self.rows.itemSelectionChanged.connect(self._selection)
        self.rows.cellActivated.connect(lambda *_: self._open())
        body.addWidget(self.rows, 1)
        self.info = ElidedLabel("muted")
        body.addWidget(self.info)
        bottom = QHBoxLayout()
        self.reverse = button("Reverse job…")
        self.reverse.clicked.connect(self._reverse)
        bottom.addWidget(self.reverse)
        bottom.addStretch()
        self.estimate = button("Use as estimate…")
        self.estimate.clicked.connect(self._estimate)
        bottom.addWidget(self.estimate)
        self.open = button("Complete…", "primary")
        self.open.clicked.connect(self._open)
        bottom.addWidget(self.open)
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        body.addWidget(self.error)
        body.addLayout(bottom)

    def start(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self._load()

    def display(self, product: Product) -> None:
        self.product = product
        self._load()

    def detach(self) -> None:
        self.catalog = None
        self.items = ()
        self.rows.setRowCount(0)
        self.info.display("")

    def _fail(self, exc: CatalogError) -> None:
        self.error.setText(str(exc))
        self.error.show()

    def _load(self, selected: str = "", version: str = "") -> None:
        self.error.hide()
        prod = self.catalog.production
        pid = self.product.id if self.product else None
        if not selected and self.current:
            selected = self.current.id
        try:
            if pid:
                version = version or self.versions.currentData()
                self.recipes = self.jobs.call(self, lambda: prod.recipes(pid))
                self.versions.clear()
                for recipe in self.recipes:
                    self.versions.addItem(recipe.title, recipe.id)
                self.versions.setCurrentIndex(max(0, self.versions.findData(version)))
                active = self.product.archived_at is None
                self.add.setEnabled(active)
                self.plan.setEnabled(active and bool(self.recipes))
                self.version.setEnabled(self.plan.isEnabled())
            self.items = self.jobs.call(self, lambda: prod.jobs(pid))
        except CatalogError as exc:
            self._fail(exc)
            self.items = ()
        planned = sum(job.sheet is None for job in self.items)
        self.count.setText(f"Planned {planned:,}    ·    All jobs {len(self.items):,}" if self.items else
                           "No jobs yet. Plan the first job from a saved recipe.")
        self.rows.blockSignals(True)
        self.rows.setRowCount(len(self.items))
        index = 0
        for n, job in enumerate(self.items):
            if job.id == selected:
                index = n
            title = f"{job.product_name}  ·  {job.title}" if self.queue else job.title
            row_values(self.rows, n, (title, job.day.isoformat(), job.state, str(job.planned),
                                      str(job.good) if job.sheet else "—", str(job.rejected) if job.sheet else "—"))
        if self.items:
            self.rows.selectRow(index)
        self.rows.blockSignals(False)
        self._selection()

    @property
    def current(self) -> Job | None:
        n = self.rows.currentRow()
        return self.items[n] if 0 <= n < len(self.items) else None

    def _selection(self) -> None:
        job = self.current
        self.info.display(f"Job {job.id[:8]}    ·    {job.place}    ·    {job.title}" if job else "")
        self.open.setEnabled(bool(job))
        self.open.setText("View record…" if job and job.sheet else "Complete…")
        self.reverse.setEnabled(bool(job and job.sheet and not job.reversed))
        self.estimate.setEnabled(self.reverse.isEnabled() and bool(job.good))

    def _refresh(self, selected: str = "", version: str = "") -> None:
        self._load(selected, version)
        self.changed.emit()

    def _pick(self) -> None:
        picker = TargetProduct(self, self.catalog, self.jobs, None, "Choose product for production")
        if picker.exec() and picker.selected:
            product = picker.selected
            dialog = QDialog(self)
            dialog.setWindowTitle("Production for product")
            dialog.resize(830, 540)
            body = QVBoxLayout(dialog)
            body.addWidget(label(f"{product.display_id}   ·   {product.metadata.name}", "section", wrap=True))
            panel = ProductionPanel(self.jobs, self.catalog)
            body.addWidget(panel, 1)
            panel.display(product)
            panel.changed.connect(self._refresh)
            close = button("Close")
            close.clicked.connect(dialog.accept)
            body.addWidget(close)
            dialog.exec()
            dialog.deleteLater()
        picker.deleteLater()

    def _recipe(self, existing: bool) -> None:
        prod, pid = self.catalog.production, self.product.id
        try:
            data, pins = self.jobs.call(self, lambda: (prod.resources(), prod.pins(pid)))
            previous = self.recipes[self.versions.currentIndex()] if existing else None
            dialog = RecipeForm(self, data, pins, previous)
            saved = edit(dialog, dialog.value, self.jobs, lambda value: prod.save_recipe(pid, *value))
            if saved:
                self._refresh(version=saved.id)
        except CatalogError as exc:
            self._fail(exc)

    def _plan(self) -> None:
        prod, pid = self.catalog.production, self.product.id
        recipe = self.recipes[self.versions.currentIndex()]
        try:
            data, default, pins = self.jobs.call(self, lambda: (
                prod.resources(), self.catalog.workshop.stock(pid).default, prod.pins(pid, include_archived=True)))
            dialog = PlanForm(self, recipe, data, default, pins)
            token = dialog.operation
            job = edit(dialog, dialog.value, self.jobs, lambda v: prod.schedule(recipe.id, *v, operation=token))
            if job:
                self._refresh(job.id)
        except CatalogError as exc:
            self._fail(exc)

    def _open(self) -> None:
        job = self.current
        if not job:
            return
        prod = self.catalog.production
        try:
            data, pins = self.jobs.call(self, lambda: (prod.resources(), prod.pins(job.product, include_archived=True)))
            if job.sheet:
                record = self.jobs.call(self, lambda: prod.record(job.id))
                text = job_text(record, record.recipe, pins, {p.id: p.name for p in data.locations})
                dialog = RecordForm(self, text, review=False)
                dialog.exec()
            else:
                recipe = self.jobs.call(self, lambda: prod.recipe(job.recipe))
                dialog = CompletionForm(self, self.jobs, prod, job, recipe, data, pins)
                if dialog.exec():
                    self._refresh(job.id)
            dialog.deleteLater()
        except CatalogError as exc:
            self._fail(exc)

    def _reverse(self) -> None:
        job = self.current
        prod = self.catalog.production
        try:
            review = self.jobs.call(self, lambda: prod.reverse_preview(job.id))
            dialog = ReverseJobForm(self, job, review)
            saved = edit(dialog, dialog.value, self.jobs,
                         lambda v: prod.reverse(job.id, v[0], day=v[1], expected=review))
            if saved:
                self._refresh(job.id)
        except CatalogError as exc:
            self._fail(exc)

    def _estimate(self) -> None:
        job = self.current
        prod = self.catalog.production
        try:
            record = self.jobs.call(self, lambda: prod.record(job.id))
            if record.estimate.unit is None:
                raise CatalogError("Missing prices. This job has no unit cost.")
            price = record.currency.display(record.estimate.unit)
            if QMessageBox.question(self, "Use job estimate?",
                    f"Select {price} per piece for {job.product_name}? This replaces the selected estimate. "
                    "The manual cost and sale price are retained.",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                    QMessageBox.StandardButton.Cancel) == QMessageBox.StandardButton.Yes:
                self.jobs.call(self, lambda: prod.use_estimate(job.id))
                self._refresh(job.id)
        except CatalogError as exc:
            self._fail(exc)
