"""Product file commands. All path access and database work runs on the library queue."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QMessageBox, QPushButton, QVBoxLayout, QWidget,
)

from makerhub.domain.assets import ROLES, Asset, Cancelled, CopyPlan, Source
from makerhub.domain.previews import SUPPORTED
from makerhub.domain.catalog import CatalogError, Product
from makerhub.services.attachments import Attachments
from makerhub.ui.copy_dialogs import CopyReview, CopySummary
from makerhub.ui.file_dialogs import FileSettings, History, ImportReview, row_values, table
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ElidedLabel, button, choose_folder, label


class FilesPanel(QWidget):
    changed = Signal()

    def __init__(self, files: Attachments, jobs: Jobs) -> None:
        super().__init__()
        self.files, self.jobs = files, jobs
        self.product: Product
        self.rows: tuple[Asset, ...] = ()
        self.states: dict[str, str] = {}
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 16, 16, 16)
        self.body.setSpacing(10)
        head = QHBoxLayout()
        self.body.addLayout(head)
        self.add = self._button(head, "Add files…", self.pick, primary=True)
        self.folder = self._button(head, "Add folder…", self._folder)
        head.addStretch()
        self.preview = self._button(head, "Preview…", self._preview)
        self.preview.setToolTip("View an STL or OBJ model, saved 3MF image or static SVG. Enter opens a preview.")
        self.check = self._button(head, "Check files", self._check)
        self.table = table(("Name", "Role", "Storage", "Version", "State"), "Product files")
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        for column, width in enumerate((162, 108, 93, 113), start=1):
            self.table.setColumnWidth(column, width)
        self.table.itemSelectionChanged.connect(self._selection)
        self.table.cellActivated.connect(lambda *_: self.preview.click())
        self.body.addWidget(self.table, 1)
        self.empty = label("Add files or a folder to this product. Choose managed copies or read-only links.",
                           "muted", wrap=True)
        self.body.addWidget(self.empty, 1)
        self.info = ElidedLabel("muted")
        self.body.addWidget(self.info)
        commands = QHBoxLayout()
        self.body.addLayout(commands)
        self.details = self._button(commands, "File details…", self._settings)
        self.history = self._button(commands, "Revisions…", self._history)
        self.relink = self._button(commands, "Relink…", lambda: self._single("relink"))
        self.snapshot = self._button(commands, "Snapshot…", self._snapshot)
        commands.addStretch()
        self.open = self._button(commands, "Open copy", self._open)
        self.reveal = self._button(commands, "Reveal in Explorer", self._reveal)
        self.open.setToolTip("Open a new working copy with the Windows file association.")
        self.reveal.setToolTip("Select the original file in Explorer.")
        bottom = QHBoxLayout()
        self.body.addLayout(bottom)
        self.status = ElidedLabel("fine")
        bottom.addWidget(self.status, 1)
        self.copy = self._button(bottom, "Copy selected…", lambda: self._copy(False))
        self.production = self._button(bottom, "Copy production set…", lambda: self._copy(True))
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)

    def _button(self, layout: QHBoxLayout, text: str, action: Callable[[], None],
                *, primary: bool = False) -> QPushButton:
        widget = button(text, "primary" if primary else "")
        widget.clicked.connect(lambda: self.run(action))
        layout.addWidget(widget)
        return widget

    def run(self, action: Callable[[], None]) -> None:
        self.error.hide()
        try:
            action()
        except CatalogError as exc:
            self.error.setText(str(exc))
            self.error.show()

    def display(self, product: Product) -> None:
        self.product = product
        self.states.clear()
        self.error.hide()
        self._refresh()

    def _refresh(self, select: str = "") -> None:
        pid = self.product.id
        self.rows = self.jobs.call(self, lambda: self.files.list(pid))
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self.rows))
        selected = 0
        for i, file in enumerate(self.rows):
            if file.id == select:
                selected = i
            state = "Archived" if file.archived else self.states.get(file.id, "Unchecked")
            name = f"{file.name}\n{file.group}" if file.group else file.name
            self.table.setRowHeight(i, 60 if file.group else 39)
            row_values(self.table, i, (name, ROLES[file.role], "Link" if file.path else "Managed",
                                       f"r{file.current.number}" if file.current else "—", state))
        if self.rows:
            self.table.selectRow(selected)
        self.table.blockSignals(False)
        self.table.setVisible(bool(self.rows))
        self.empty.setVisible(not self.rows)
        self.check.setEnabled(bool(self.rows))
        self.add.setEnabled(self.product.archived_at is None)
        self.folder.setEnabled(self.add.isEnabled())
        self.production.setEnabled(any(f.role == "production_ready" and not f.archived for f in self.rows))
        self._selection()

    def activate(self) -> None:
        if any(not a.archived and a.id not in self.states for a in self.rows):
            self.run(self._check)

    def _check(self) -> None:
        pid = self.product.id
        self.states = self.jobs.transfer(self, "Checking files…", lambda update: self.files.states(pid, update))
        for i, file in enumerate(self.rows):
            self.table.item(i, 4).setText(self.states[file.id])
        self._selection()

    def _selected(self) -> list[Asset]:
        return [self.rows[i.row()] for i in self.table.selectionModel().selectedRows()]

    def _selection(self) -> None:
        selected = self._selected()
        file = selected[0] if len(selected) == 1 else None
        active = bool(file and not file.archived)
        editable = active and self.product.archived_at is None
        linked = bool(file and file.path)
        ready = bool(file and self.states.get(file.id) == "Ready")
        self.preview.setEnabled(active)
        self.details.setEnabled(bool(file))
        self.history.setVisible(not linked)
        self.history.setEnabled(active)
        self.relink.setVisible(linked)
        self.relink.setEnabled(editable)
        self.snapshot.setVisible(linked)
        self.snapshot.setEnabled(editable and ready)
        self.open.setEnabled(bool(active and ready and file.can_open))
        self.reveal.setEnabled(active and self.states.get(file.id) not in ("Missing", "Inaccessible"))
        self.copy.setEnabled(bool(selected) and all(not row.archived for row in selected))
        self.status.display(f"{len(selected)} selected" if selected else "")
        if file:
            path = str(file.path) if file.path else "/".join(filter(None, (file.group, file.name)))
            self.info.display(f"{file.kind}    ·    {file.size:,} bytes    ·    {path}")
        else:
            self.info.display("Use Ctrl or Shift to select more than one file." if self.rows else "")

    def _preview(self) -> None:
        from makerhub.ui.preview import PreviewDialog

        asset, = self._selected()
        result = None
        message = ""
        if asset.kind in SUPPORTED:
            try:
                result = self.jobs.transfer(
                    self, "Preparing preview…",
                    lambda update: self.files.preview(asset.product, asset.id, update),
                )
            except Cancelled:
                return
            except CatalogError as exc:
                message = str(exc)
        dialog = PreviewDialog(self, asset, result, message)
        dialog.exec()
        dialog.deleteLater()

    def _changed(self, aid: str, *, checked: bool = True) -> None:
        if checked:
            self.states[aid] = "Ready"
        self._refresh(aid)
        self.changed.emit()

    def pick(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Add files", "", "All files (*)", "", QFileDialog.Option.DontResolveSymlinks
        )
        if paths:
            self._import([Path(p) for p in paths])

    def _folder(self) -> None:
        path = choose_folder(self, "Add a folder")
        if path:
            self._import([Path(path)])

    def _single(self, action: str) -> None:
        file = self._selected()[0]
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose file", "", "All files (*)", "", QFileDialog.Option.DontResolveSymlinks
        )
        if path:
            self._import([Path(path)], action, file)

    def _snapshot(self) -> None:
        file = self._selected()[0]
        assert file.path
        self._import([file.path], "snapshot", file)

    def _import(self, paths: list[Path], action: str = "add", file: Asset | None = None) -> None:
        preview = self.jobs.transfer(self, "Reviewing files…", lambda update: self.files.review(paths, update))
        review = ImportReview(self, preview, action)
        try:
            if review.exec() != QDialog.DialogCode.Accepted:
                return
            items, note = review.selected(), review.note.text()
            mode, role = review.mode.currentData(), review.role.currentData()
        finally:
            review.deleteLater()
        if action == "relink" and file:
            self._replace_link(file, items[0])
            return
        revision = file.id if file and action == "revision" else None
        snapshot = file.id if file and action == "snapshot" else None
        pid = self.product.id
        added = self.jobs.transfer(self, "Importing files…", lambda update: self.files.import_files(
            pid, items, mode=mode, role=role, note=note, revision_of=revision, snapshot_of=snapshot, update=update
        ))
        self.states.update({a.id: "Ready" for a in added})
        self._changed(added[0].id)

    def _replace_link(self, file: Asset, item: Source) -> None:
        changed = item.digest != file.digest
        if changed and QMessageBox.question(
            self, "Accept different file contents?",
            "The selected file has a different SHA-256 hash. Accept this content as the new link target?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        self.jobs.transfer(self, "Checking link…", lambda update: self.files.relink(
            file.product, file.id, item, accept_changed=changed, update=update
        ))
        self._changed(file.id)

    def _history(self) -> None:
        file = self._selected()[0]
        versions = self.jobs.call(self, lambda: self.files.revisions(file.product, file.id))
        dialog = History(self, file, versions)
        if self.product.archived_at is not None:
            dialog.add.hide()
            dialog.submit.hide()
        result = dialog.exec()
        index = dialog.table.currentRow()
        dialog.deleteLater()
        if result == 2:
            self._single("revision")
        elif result == QDialog.DialogCode.Accepted and index >= 0:
            self.jobs.transfer(self, "Checking revision…", lambda update: self.files.select(
                file.product, file.id, versions[index].id, update
            ))
            self._changed(file.id)

    def _settings(self) -> None:
        file = self._selected()[0]
        dialog = FileSettings(self, file)
        if self.product.archived_at is not None:
            dialog.role.setEnabled(False)
            dialog.state.setEnabled(False)
            dialog.submit.hide()
        result = dialog.exec()
        role, archived = dialog.role.currentData(), dialog.state.currentIndex() == 1
        dialog.deleteLater()
        if result == QDialog.DialogCode.Accepted:
            self.jobs.call(self, lambda: self.files.classify(file.product, file.id, role, archived=archived))
            self.states.pop(file.id, None)
            self._changed(file.id, checked=False)
            self.activate()

    def _open(self) -> None:
        file = self._selected()[0]
        self.jobs.transfer(self, "Preparing working copy…",
                           lambda update: self.files.exports.open_copy(file.product, file.id, update))

    def _reveal(self) -> None:
        file = self._selected()[0]
        self.jobs.call(self, lambda: self.files.exports.reveal(file.product, file.id))

    def _copy(self, production: bool) -> None:
        exports = self.files.exports
        try:
            folder = self.jobs.call(self, exports.desktop)
        except CatalogError:
            path = choose_folder(self, "Desktop unavailable — choose a local destination")
            if not path:
                return
            folder = Path(path)
        product = self.product
        selected = tuple(f.id for f in self._selected())
        while True:
            plan = self.jobs.transfer(self, "Checking destination and files…", lambda update: exports.plan(
                product, folder, selected, production=production, update=update
            ))
            dialog = CopyReview(self, plan)
            result = dialog.exec()
            choices = dialog.choices.copy()
            dialog.deleteLater()
            if result == 2:
                path = choose_folder(self, "Copy to folder")
                if path:
                    folder = Path(path)
                continue
            if result == QDialog.DialogCode.Accepted:
                self._publish(plan, choices)
            break

    def _publish(self, plan: CopyPlan, choices: dict[str, str]) -> None:
        report = self.jobs.transfer(self, "Copying files…",
                                    lambda update: self.files.exports.copy(plan, choices, update=update))
        dialog = CopySummary(self, report)
        dialog.exec()
        dialog.deleteLater()
        if any(r.state in ("Failed", "Cancelled") for r in report):
            self._check()
