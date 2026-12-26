from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, QModelIndex, QSize, Qt, QTimer
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QButtonGroup, QDialog, QHBoxLayout, QHeaderView, QLineEdit,
    QMenu, QStackedWidget, QTableView, QVBoxLayout, QWidget,
)

from makerhub.domain.catalog import SORTS, CatalogError, Cursor, Page, Product, Query, View
from makerhub.services.catalog import Catalog
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import TargetProduct
from makerhub.ui.import_setup import accept_copy
from makerhub.ui.import_wizard import BulkImport
from makerhub.ui.jobs import Jobs
from makerhub.ui.product_form import FilterDialog, ProductForm
from makerhub.ui.product_views import Grid, ProductsModel
from makerhub.ui.widgets import ChoiceBox, ElidedLabel, button, label


class Browser(QWidget):
    def __init__(self, jobs: Jobs) -> None:
        super().__init__()
        self.jobs = jobs
        self.setAcceptDrops(True)
        self.catalog: Catalog | None = None
        self.query = Query()
        self.view = View()
        self.history: list[Cursor | None] = [None]
        self.next_cursor: Cursor | None = None
        self.generation = 0
        self.loading = False
        self._applying = False
        self.delay = QTimer(self, interval=180, singleShot=True)
        self.delay.timeout.connect(self._search)
        self.resize_delay = QTimer(self, interval=200, singleShot=True)
        self.resize_delay.timeout.connect(self.flush)
        self.model = ProductsModel(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(23, 22, 23, 16)
        layout.setSpacing(12)
        self._header(layout)
        self._views(layout)
        self._foot(layout)
        for key, fn in (("Ctrl+I", self._bulk), ("Ctrl+N", self.create), ("Ctrl+F", self._find), ("Escape", self.clear)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(fn)

    def _header(self, layout: QVBoxLayout) -> None:
        top = QHBoxLayout()
        heading = QVBoxLayout()
        heading.setSpacing(2)
        heading.addWidget(label("Library", "title"))
        self.library_name = ElidedLabel("muted")
        heading.addWidget(self.library_name)
        top.addLayout(heading, 1)
        self.bulk_import = button("Import…")
        self.bulk_import.setToolTip("Import products and files (Ctrl+I)")
        self.bulk_import.clicked.connect(lambda: self._bulk())
        top.addWidget(self.bulk_import)
        self.import_files = button("Attach files…")
        self.import_files.clicked.connect(self._import_files)
        top.addWidget(self.import_files)
        self.new = button("+  New product", "primary")
        self.new.setAccessibleName("New product")
        self.new.clicked.connect(self.create)
        top.addWidget(self.new)
        layout.addLayout(top)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setAccessibleName("Search products")
        self.search.setPlaceholderText("Search products, tags or IDs")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda: self.delay.start())
        self.search.returnPressed.connect(self._submitted)
        tools.addWidget(self.search, 1)
        self.filters = button("Filters")
        self.filters.clicked.connect(self._filters)
        self.reset = button("Clear filters")
        self.reset.clicked.connect(self.clear)
        tools.addWidget(self.filters)
        tools.addWidget(self.reset)
        layout.addLayout(tools)
        self.summary = ElidedLabel("fine")
        layout.addWidget(self.summary)
        self.summary.hide()
        controls = QHBoxLayout()
        self.count = label("", "muted")
        controls.addWidget(self.count)
        controls.addStretch()
        self.sort = ChoiceBox()
        self.sort.setAccessibleName("Sort products")
        for field in ("Name", "ID", "Status", "Updated", "Stock", "Unit cost"):
            self.sort.addItems([field + "  ↑", field + "  ↓"])
        self.sort.currentIndexChanged.connect(self._sort_changed)
        controls.addWidget(self.sort)
        self.grid_mode, self.table_mode = button("Grid", "option"), button("Table", "option")
        group = QButtonGroup(self)
        for item, name in ((self.grid_mode, "grid"), (self.table_mode, "table")):
            item.setCheckable(True)
            group.addButton(item)
            item.clicked.connect(lambda checked=False, mode=name: self._mode(mode))
            controls.addWidget(item)
        layout.addLayout(controls)
        self.error = label("", "notice", wrap=True)
        layout.addWidget(self.error)
        self.error.hide()

    def _views(self, layout: QVBoxLayout) -> None:
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.grid = Grid(self.model)
        self.table = QTableView()
        self.table.setAccessibleName("Product table")
        self.table.setModel(self.model)
        self.table.setSelectionModel(self.grid.selectionModel())
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(58)
        self.table.setIconSize(QSize(46, 46))
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionsClickable(True)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setMinimumSectionSize(60)
        header.setMaximumSectionSize(2000)
        header.setSortIndicatorShown(True)
        header.sectionClicked.connect(self._column)
        header.sectionResized.connect(self._resized)
        for view in (self.grid, self.table):
            view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
            view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            view.activated.connect(self.open_product)
            self.stack.addWidget(view)
        self.empty = QWidget()
        box = QVBoxLayout(self.empty)
        box.addStretch()
        self.empty_title = label("", "section")
        self.empty_text = label("", "muted")
        self.empty_action = button("")
        self.empty_action.clicked.connect(self._empty_action)
        for widget in (self.empty_title, self.empty_text, self.empty_action):
            box.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch()
        self.stack.addWidget(self.empty)
        self.stack.setCurrentWidget(self.empty)

    def _foot(self, layout: QVBoxLayout) -> None:
        bar = QHBoxLayout()
        self.open = button("Open product")
        self.open.clicked.connect(lambda: self.open_product(self.grid.currentIndex()))
        self.open.setEnabled(False)
        self.grid.selectionModel().currentChanged.connect(self._selection)
        bar.addWidget(self.open)
        bar.addStretch()
        self.prev = button("Previous")
        self.next = button("Next")
        self.prev.clicked.connect(self._prev)
        self.next.clicked.connect(self._next)
        bar.addWidget(self.prev)
        bar.addWidget(self.next)
        layout.addLayout(bar)

    def _selection(self, current: QModelIndex, previous: QModelIndex) -> None:
        self.open.setEnabled(current.isValid() and not self.loading)

    def _find(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    def start(self, catalog: Catalog, name: str) -> None:
        self.detach()
        self.catalog = catalog
        self.library_name.display(name)
        self.model.replace(())
        self.error.hide()
        try:
            self.view = self.jobs.call(self, catalog.preferences)
        except CatalogError as exc:
            self.view = View()
            self._error(str(exc))
        self._applying = True
        self.sort.setCurrentIndex(SORTS.index(self.view.sort) * 2 + self.view.descending)
        widths = dict(self.view.widths)
        for i, size in enumerate((225, 112, 90, 165, 100, 121)):
            self.table.setColumnWidth(i, widths.get(SORTS[i], size))
        self._show_view()
        self._applying = False
        self.clear()

    def detach(self) -> None:
        self.jobs.interrupt_previews()
        self.generation += 1
        self.loading = False
        self.delay.stop()
        self.resize_delay.stop()
        self.catalog = None

    def _error(self, text: str) -> None:
        self.error.setText(text)
        self.error.setVisible(bool(text))

    def _remember(self) -> None:
        if self.catalog and not self._applying:
            catalog, view = self.catalog, self.view
            try:
                self.jobs.call(self, lambda: catalog.remember(view))
            except CatalogError as exc:
                self._error(str(exc))

    def _resized(self) -> None:
        if not self._applying:
            self.resize_delay.start()

    def flush(self) -> None:
        self.resize_delay.stop()
        if self.catalog:
            widths = tuple((name, self.table.columnWidth(i)) for i, name in enumerate(SORTS))
            if widths != self.view.widths:
                self.view = replace(self.view, widths=widths)
                self._remember()

    def _show_view(self) -> None:
        grid = self.view.mode == "grid"
        self.grid_mode.setChecked(grid)
        self.table_mode.setChecked(not grid)
        order = Qt.SortOrder.DescendingOrder if self.view.descending else Qt.SortOrder.AscendingOrder
        self.table.horizontalHeader().setSortIndicator(SORTS.index(self.view.sort), order)
        self.stack.setCurrentWidget((self.grid if grid else self.table) if self.model.rows else self.empty)

    def _mode(self, mode: str) -> None:
        previous = self.stack.currentWidget()
        self.view = replace(self.view, mode=mode)
        self._show_view()
        self._remember()
        target = self.grid if mode == "grid" else self.table
        if target.currentIndex().isValid():
            index = target.currentIndex().siblingAtColumn(0)
            if target != previous:
                target.selectionModel().setCurrentIndex(
                    index, QItemSelectionModel.SelectionFlag.ClearAndSelect | QItemSelectionModel.SelectionFlag.Rows
                )
            target.scrollTo(index)
        target.setFocus()

    def _column(self, index: int) -> None:
        descending = self.view.sort == SORTS[index] and not self.view.descending
        self.sort.setCurrentIndex(index * 2 + int(descending))

    def _sort_changed(self, index: int) -> None:
        if not self._applying:
            self.view = replace(self.view, sort=SORTS[index // 2], descending=bool(index % 2))
            self._remember()
            self.reload()

    def _submitted(self) -> None:
        text = self.search.text().strip()
        catalog = self.catalog
        if not catalog or not text.casefold().startswith("makerhub:"):
            self._search()
            return
        self.delay.stop()
        try:
            product = self.jobs.call(self, lambda: catalog.lookup(text))
        except CatalogError as exc:
            self._error(str(exc))
            self.search.selectAll()
            return
        self._error("")
        self.search.setText(self.query.search)
        self.delay.stop()
        self._details(product)

    def _search(self) -> None:
        self.delay.stop()
        if self.search.text().strip().casefold().startswith("makerhub:"):
            self._error("Press Enter to look up this code in the open library.")
            return
        self.query = replace(self.query, search=self.search.text())
        self.reload()

    def clear(self) -> None:
        self.search.clear()
        self.delay.stop()
        self.query = Query()
        self.reload()

    def _empty_action(self) -> None:
        if self.query == Query():
            self.create()
        else:
            self.clear()

    def _filters(self) -> None:
        if not self.catalog:
            return
        try:
            choices = self.jobs.call(self, self.catalog.choices)
        except CatalogError as exc:
            self._error(str(exc))
            return
        dialog = FilterDialog(self, choices, self.query)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.query = dialog.query(self.search.text())
            self.reload()
        dialog.deleteLater()

    def collections(self, anchor: QWidget) -> None:
        if not self.catalog:
            return
        try:
            names = dict(self.jobs.call(self, self.catalog.choices))["collection"]
        except CatalogError as exc:
            self._error(str(exc))
            return
        menu = QMenu(self)
        if not names:
            menu.addAction("Assign collections in the product form").setEnabled(False)
        for name in names:
            menu.addAction(name.replace("&", "&&")).setData(name)
        chosen = menu.exec(anchor.mapToGlobal(anchor.rect().bottomRight()))
        if chosen:
            self.search.clear()
            self.delay.stop()
            self.query = Query(filters=(("collection", (chosen.data(),)),))
            self.reload()
        menu.deleteLater()

    def _prev(self) -> None:
        if len(self.history) > 1:
            self.history.pop()
            self.reload(reset=False)

    def _next(self) -> None:
        if self.next_cursor:
            self.history.append(self.next_cursor)
            self.reload(reset=False)

    def reload(self, *, reset: bool = True, select: str = "") -> None:
        if self.catalog is None:
            return
        if reset:
            self.history = [None]
        self.generation += 1
        generation = self.generation
        self.loading = True
        self.open.setEnabled(False)
        self.prev.setEnabled(False)
        self.next.setEnabled(False)
        self.count.setText("Loading…")
        self._error("")
        catalog, query, view, cursor = self.catalog, self.query, self.view, self.history[-1]
        summary = [name for _, names in query.filters for name in names]
        if query.favorites:
            summary.append("Favorites")
        if query.archive != "live":
            summary.append("Archived only" if query.archive == "archived" else "All products")
        self.summary.display("   ·   ".join(summary))
        self.summary.setVisible(bool(summary))
        self.filters.setText(f"Filters ({len(summary)})" if summary else "Filters")
        self.reset.setVisible(query != Query())

        def ready(page: Page, error: str) -> None:
            if generation != self.generation:
                return
            self.loading = False
            if error:
                self._error(error)
                self.count.setText("Search failed")
                return
            if not page.rows and cursor is not None:
                self._prev()
                return
            self._display(page, select, reset)
            self._thumbnails(generation, 0)

        self.jobs.submit(lambda: catalog.browse(query, view, cursor), ready)

    def _display(self, page: Page, select: str, reset: bool) -> None:
        active = self.grid if self.view.mode == "grid" else self.table
        scroll = active.verticalScrollBar().value()
        self.model.replace(page.rows)
        self.next_cursor = page.next_cursor
        self.prev.setVisible(len(self.history) > 1)
        self.next.setVisible(bool(page.next_cursor))
        self.prev.setEnabled(True)
        self.next.setEnabled(True)
        self.count.setText(f"{page.count:,} product{'s' if page.count != 1 else ''}")
        self.open.setVisible(bool(page.rows))
        self._show_view()
        if not page.rows:
            empty = self.query == Query()
            self.empty_title.setText("Your library is empty" if empty else "No matching products")
            self.empty_text.setText("Add your first product and its photos." if empty
                                    else "Try a different search or filter.")
            self.empty_action.setText("New product" if empty else "Clear filters")
            return
        for i, row in enumerate(page.rows):
            if row.id == select:
                index = self.model.index(i, 0)
                active.selectionModel().setCurrentIndex(index, QItemSelectionModel.SelectionFlag.ClearAndSelect
                                                      | QItemSelectionModel.SelectionFlag.Rows)
                break
        active.verticalScrollBar().setValue(scroll if select and not reset else 0)

    def _thumbnails(self, generation: int, index: int) -> None:
        if generation != self.generation or self.catalog is None:
            return
        while index < len(self.model.rows):
            product = self.model.rows[index]
            if product.cover or product.has_files:
                break
            index += 1
        else:
            return
        catalog = self.catalog

        def done(data: bytes | None, error: str) -> None:
            if data:
                self.model.set_photo(index, data)
            self._thumbnails(generation, index + 1)

        self.jobs.thumbnail(lambda update: catalog.cover(product, update),
                            lambda: generation == self.generation, done)

    def create(self) -> None:
        if not self.catalog:
            return
        try:
            choices = self.jobs.call(self, self.catalog.choices)
            form = ProductForm(self, self.catalog, self.jobs, choices)
            if form.exec() == QDialog.DialogCode.Accepted and form.saved:
                self._details(form.saved, created=True)
            form.deleteLater()
        except CatalogError as exc:
            self._error(str(exc))

    def open_product(self, index: QModelIndex) -> None:
        if self.catalog and index.isValid() and not self.loading:
            try:
                self._details(self.model.rows[index.row()])
            except CatalogError as exc:
                self._error(str(exc))

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if self.catalog:
            accept_copy(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if self.catalog and (paths := accept_copy(event)):
            catalog = self.catalog
            QTimer.singleShot(0, self, lambda: self._bulk(paths) if self.catalog is catalog else None)

    def _bulk(self, paths: tuple[Path, ...] = ()) -> None:
        if not self.catalog:
            return
        index = self.grid.currentIndex()
        selected = self.model.rows[index.row()] if index.isValid() else None
        if selected and selected.archived_at is not None:
            selected = None
        wizard = BulkImport(self, self.catalog, self.jobs, selected, paths)
        wizard.exec()
        if wizard.saved and wizard.catalog is self.catalog:
            self.reload()
        wizard.deleteLater()
        self.bulk_import.setFocus()

    def _import_files(self) -> None:
        if not self.catalog:
            return
        index = self.grid.currentIndex()
        selected = self.model.rows[index.row()] if index.isValid() else None
        if selected and selected.archived_at is not None:
            selected = None
        target = TargetProduct(self, self.catalog, self.jobs, selected)
        try:
            if target.exec() == QDialog.DialogCode.Accepted and target.selected:
                self._details(target.selected, importing=True)
        except CatalogError as exc:
            self._error(str(exc))
        finally:
            target.deleteLater()

    def _details(self, product: Product, *, created: bool = False, importing: bool = False) -> None:
        dialog = Detail(self, self.catalog, self.jobs, product)
        if importing:
            dialog.tabs.setCurrentWidget(dialog.files)
            QTimer.singleShot(0, dialog, dialog.files.add.click)
        dialog.exec()
        # Recheck external cover candidates even if no catalog fields were edited.
        linked = not dialog.product.cover and any(a.path and not a.archived for a in dialog.files.rows)
        if created or dialog.changed or linked:
            if created:
                self.search.clear()
                self.delay.stop()
                self.query = Query()
            self.reload(reset=created, select=dialog.product.id)
        dialog.deleteLater()
        self.stack.currentWidget().setFocus()
