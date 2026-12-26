"""Review local backup exclusions and explicitly approve a verified switch."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QPlainTextEdit, QVBoxLayout, QWidget,
)

from makerhub.domain.backup import HEAD, Contents, Package, RestorePlan, Summary
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Preferences
from makerhub.services.backups import Recovery
from makerhub.ui.file_dialogs import Form
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ElidedLabel, button, choose_folder, label


def _counts(contents: Contents) -> str:
    n = dict(contents.counts)
    fields = (("product", "product"), ("product_image", "photo"), ("asset_revision", "managed revision"),
              ("stock_movement", "stock movement"))
    if "sale" in n:
        fields += (("sale", "sale"), ("sale_return", "return"))
    if "production_job" in n:
        fields += (("material_movement", "material movement"), ("production_job", "job"))
    return "    ·    ".join(f"{n[k]:,} {title}" + ("" if n[k] == 1 else "s") for k, title in fields)


def _size(amount: int) -> str:
    return f"{(amount + 1024**2 - 1) // 1024**2:,} MiB"


def _path(value: Path) -> ElidedLabel:
    field = ElidedLabel("muted")
    field.setMinimumWidth(180)
    field.setMinimumHeight(28)
    field.display(str(value))
    return field


def _excluded(form: Form, content: Contents, safety: Contents | None = None) -> None:
    excluded = [f"{name}    ·    {aid}" for aid, name in content.links]
    if safety:
        excluded.extend(f"Safety copy    ·    {name}    ·    {aid}" for aid, name in safety.links)
    form.body.addWidget(label(f"External file contents excluded    ·    {len(excluded):,}", "muted"))
    if excluded:
        listing = QPlainTextEdit()
        listing.setAccessibleName("Excluded links by name and asset ID")
        listing.setReadOnly(True)
        listing.setPlainText("\n".join(excluded))
        listing.setMaximumHeight(98)
        form.body.addWidget(listing)
    form.body.addWidget(label("Backups are unencrypted and include business data and external paths. "
                              "Store them in a private, unsynced folder.", "fine", wrap=True))


class BackupReview(Form):
    def __init__(self, parent: QWidget, summary: Summary, path: Path) -> None:
        super().__init__(parent, "Review manual backup", 615, 420)
        self.body.addWidget(label(_counts(summary.contents), "muted", wrap=True))
        fields = QFormLayout()
        fields.addRow("Active library", _path(summary.library.location.root))
        fields.addRow("Destination", _path(path))
        fields.addRow("Space to allow", label(_size(summary.required)))
        self.body.addLayout(fields)
        _excluded(self, summary.contents)
        self.body.addStretch()
        self.buttons("Create backup")


class RestoreFolders(Form):
    def __init__(self, parent: QWidget, package: Package, active: bool) -> None:
        super().__init__(parent, "Restore to a new folder", 620, 400)
        self.body.addWidget(label(f"Verified package    ·    {_size(package.restore_space)} including reserve\n"
                                  + _counts(package.contents), "muted", wrap=True))
        fields = QFormLayout()
        self.body.addLayout(fields)
        self.name = QLineEdit("MakerHub restored")
        fields.addRow("&New folder name", self.name)
        self.parent_path = self._folder(fields, "Parent folder")
        self.safety = self._folder(fields, "Safety backup") if active else None
        self.body.addWidget(label("Choose an existing parent on a local NTFS drive. MakerHub creates a new "
                                  "folder and keeps existing libraries intact.", "muted", wrap=True))
        self.body.addStretch()
        self.buttons("Review restore")
        self.name.textChanged.connect(self._validate)
        self._validate()

    def _folder(self, fields: QFormLayout, name: str) -> QLineEdit:
        line = QLineEdit()
        line.setAccessibleName(name)
        line.textChanged.connect(self._validate)
        row = QHBoxLayout()
        row.addWidget(line)
        choose = button("Choose…")
        choose.setAccessibleName("Choose " + name.lower())
        choose.clicked.connect(lambda: line.setText(choose_folder(self, name) or line.text()))
        row.addWidget(choose)
        fields.addRow(name, row)
        return line

    def _validate(self) -> None:
        self.submit.setEnabled(bool(self.name.text().strip() and self.parent_path.text().strip()
                                    and (not self.safety or self.safety.text().strip())))


class RestoreReview(Form):
    def __init__(self, parent: QWidget, plan: RestorePlan) -> None:
        super().__init__(parent, "Verified restore preview", 675, 580)
        package = plan.package
        self.plan = plan
        stamp = datetime.fromisoformat(package.created).astimezone().strftime("%d %b %Y, %H:%M")
        schema = ("Older schema. Only the restored copy will be upgraded."
                  if package.revision != HEAD else "Current schema")
        self.body.addWidget(label(f"{package.kind.title()} backup    ·    {stamp}    ·    Format 1"
                                  f"    ·    {schema}\n" + _counts(package.contents), "muted", wrap=True))
        fields = QFormLayout()
        fields.addRow("Source", _path(plan.path))
        fields.addRow("Library ID", label(str(package.library_id)))
        if plan.current and plan.safety:
            fields.addRow("Active library", _path(plan.current.library.location.root))
            fields.addRow("Safety backup", _path(plan.safety))
        fields.addRow("New library", _path(plan.target))
        space = f"{plan.target.drive}  {_size(package.restore_space)}"
        if plan.current and plan.safety:
            space += f"  +  {plan.safety.drive}  {_size(plan.current.required)} for safety"
        fields.addRow("Space to allow", label(space))
        self.body.addLayout(fields)
        _excluded(self, package.contents, plan.current.contents if plan.current else None)
        self.theme = QCheckBox(f"Apply the saved {package.theme.value.title()} theme")
        self.body.addWidget(self.theme)
        if plan.current:
            self.body.addWidget(label("Your current library stays in place. Switching requires a verified safety copy.",
                                      "muted", wrap=True))
        self.buttons("Back up current and switch" if plan.current else "Open restored library")


class RecoveryPanel(QWidget):
    switched = Signal(object)

    def __init__(self, jobs: Jobs, service: Recovery, preferences: Callable[[], Preferences],
                 flush: Callable[[], None]) -> None:
        super().__init__()
        self.jobs, self.service, self.preferences, self.flush = jobs, service, preferences, flush
        self.active = False
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(9)
        body.addWidget(label("Backup and restore", "section"))
        self.latest = label("", "muted", wrap=True)
        body.addWidget(self.latest)
        row = QHBoxLayout()
        self.backup = button("Back up now…", "primary")
        self.restore = button("Restore…")
        self.backup.clicked.connect(self._backup)
        self.restore.clicked.connect(self._restore)
        row.addWidget(self.backup)
        row.addWidget(self.restore)
        row.addStretch()
        body.addLayout(row)
        self.status = label("", "notice", wrap=True)
        body.addWidget(self.status)
        self.destination = ElidedLabel("muted")
        body.addWidget(self.destination)
        self._message("")

    def _message(self, text: str, path: Path | None = None) -> None:
        self.status.setText(text)
        self.status.setVisible(bool(text))
        self.destination.display(str(path) if path else "")
        self.destination.setVisible(path is not None)

    def refresh(self, active: bool) -> None:
        self.active = active
        self.backup.setVisible(active)
        self._message("")
        latest = self.jobs.call(self, self.service.latest) if active else ""
        if active:
            self.latest.setText(f"Last verified manual backup    {latest}" if latest
                                else "No verified manual backup recorded here.")
        else:
            self.latest.setText("Restore a trusted MakerHub backup into a new local library.")

    def _backup(self) -> None:
        folder = choose_folder(self, "Back up to a private local folder")
        if not folder:
            return
        self.flush()
        self._message("")
        try:
            summary = self.jobs.transfer(self, "Checking library…", self.service.review)
            dialog = BackupReview(self, summary, Path(folder))
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
            dialog.deleteLater()
            if accepted:
                theme = self.preferences().theme
                receipt = self.jobs.transfer(self, "Creating and verifying backup…",
                                             lambda update: self.service.backup(summary, Path(folder), theme, update))
                self.refresh(True)
                self._message("Backup verified." if receipt.recorded else
                              "Backup verified. The local receipt could not be saved.", receipt.path)
        except CatalogError as exc:
            self._message(str(exc))

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a trusted MakerHub backup", "",
                                              "MakerHub backups (*.mhbackup)", "",
                                              QFileDialog.Option.DontResolveSymlinks)
        if not path:
            return
        self.flush()
        self._message("")
        try:
            self._open(Path(path))
        except CatalogError as exc:
            self._message(str(exc))

    def _open(self, source: Path) -> None:
        package = self.jobs.transfer(self, "Verifying package…", lambda update: self.service.inspect(source, update))
        folders = RestoreFolders(self, package, self.active)
        try:
            if folders.exec() != QDialog.DialogCode.Accepted:
                return
            parent, name = Path(folders.parent_path.text()), folders.name.text()
            safety = Path(folders.safety.text()) if folders.safety else None
        finally:
            folders.deleteLater()
        plan = self.jobs.transfer(self, "Checking destinations…", lambda update: self.service.plan(
            source, package, parent, name, safety, update
        ))
        review = RestoreReview(self, plan)
        try:
            if review.exec() != QDialog.DialogCode.Accepted:
                return
            use_theme = review.theme.isChecked()
        finally:
            review.deleteLater()
        prefs = self.preferences()
        result = self.jobs.transfer(self, "Verifying and restoring the library…", lambda update: self.service.restore(
            plan, prefs, apply_theme=use_theme, update=update
        ))
        self.switched.emit(result)
