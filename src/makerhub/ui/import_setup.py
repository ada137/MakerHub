"""Source choices and deliberate, selection-scoped metadata edits."""

from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QCompleter, QFileDialog, QFormLayout, QHBoxLayout, QLineEdit, QListWidget,
    QMessageBox, QScrollArea, QVBoxLayout, QWidget,
)

from makerhub.domain.assets import MAX_COUNT, MODES
from makerhub.domain.catalog import GROUPS, STATUSES, CatalogError, Choices, Product
from makerhub.domain.imports import GROUPING, Cleanup, Plan, Target
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import TargetProduct, options
from makerhub.ui.jobs import Jobs
from makerhub.ui.product_form import LABELS, Names, encode_names
from makerhub.ui.widgets import ChoiceBox, button, choose_folder, label


def local_paths(data: QMimeData) -> tuple[Path, ...]:
    urls = data.urls()
    if not urls or len(urls) > MAX_COUNT or any(not u.isLocalFile() or u.host() for u in urls):
        return ()
    paths = tuple(Path(u.toLocalFile()) for u in urls)
    return paths if all(p.is_absolute() and len(p.drive) == 2 for p in paths) else ()


def accept_copy(event: QDropEvent) -> tuple[Path, ...]:
    """Never advertise a file move, even when Shift is held in Explorer."""
    if event.possibleActions() & Qt.DropAction.CopyAction and (paths := local_paths(event.mimeData())):
        event.setDropAction(Qt.DropAction.CopyAction)
        event.accept()
        return paths
    event.ignore()
    return ()


class Selection(QWidget):
    def __init__(self, catalog: Catalog, jobs: Jobs, selected: Product | None) -> None:
        super().__init__()
        self.catalog, self.jobs, self.selected = catalog, jobs, selected
        self.target: Target | None = None
        body = QVBoxLayout(self)
        body.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        row.addWidget(label("Group as"))
        self.mode = options(GROUPING, "How to group files")
        row.addWidget(self.mode)
        self.pick = button("Choose existing product…")
        self.pick.clicked.connect(self._pick)
        row.addWidget(self.pick)
        row.addStretch()
        body.addLayout(row)
        self.help = label("", "muted", wrap=True)
        body.addWidget(self.help)
        self.auto_mode = True
        self.mode.activated.connect(self._manual)
        self.mode.currentIndexChanged.connect(self._mode)
        self._mode()
        controls = QHBoxLayout()
        self.files = button("Add files…")
        self.folder = button("Add folder…")
        self.remove = button("Remove selected")
        clear = button("Clear")
        self.files.clicked.connect(self._files)
        self.folder.clicked.connect(self._folder)
        self.remove.clicked.connect(self._remove)
        for widget in (self.files, self.folder, self.remove, clear):
            controls.addWidget(widget)
        controls.addStretch()
        self.count = label("", "fine")
        controls.addWidget(self.count)
        body.addLayout(controls)
        self.paths = QListWidget()
        self.paths.setAccessibleName("Local files and folders to review")
        self.paths.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.paths.setAcceptDrops(False)
        clear.clicked.connect(self._clear)
        body.addWidget(self.paths, 1)
        self._count()
        body.addWidget(label("Drop local files or folders here. Review lists any skipped items.", "muted"))
        body.addWidget(label("Suggested product names", "section"))
        body.addWidget(label("Only the last file extension is removed. Original files keep their names.", "muted"))
        choices = QHBoxLayout()
        self.cleanup = []
        for n, title in enumerate(("Replace _ and + with spaces", "Remove list numbers", "Split CamelCase",
                                   "Capitalize first letter")):
            check = QCheckBox(title)
            check.setChecked(n < 2)
            choices.addWidget(check)
            self.cleanup.append(check)
        choices.addStretch()
        body.addLayout(choices)

    def _manual(self) -> None:
        self.auto_mode = False

    def _mode(self) -> None:
        mode = self.mode.currentData()
        self.pick.setVisible(mode == "existing")
        self.help.setText({
            "files": "Each file becomes a draft. Folders include all nested files, one draft per file.",
            "folder": "Keep all files and nested folders together. Each selected folder becomes a draft.",
            "children": "Each immediate subfolder becomes a draft. Loose files at the top level are listed separately.",
            "existing": self.target.label if self.target else "Choose a product by name or ID. Its details stay unchanged.",
        }[mode])

    def choose(self) -> Target | None:
        dialog = TargetProduct(self, self.catalog, self.jobs, self.selected)
        try:
            if dialog.exec() and dialog.selected:
                return Target.from_product(dialog.selected)
        finally:
            dialog.deleteLater()
        return None

    def _pick(self) -> None:
        self.target = self.choose() or self.target
        self._mode()

    def _files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Select files", "", "All files (*)", "", QFileDialog.Option.DontResolveSymlinks
        )
        self.add(tuple(Path(f) for f in files))

    def _folder(self) -> None:
        folder = choose_folder(self, "Select folder")
        if folder:
            if self.auto_mode and not self.paths.count() and self.mode.currentData() == "files":
                self.mode.setCurrentIndex(self.mode.findData("folder"))
            self.add((Path(folder),))

    def add(self, paths: tuple[Path, ...]) -> None:
        self.paths.addItems([str(p) for p in paths])
        self._count()

    def _remove(self) -> None:
        for index in sorted((i.row() for i in self.paths.selectedIndexes()), reverse=True):
            self.paths.takeItem(index)
        self._count()

    def _clear(self) -> None:
        self.paths.clear()
        self._count()

    def _count(self) -> None:
        self.count.setText(f"{self.paths.count():,} selected paths")

    def snapshot(self) -> tuple[tuple[Path, ...], str, Cleanup, Target | None]:
        paths = tuple(Path(self.paths.item(n).text()) for n in range(self.paths.count()))
        mode = self.mode.currentData()
        if mode == "existing" and not self.target:
            raise CatalogError("Choose an existing product first.")
        return paths, mode, Cleanup(*(c.isChecked() for c in self.cleanup)), self.target if mode == "existing" else None


class Properties(QWidget):
    """Populate only shared values. A field takes effect only after it is edited or checked."""

    def __init__(self) -> None:
        super().__init__()
        self.plan = Plan(())
        self.loading = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        left = QVBoxLayout()
        self.count = label("", "section")
        left.addWidget(self.count)
        self.products = QListWidget()
        self.products.setAccessibleName("Products to edit")
        self.products.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.products.itemSelectionChanged.connect(self._load)
        left.addWidget(self.products)
        select = self.select_all = button("Select all")
        select.clicked.connect(self.products.selectAll)
        left.addWidget(select)
        layout.addLayout(left, 2)
        right = QVBoxLayout()
        right.addWidget(label("Only checked fields change. Existing products keep their details.", "muted", wrap=True))
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        form = QWidget()
        self.fields: dict[str, QLineEdit | Names | ChoiceBox] = {}
        self.checks: dict[str, QCheckBox] = {}
        grid = QFormLayout(form)
        grid.setContentsMargins(4, 4, 12, 4)
        storage = options(MODES, "Storage")
        status = options({s: s.title() for s in STATUSES}, "Product status")
        for key, title, field in (
            ("mode", "Storage", storage), ("category", "Category", QLineEdit()),
            *((attr, LABELS[table], Names(LABELS[table], (), ())) for table, attr in GROUPS.items()),
            ("author", "Author", QLineEdit()), ("source_url", "Source URL", QLineEdit()),
            ("license", "License", QLineEdit()), ("status", "Status", status),
        ):
            self.fields[key] = field
            check = QCheckBox(title)
            self.checks[key] = check
            check.toggled.connect(self._dirty)
            field.setAccessibleName(title)
            if isinstance(field, ChoiceBox):
                field.currentIndexChanged.connect(lambda _, k=key: self._changed(k))
            else:
                editor = field.field if isinstance(field, Names) else field
                editor.textChanged.connect(lambda _, k=key: self._changed(k))
            grid.addRow(check, field)
        area.setWidget(form)
        right.addWidget(area, 1)
        actions = QHBoxLayout()
        self.reset = button("Reset fields")
        self.apply = button("Apply to selection")
        self.reset.clicked.connect(self._load)
        self.apply.clicked.connect(self._apply)
        actions.addStretch()
        actions.addWidget(self.reset)
        actions.addWidget(self.apply)
        right.addLayout(actions)
        layout.addLayout(right, 3)

    def populate(self, plan: Plan, choices: Choices) -> None:
        self.plan = plan
        self.products.blockSignals(True)
        self.products.clear()
        for g in plan.active:
            self.products.addItem(g.name)
            self.products.item(self.products.count()-1).setData(Qt.ItemDataRole.UserRole, g.token)
        available = dict(choices)
        category = self.fields["category"]
        assert isinstance(category, QLineEdit)
        suggestions = set(available["category"]) | {g.metadata.category for g in plan.active if not g.target}
        complete = QCompleter(sorted(suggestions - {""}, key=str.casefold), category)
        complete.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        category.setCompleter(complete)
        for group, attr in GROUPS.items():
            field = self.fields[attr]
            assert isinstance(field, Names)
            field.set_options(available[group])
        self.products.selectAll()
        self.products.blockSignals(False)
        self._load()

    def _tokens(self) -> set[str]:
        return {i.data(Qt.ItemDataRole.UserRole) for i in self.products.selectedItems()}

    def _load(self) -> None:
        self.loading = True
        chosen = self._tokens()
        groups = [g for g in self.plan.groups if g.token in chosen]
        self.count.setText(f"{len(groups):,} selected")
        for k, field in self.fields.items():
            values = {g.mode if k == "mode" else getattr(g.metadata, k) for g in groups if k == "mode" or not g.target}
            common = next(iter(values)) if len(values) == 1 else None
            self.checks[k].setChecked(False)
            for w in (field, self.checks[k]):
                w.setEnabled(bool(values))
            if isinstance(field, ChoiceBox):
                field.setPlaceholderText("Mixed")
                field.setCurrentIndex(field.findData(common) if common else -1)
            else:
                editor = field.field if isinstance(field, Names) else field
                editor.setPlaceholderText("Mixed" if len(values) > 1 else
                                          "Separate names with commas" if isinstance(field, Names) else "")
                editor.setText(encode_names(common) if isinstance(common, tuple) else common or "")
        self.loading = False
        self._dirty()

    def _changed(self, key: str) -> None:
        if not self.loading:
            self.checks[key].setChecked(True)

    def _dirty(self) -> None:
        if self.loading:
            return
        dirty = any(c.isChecked() for c in self.checks.values())
        self.products.setEnabled(not dirty)
        self.select_all.setEnabled(not dirty)
        self.reset.setEnabled(dirty)
        self.apply.setEnabled(dirty)

    def _apply(self) -> None:
        try:
            self.save()
        except CatalogError as exc:
            QMessageBox.warning(self, "Check properties", str(exc))

    def save(self) -> Plan:
        if not self.apply.isEnabled():
            return self.plan
        edits = {}
        for k, check in self.checks.items():
            if not check.isChecked():
                continue
            field = self.fields[k]
            if isinstance(field, ChoiceBox):
                if field.currentIndex() < 0:
                    raise CatalogError(f"Choose a value for {check.text()}.")
                edits[k] = field.currentData()
            else:
                edits[k] = field.names() if isinstance(field, Names) else field.text()
        mode = edits.pop("mode", None)
        chosen = self._tokens()
        result = []
        for g in self.plan.groups:
            if g.token in chosen:
                meta = g.metadata if g.target else replace(g.metadata, **edits).validated()
                g = replace(g, metadata=meta, mode=mode or g.mode)
            result.append(g)
        self.plan = replace(self.plan, groups=tuple(result))
        self._load()
        return self.plan
