"""Offline bulk import. No changes until the explicit confirmation step."""


from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QCheckBox, QDialog, QHBoxLayout, QMessageBox, QStackedWidget, QVBoxLayout, QWidget

from makerhub.domain.assets import MODES, ROLES, Cancelled
from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.imports import Plan, Report
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import row_values, table
from makerhub.ui.import_review import ReviewPane, show_skips
from makerhub.ui.import_setup import Properties, Selection, accept_copy
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import button, label


class Summary(QWidget):
    """Show the same paths on confirmation and in the per-file receipt."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.counts = label("", "section", wrap=True)
        self.details = label("", "muted", wrap=True)
        layout.addWidget(self.counts)
        layout.addWidget(self.details)
        self.rows = table(("Original file", "Product", "Role", "Storage", "Action", "Details"), "Import mapping")
        for column, width in enumerate((154, 140, 124, 120, 194), 1):
            self.rows.setColumnWidth(column, width)
        layout.addWidget(self.rows, 1)
        self.confirm = QCheckBox("I confirm the extra managed copies for the gallery")
        layout.addWidget(self.confirm)

    def show_plan(self, plan: Plan, free: int) -> None:
        groups = plan.active
        new = sum(not g.target for g in groups)
        files = sum(len(g.active) for g in groups)
        links = sum(len(g.active) for g in groups if g.mode == "link")
        images = sum(i.photo for g in groups for i in g.active)
        skipped = sum(len(g.items)-len(g.active) for g in plan.groups) + len(plan.skipped)
        matches = sum(bool(i.match) for g in groups for i in g.active)
        names = sum(bool(g.same_name) for g in groups)
        self.counts.setText(f"{new} new products  ·  {len(groups)-new} updates  ·  {files} attachments  ·  "
                            f"{links} links  ·  {images} gallery copies  ·  {skipped} skipped")
        self.details.setText(
            f"{plan.required:,} bytes required including reserve. {free:,} bytes available.\n"
            f"{matches} matching files included. {names} matching names kept with separate IDs."
            + (" External links depend on their original locations." if links else "")
            + (" Insufficient space. Go back and reduce the selection." if plan.required > free else "")
        )
        self.confirm.setVisible(bool(images))
        self.confirm.setChecked(False)
        self._rows(plan)

    def show_report(self, plan: Plan, report: Report) -> None:
        self.confirm.hide()
        created = sum(r.state == "Created" for r in report.results)
        updated = sum(r.state == "Updated" for r in report.results)
        skipped = len(plan.skipped) + sum(len(g.items)-len(g.active) for g in plan.groups)
        self.counts.setText(f"{created} created  ·  {updated} updated  ·  {skipped} skipped  ·  "
                            f"{len(report.unfinished)} unfinished")
        self.details.setText("Completed groups are saved. Review unfinished groups to retry only those files."
                             if report.unfinished else "Import complete. Product IDs appear beside the saved files.")
        self._rows(plan, report)

    def _rows(self, plan: Plan, report: Report | None = None) -> None:
        self.rows.setRowCount(sum(len(g.items) for g in plan.groups) + len(plan.skipped))
        n = 0
        for index, g in enumerate(plan.groups):
            outcome = report.results[index] if report else None
            for i in g.items:
                action = "Attach" if g.target else "Create"
                details = " · ".join(filter(None, (i.match, "Gallery copy" if i.photo else "",
                                                    "Separate ID" if g.same_name else "")))
                if i.action == "skip":
                    action, details = "Skipped", i.match or "Excluded"
                elif outcome:
                    action, details = outcome.state, outcome.message
                    if outcome.failed_file and outcome.failed_file != i.source.path:
                        action = "Rolled back"
                elif i.match:
                    action = "Attach anyway" if g.target else "Import anyway"
                row_values(self.rows, n, (i.relative, g.name, ROLES[i.role], MODES[g.mode], action, details))
                self.rows.item(n, 0).setToolTip(str(i.source.path))
                n += 1
        for path, why in plan.skipped:
            row_values(self.rows, n, (path, "—", "—", "—", "Skipped", why))
            n += 1
        self.rows.scrollToTop()


class BulkImport(QDialog):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, selected: Product | None = None,
                 paths: tuple[Path, ...] = ()) -> None:
        super().__init__(parent)
        self.catalog, self.jobs, self.service = catalog, jobs, catalog.imports
        self.plan, self.report = Plan(()), Report(())
        self.snapshot = None
        self.saved = self.retrying = False
        self.setWindowTitle("Import products")
        self.setAcceptDrops(True)
        size = self.screen().availableGeometry()
        self.resize(min(1080, size.width()-40), min(730, size.height()-65))
        body = QVBoxLayout(self)
        body.setContentsMargins(22, 18, 22, 18)
        body.setSpacing(12)
        top = QHBoxLayout()
        self.title = label("", "section")
        self.steps = label("Select    /    Review    /    Properties    /    Confirm", "muted")
        top.addWidget(self.title, 1)
        top.addWidget(self.steps)
        body.addLayout(top)
        self.pages = QStackedWidget()
        self.selection = Selection(catalog, jobs, selected)
        self.selection.add(paths)
        self.review = ReviewPane(self.selection)
        self.properties = Properties()
        self.summary = Summary()
        self.receipt = Summary()
        for widget in (self.selection, self.review, self.properties, self.summary, self.receipt):
            self.pages.addWidget(widget)
        body.addWidget(self.pages, 1)
        actions = QHBoxLayout()
        self.cancel = button("Cancel")
        self.cancel.clicked.connect(self.reject)
        self.back = button("Back")
        self.back.clicked.connect(self._back)
        self.next = button("", "primary")
        self.next.clicked.connect(self._next)
        actions.addWidget(self.cancel)
        actions.addStretch()
        actions.addWidget(self.back)
        actions.addWidget(self.next)
        body.addLayout(actions)
        self.finished.connect(lambda: self.review.stop())
        self._page(0)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self.pages.currentIndex() == 0:
            accept_copy(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if self.pages.currentIndex() == 0 and (paths := accept_copy(event)):
            self.selection.add(paths)

    def _page(self, index: int) -> None:
        self.review.stop()
        self.pages.setCurrentIndex(index)
        self.title.setText(("1   Select files and folders", "2   Review products", "3   Common properties",
                            "4   Confirm import", "Import results")[index])
        self.steps.setVisible(index < 4)
        self.back.setVisible(0 < index < 4 and not (self.retrying and index == 1))
        self.cancel.setText("Close" if index == 4 else "Cancel")
        self.next.setText(("Review files", "Properties", "Review import", "Import", "Review unfinished")[index])
        self.next.setEnabled(True)
        self.next.setVisible(index != 4 or bool(self.report.unfinished))
        (self.selection.mode, self.review.groups, self.properties.products,
         self.summary.rows, self.receipt.rows)[index].setFocus()

    def _review(self, plan: Plan) -> None:
        self.plan = plan
        self._page(1)
        self.review.set_plan(plan)

    def _back(self) -> None:
        try:
            index = self.pages.currentIndex()
            if index == 1:
                self.plan = self.review.reviewed()
                self._page(0)
            elif index == 2:
                self._review(self.properties.save())
            else:
                self._page(2)
        except CatalogError as exc:
            QMessageBox.warning(self, "Check properties", str(exc))

    def _scan(self) -> None:
        snapshot = self.selection.snapshot()
        if self.snapshot == snapshot and self.plan.groups:
            self._review(self.plan)
            return
        plan = self.jobs.transfer(self, "Checking files and folders…",
                                  lambda update: self.service.scan(*snapshot, update=update))
        if not plan.groups:
            if plan.skipped:
                show_skips(self, plan)
                return
            raise CatalogError("Choose local files or a folder to review.")
        self.snapshot = snapshot
        self._review(plan)

    def _properties(self) -> None:
        self.review.stop()
        plan = self.review.reviewed()
        plan, _ = self.jobs.call(self, lambda: self.service.inspect(plan))
        try:
            plan.validate()
        except CatalogError:
            self.review.set_plan(plan, next((n for n, g in enumerate(plan.groups)
                                             if g.same_name or any(i.match and i.action == "add"
                                                                   for i in g.items)), 0))
            raise
        self.plan = plan
        self.properties.populate(plan, self.jobs.call(self, self.catalog.choices))
        self._page(2)

    def _confirm(self) -> None:
        plan = self.properties.save()
        self.plan, free = self.jobs.call(self, lambda: self.service.inspect(plan))
        self.plan.validate()
        self.summary.show_plan(self.plan, free)
        self._page(3)
        self.next.setEnabled(self.plan.required <= free)

    def _import(self) -> None:
        confirmed = self.summary.confirm.isChecked()
        if self.summary.confirm.isVisible() and not confirmed:
            self.summary.confirm.setFocus()
            raise CatalogError("Confirm the extra gallery copies or go back to change the selection.")
        plan = self.plan
        self.report = self.jobs.transfer(self, "Importing products…", lambda update: self.service.run(
            plan, confirm_images=confirmed, update=update))
        self.saved |= any(r.product is not None for r in self.report.results)
        self.receipt.show_report(plan, self.report)
        self._page(4)

    def _retry(self) -> None:
        report = self.report
        plan = self.jobs.transfer(self, "Checking unfinished files…", lambda update: self.service.retry(report, update))
        if not plan.groups:
            self.next.hide()
            return
        self.retrying = True
        self._review(plan)

    def _next(self) -> None:
        try:
            (self._scan, self._properties, self._confirm, self._import, self._retry)[self.pages.currentIndex()]()
        except Cancelled:
            pass
        except CatalogError as exc:
            QMessageBox.warning(self, "Check import", str(exc))
