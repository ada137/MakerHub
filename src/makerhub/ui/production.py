"""Shared production list, selection and actions for the sidebar and product detail."""

from PySide6.QtCore import QModelIndex, Qt, Signal
from PySide6.QtGui import QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QBoxLayout, QDialog, QHBoxLayout, QInputDialog, QLineEdit, QMenu, QMessageBox,
    QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.production import Job, Plan, ProductionSettings, Progress, Recipe, recipe_draft
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import TargetProduct, row_values, table
from makerhub.ui.job_forms import CompletionForm, PlanForm, RecordForm, ReverseJobForm, job_text, pieces
from makerhub.ui.jobs import Jobs
from makerhub.ui.production_costs import CostAdjustment
from makerhub.ui.recipes import JobRecipeForm, RecipeForm
from makerhub.ui.resource_forms import edit
from makerhub.ui.widgets import ChoiceBox, ElidedLabel, button, label

Buttons = QMessageBox.StandardButton


class ProgressBar(QStyledItemDelegate):
    """Keep the text in the model for keyboard and assistive technology users."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        super().paint(painter, option, index)
        rect = option.rect.adjusted(9, option.rect.height()-6, -9, -3)
        ink = option.palette.accent()
        painter.save()
        painter.setOpacity(0.24)
        painter.fillRect(rect, ink)
        painter.setOpacity(1)
        rect.setWidth(rect.width() * int(index.data().rstrip("%")) // 100)
        painter.fillRect(rect, ink)
        painter.restore()


class ProductionPanel(QWidget):
    changed = Signal()

    def __init__(self, jobs: Jobs, catalog: Catalog | None = None) -> None:
        super().__init__()
        self.jobs, self.catalog = jobs, catalog
        self.product: Product | None = None
        self.recipes: tuple[Recipe, ...] = ()
        self.items: tuple[Job, ...] = ()
        self._selected: Job | None = None
        self.queue = catalog is None
        self.rules = ProductionSettings()
        body = QVBoxLayout(self)
        body.setContentsMargins(*((23, 22, 23, 16) if self.queue else (14, 14, 14, 14)))
        body.setSpacing(10)
        top = QHBoxLayout()
        body.addLayout(top)
        if self.queue:
            top.addWidget(label("Production", "title"), 1)
            self.pick = button("Choose product…")
            top.addWidget(self.pick)
            self.pick.clicked.connect(self._pick)
        else:
            top.addWidget(label("Recipe"))
            self.versions = ChoiceBox()
            self.versions.setAccessibleName("Recipe version")
            self.versions.setMinimumWidth(95)
            self.versions.setSizeAdjustPolicy(ChoiceBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            top.addWidget(self.versions, 1)
            self.add = button("New recipe…")
            self.version = button("New version…")
            self.add.clicked.connect(lambda: self._recipe(False))
            self.version.clicked.connect(lambda: self._recipe(True))
            top.addWidget(self.add)
            top.addWidget(self.version)
        self.plan = button("Plan job…", "primary")
        self.plan.clicked.connect(lambda: self._plan())
        top.addWidget(self.plan)
        self.direct = button("Record production…")
        self.direct.clicked.connect(self._direct)
        filters = QHBoxLayout()
        filters.addWidget(self.direct)
        self.count = ElidedLabel("muted")
        filters.addWidget(self.count, 1)
        filters.addWidget(label("Show"))
        self.filter = ChoiceBox()
        self.filter.setAccessibleName("Show production jobs")
        self.filter.addItems(["Active jobs", "Planned", "In progress", "Completed", "Cancelled",
                              "Reversed", "Archived", "All jobs"])
        self.filter.currentIndexChanged.connect(self._filter)
        self._shown = "Active jobs"
        filters.addWidget(self.filter)
        body.addLayout(filters)
        self.rows = table(("Product" if self.queue else "Recipe", "Date", "Status", "Progress",
                           "Accepted", "Rejected"), "Production jobs")
        for column, width in enumerate((111, 121, 100, 112, 90), 1):
            self.rows.setColumnWidth(column, width)
        self.rows.setItemDelegateForColumn(3, ProgressBar(self.rows))
        self.rows.currentCellChanged.connect(self._selection)
        self.rows.cellActivated.connect(lambda *_: self._open())
        body.addWidget(self.rows, 1)
        self.info = ElidedLabel("section")
        body.addWidget(self.info)
        self.controls = QBoxLayout(QBoxLayout.Direction.TopToBottom)
        line = QHBoxLayout()
        self.controls.addLayout(line)
        self.count_fields = []
        self.accepted, self.rejected = QLineEdit(), QLineEdit()
        for title, field in (("&Accepted", self.accepted), ("&Rejected", self.rejected)):
            caption = label(title)
            caption.setBuddy(field)
            field.setAccessibleName(title[1:] + " total so far")
            field.setMaximumWidth(105)
            self.count_fields.extend((caption, field))
            line.addWidget(caption)
            line.addWidget(field)
            field.textChanged.connect(self._preview)
        self.save = button("Save progress", "primary")
        self.save.clicked.connect(lambda: self._save())
        self.early = button("Finish early…")
        self.early.clicked.connect(lambda: self._open(early=True))
        self.open = button("Complete…")
        self.open.clicked.connect(lambda: self._open())
        line.addWidget(self.save)
        finish = QHBoxLayout()
        self.controls.addLayout(finish)
        finish.addStretch()
        finish.addWidget(self.early)
        finish.addWidget(self.open)
        body.addLayout(self.controls)
        self.preview = ElidedLabel("muted")
        body.addWidget(self.preview)
        actions = QHBoxLayout()
        self.modify = button("Edit job…")
        self.modify.clicked.connect(lambda: self._plan(self.current))
        self.edit_recipe = button("Edit recipe…")
        self.edit_recipe.clicked.connect(self._edit_recipe)
        self.save_recipe = button("Save as recipe…")
        self.save_recipe.clicked.connect(self._save_recipe)
        self.start_job = button("Start")
        finish.insertWidget(1, self.start_job)
        self.start_job.clicked.connect(lambda: self._transition("start"))
        self.duplicate = button("Duplicate")
        self.duplicate.clicked.connect(self._duplicate)
        self.restore = button("Restore")
        self.restore.clicked.connect(lambda: self._transition("restore"))
        self.reverse = button("Reverse job…")
        self.reverse.clicked.connect(self._reverse)
        self.estimate = button("Use as estimate…")
        self.estimate.clicked.connect(self._estimate)
        self.cost = button("Add cost…")
        self.cost.clicked.connect(self._cost)
        self.more = button("More actions")
        menu = QMenu(self.more)
        self.reassign = menu.addAction("Change product…", lambda: self._plan(self.current, change_product=True))
        self.cancel = menu.addAction("Cancel job…", self._cancel)
        self.delete = menu.addAction("Delete job…", self._delete)
        self.more.setMenu(menu)
        line.addWidget(self.cost)
        line.addWidget(self.estimate)
        line.addStretch()
        for control in (self.modify, self.edit_recipe, self.restore, self.duplicate, self.save_recipe, self.reverse):
            actions.addWidget(control)
        actions.addStretch()
        actions.addWidget(self.more)
        body.addLayout(actions)
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        body.addWidget(self.error)
        self._display(None)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        narrow = self.width() < 670
        self.controls.setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        if self.rows.isColumnHidden(1) != narrow:
            self.rows.setColumnHidden(1, narrow)
            for column, width in enumerate((116, 87, 87, 87) if narrow else (121, 100, 112, 90), 2):
                self.rows.setColumnWidth(column, width)

    def start(self, catalog: Catalog) -> None:
        self.catalog = catalog
        if self._leave():
            self._load()

    def display(self, product: Product) -> None:
        self.product = product
        if self._leave():
            self._load()

    def detach(self) -> None:
        self.catalog = None
        self.items = ()
        self._display(None)
        self.rows.setRowCount(0)
        self._set_filter("Active jobs")

    def _fail(self, exc: CatalogError) -> None:
        self.error.setText(str(exc))
        self.error.show()

    def _set_filter(self, value: str) -> None:
        self.filter.blockSignals(True)
        self.filter.setCurrentText(value)
        self.filter.blockSignals(False)
        self._shown = value

    def _filter(self) -> None:
        value = self.filter.currentText()
        if self._leave():
            self._set_filter(value)
            self._load()
        else:
            self._set_filter(self._shown)

    def _matches(self, job: Job) -> bool:
        return self._shown in ("All jobs", job.state) or (self._shown == "Active jobs" and job.active)

    def _load(self, selected: str = "", version: str = "") -> None:
        self.error.hide()
        prod = self.catalog.production
        pid = self.product.id if self.product else None
        try:
            self.rules = self.jobs.call(self, prod.settings)
            self.direct.setVisible(self.rules.allow_direct)
            self.direct.setEnabled(not self.product or self.product.archived_at is None)
            if pid:
                version = version or self.versions.currentData()
                self.recipes = self.jobs.call(self, lambda: prod.recipes(pid))
                self.versions.clear()
                for recipe in self.recipes:
                    self.versions.addItem(recipe.title, recipe.id)
                self.versions.setCurrentIndex(max(0, self.versions.findData(version)))
                active = self.product.archived_at is None
                self.add.setEnabled(active)
                self.plan.setEnabled(active)
                self.version.setEnabled(active and bool(self.recipes))
            jobs = self.jobs.call(self, lambda: prod.jobs(pid))
        except CatalogError as exc:
            self._fail(exc)
            jobs = ()
        chosen = next((j for j in jobs if j.id == selected), None)
        if chosen and not self._matches(chosen):
            self._set_filter("Active jobs" if chosen.active else chosen.state)
        self.items = tuple(j for j in jobs if self._matches(j))
        planned = sum(j.state == "Planned" for j in jobs)
        started = sum(j.state == "In progress" for j in jobs)
        self.count.display(f"{planned:,} planned   ·   {started:,} in progress   ·   {len(self.items):,} shown"
                           if self.items else "No matching jobs. Plan a job or change the filter.")
        if not selected and self.current:
            selected = self.current.id
        self.rows.blockSignals(True)
        self.rows.setRowCount(len(self.items))
        index = 0
        for n, job in enumerate(self.items):
            if job.id == selected:
                index = n
            row_values(self.rows, n, (job.product_name if self.queue else job.title, job.day.isoformat(),
                       "Completed early" if job.state == "Completed" and job.remaining else job.state,
                       f"{job.percent}%", f"{job.accepted:,} / {job.planned:,}", f"{job.rejected or 0:,}"))
            self.rows.item(n, 0).setToolTip(f"{job.product_name} · {job.title} · {job.id} · {job.day}")
            for column in range(1, self.rows.columnCount()):
                self.rows.item(n, column).setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        if self.items:
            self.rows.selectRow(index)
        self.rows.blockSignals(False)
        self._display(self.items[index] if self.items else None)

    @property
    def current(self) -> Job | None:
        return self._selected

    def _selection(self, row: int, *_: int) -> None:
        if not 0 <= row < len(self.items) or self.items[row] == self.current:
            return
        target = self.items[row]
        if self._leave():
            self._display(target)
        if self.current in self.items:
            self.rows.blockSignals(True)
            self.rows.selectRow(self.items.index(self.current))
            self.rows.blockSignals(False)

    def _display(self, job: Job | None) -> None:
        self._selected = job
        active = bool(job and job.active)
        closed = bool(job and job.closed)
        self.info.display(f"{job.product_name}   ·   {job.summary}   ·   {job.title}" if job else "")
        self.accepted.setText(str(job.accepted) if job else "")
        self.rejected.setText(str(job.rejected or 0) if job else "")
        for field in self.count_fields:
            field.setVisible(active)
        self.open.setVisible(active or closed)
        self.save.setVisible(active)
        self.start_job.setVisible(active and not job.started)
        self.early.setVisible(active and job.started and job.remaining > 0)
        self.modify.setVisible(active)
        self.edit_recipe.setVisible(active)
        self.save_recipe.setVisible(closed and not job.reversed)
        self.duplicate.setVisible(bool(job))
        self.restore.setVisible(bool(job and (job.archived or job.cancelled)))
        self.more.setVisible(bool(job and not closed and not job.archived))
        self.reassign.setVisible(active and not job.started)
        self.cancel.setVisible(active)
        self.delete.setText("Delete from list…" if job and job.posted else "Delete job…")
        self.open.setEnabled(active or closed)
        self.open.setText("View record…" if closed else "Complete…")
        self.reverse.setVisible(closed and not job.reversed)
        self.reverse.setEnabled(closed and not job.reversed)
        priced = closed and not job.reversed and self.rules.track_costs
        self.estimate.setVisible(priced and bool(job.good))
        self.cost.setVisible(priced)
        if priced:
            try:
                saved = self.jobs.call(self, lambda: self.catalog.production.record(job.id))
                self.cost.setText("Add cost…" if saved.estimate.total is None else "Correct cost…")
                self.estimate.setEnabled(saved.estimate.unit is not None)
                self.info.display(f"{job.product_name}   ·   {job.summary}   ·   "
                                  f"{saved.source} {saved.currency.display(saved.estimate.total)}")
            except CatalogError as exc:
                self._fail(exc)
        self._preview()

    def _preview(self) -> None:
        job = self.current
        message = ""
        if job and job.active:
            try:
                accepted = pieces(self.accepted, "accepted pieces")
                delta = accepted - job.accepted
                left = max(0, job.planned - accepted)
                change = f"Stock {delta:+,}" if delta else "No stock change"
                message = f"Totals so far   ·   {left:,} more accepted needed   ·   {change} at {job.place}"
            except CatalogError as exc:
                message = str(exc)
        elif job:
            message = "   ·   ".join(filter(None, (f"Rejected {job.rejected or 0:,}", job.place, job.title,
                                                   job.id[:8], job.notes)))
        self.preview.display(message)

    def _leave(self) -> bool:
        job = self.current
        if not job or not job.active or (self.accepted.text(), self.rejected.text()) == (
                str(job.accepted), str(job.rejected or 0)):
            return True
        answer = QMessageBox.question(self, "Unsaved progress", f"Save totals for {job.product_name}?",
                                      Buttons.Save | Buttons.Discard | Buttons.Cancel, Buttons.Cancel)
        if answer == Buttons.Discard:
            self._display(job)
            return True
        return answer == Buttons.Save and self._save()

    def _save(self) -> bool:
        job = self.current
        try:
            accepted = pieces(self.accepted, "accepted pieces")
            rejected = pieces(self.rejected, "rejected pieces")
            reason = ""
            if accepted < job.accepted:
                reason, ok = QInputDialog.getText(self, "Confirm stock correction",
                    f"Remove {job.accepted - accepted:,} pieces from {job.place}. Sales stay unchanged.\nReason")
                if not ok:
                    return False
            progress = Progress(job, accepted, rejected, reason=reason)
            saved = self.jobs.call(self, lambda: self.catalog.production.save_progress(progress))
            self._refresh(saved.id)
            return True
        except CatalogError as exc:
            self._fail(exc)
            return False

    def _transition(self, action: str) -> None:
        if not self._leave() or not self.current:
            return
        try:
            job = self.current
            saved = self.jobs.call(self, lambda: self.catalog.production.transition(job, action))
            self._refresh(saved.id if saved and action not in ("archive", "cancel") else "")
        except CatalogError as exc:
            self._fail(exc)

    def _duplicate(self) -> None:
        if not self._leave() or not self.current:
            return
        try:
            job = self.current
            saved = self.jobs.call(self, lambda: self.catalog.production.duplicate(job))
            self._refresh(saved.id)
        except CatalogError as exc:
            self._fail(exc)

    def _cancel(self) -> None:
        if not self._leave() or not self.current:
            return
        job = self.current
        message = (f"Stop work on {job.product_name}? Saved totals and stock will be kept. "
                   "You can restore this job later.")
        if job.started and job.remaining:
            box = QMessageBox(self)
            box.setWindowTitle("Cancel job?")
            box.setText(message)
            stop = box.addButton("Cancel job", QMessageBox.ButtonRole.DestructiveRole)
            early = box.addButton("Finish early…", QMessageBox.ButtonRole.ActionRole)
            box.setDefaultButton(box.addButton("Keep working", QMessageBox.ButtonRole.RejectRole))
            box.exec()
            if box.clickedButton() == early:
                self._open(early=True)
                return
            if box.clickedButton() != stop:
                return
        elif QMessageBox.question(self, "Cancel job?", message, Buttons.Yes | Buttons.No, Buttons.No) != Buttons.Yes:
            return
        self._transition("cancel")

    def _delete(self) -> None:
        if not self._leave() or not self.current:
            return
        job = self.current
        text = (f"{job.product_name}  ·  {job.day.isoformat()}  ·  Target {job.planned:,}\n"
                f"Accepted {job.accepted:,}  ·  Rejected {job.rejected or 0:,}\n\n")
        if job.posted:
            title = "Delete from list?"
            text += "This archives the job. Stock remains available and history is kept. Restore from Archived."
        else:
            title = "Permanently delete job?"
            text += "Saved progress will be lost permanently. No inventory changes will be made."
        if job.active:
            text += " Choose Cancel job instead to stop work reversibly."
        if QMessageBox.question(self, title, text, Buttons.Yes | Buttons.No, Buttons.No) == Buttons.Yes:
            self._transition("archive" if job.posted else "delete")

    def _refresh(self, selected: str = "", version: str = "") -> None:
        self._load(selected, version)
        self.changed.emit()

    def _pick(self) -> None:
        if not self._leave():
            return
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
        if not self._leave():
            return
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

    def _edit_recipe(self) -> None:
        if not self._leave() or not self.current:
            return
        prod, job = self.catalog.production, self.current
        try:
            data, pins, recipe = self.jobs.call(self, lambda: (
                prod.resources(), prod.pins(job.product), prod.recipe(job.recipe) if job.recipe else None))
            dialog = JobRecipeForm(self, data, pins, recipe, prod, self.jobs, job)
            if dialog.exec():
                self._refresh(job.id, dialog.result_value.id)
            dialog.deleteLater()
        except CatalogError as exc:
            self._fail(exc)

    def _save_recipe(self) -> None:
        prod, job = self.catalog.production, self.current
        try:
            data, pins, record = self.jobs.call(self, lambda: (
                prod.resources(), prod.pins(job.product), prod.record(job.id)))
            draft = recipe_draft(record, data)
            dialog = RecipeForm(self, data, pins, draft, title="Save as recipe")
            basis = "accepted" if job.accepted else "rejected"
            dialog.hint.setText(f"Review waste and per-piece use. Actual quantities including waste are divided by "
                                f"{job.accepted or job.rejected:,} {basis} pieces and rounded up. "
                                "Each step keeps its batch time. Edit the steps before saving.")
            result = edit(dialog, dialog.value, self.jobs, lambda value: prod.save_recipe(job.product, *value))
            if result:
                self._refresh(job.id, result.id)
        except CatalogError as exc:
            self._fail(exc)

    def _plan(self, job: Job | None = None, *, change_product: bool = False) -> None:
        if not self._leave():
            return
        if job:
            job = self.current
        product = self.product
        if change_product or (self.queue and not job):
            picker = TargetProduct(self, self.catalog, self.jobs, None,
                                   "Change product" if change_product else "Plan production")
            product = picker.selected if picker.exec() else None
            picker.deleteLater()
            if not product:
                return
        if change_product and (not job or job.started or product.id == job.product):
            return
        pid = job.product if job and not change_product else product.id
        prod = self.catalog.production
        try:
            data, default, pins, recipes = self.jobs.call(self, lambda: (
                prod.resources(), self.catalog.workshop.stock(pid).default,
                prod.pins(pid, include_archived=True), prod.recipes(pid)))
            if job and not change_product and job.recipe and all(r.id != job.recipe for r in recipes):
                recipes = (self.jobs.call(self, lambda: prod.recipe(job.recipe)), *recipes)
            version = None if self.queue else self.versions.currentData()
            if job:
                version = None if change_product else job.recipe
            name = job.product_name if job and not change_product else product.metadata.name
            place = job.location if job and not change_product else default
            dialog = PlanForm(self, pid, recipes, data, place, pins, version, job, self.rules, name=name)
            token = dialog.operation
            saved = edit(dialog, dialog.value, self.jobs, lambda value: (
                prod.edit(job, value, confirmed=True) if job else prod.plan(value, operation=token)))
            if saved:
                self._refresh(saved.id)
        except CatalogError as exc:
            self._fail(exc)

    def _direct(self) -> None:
        if not self._leave():
            return
        product = self.product
        if not product:
            picker = TargetProduct(self, self.catalog, self.jobs, None, "Record production")
            product = picker.selected if picker.exec() else None
            picker.deleteLater()
        if not product:
            return
        prod = self.catalog.production
        try:
            data, location = self.jobs.call(self, lambda: (
                prod.resources(), self.catalog.workshop.stock(product.id).default))
            plan = Plan(product.id, 1, location)
            dialog = CompletionForm(self, self.jobs, prod, plan, None, data, {}, self.rules,
                                    name=product.metadata.name)
            if dialog.exec():
                self._refresh(dialog.operation)
            dialog.deleteLater()
        except CatalogError as exc:
            self._fail(exc)

    def _cost(self) -> None:
        prod, job = self.catalog.production, self.current
        try:
            saved = self.jobs.call(self, lambda: prod.record(job.id))
            dialog = CostAdjustment(self, self.jobs, prod, saved)
            if dialog.exec():
                self._refresh(job.id)
            dialog.deleteLater()
        except CatalogError as exc:
            self._fail(exc)

    def _open(self, *, early: bool = False) -> None:
        if not self._leave():
            return
        job = self.current
        if not job or not (job.active or job.closed):
            return
        prod = self.catalog.production
        try:
            data, pins = self.jobs.call(self, lambda: (prod.resources(), prod.pins(job.product, include_archived=True)))
            if job.closed:
                record = self.jobs.call(self, lambda: prod.record(job.id))
                text = job_text(record, record.recipe, pins, {p.id: p.name for p in data.locations},
                                tracking=self.rules.track_costs)
                dialog = RecordForm(self, text, review=False)
                dialog.exec()
            else:
                recipe = self.jobs.call(self, lambda: prod.recipe(job.recipe)) if job.recipe else None
                dialog = CompletionForm(self, self.jobs, prod, job, recipe, data, pins, self.rules, early=early)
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
                self.jobs.call(self, lambda: prod.use_estimate(job.id, expected=record))
                self._refresh(job.id)
        except CatalogError as exc:
            self._fail(exc)
