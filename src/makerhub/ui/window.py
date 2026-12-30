from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QRect, QRunnable, Qt, QThreadPool, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent, QColor, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QDialog, QHBoxLayout, QMainWindow, QMessageBox,
    QProgressBar, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from makerhub.domain.backup import Restored
from makerhub.domain.models import Library, LibraryError, Problem, Theme, UpgradeRequired
from makerhub.services.library import LibraryManager, Request, UserSettings
from makerhub.services.automatic import AutomaticBackups
from makerhub.services.backups import Recovery
from makerhub.ui.automatic import AutomaticPanel
from makerhub.ui.recovery import RecoveryPanel
from makerhub.domain.catalog import CatalogError
from makerhub.ui.browser import Browser
from makerhub.ui.inventory import CurrencyDialog, Inventory
from makerhub.ui.production import ProductionPanel
from makerhub.ui.production_costs import ProductionPreferences
from makerhub.ui.resource_forms import edit
from makerhub.ui.reports import DashboardPanel, ReportsPanel
from makerhub.ui.sales import SalesPanel
from makerhub.ui.resources import Machines, Materials
from makerhub.ui.jobs import Jobs
from makerhub.ui.graphics import Icon
from makerhub.ui.pages import Chooser, Details, Settings
from makerhub.ui.theme import apply_theme
from makerhub.ui.widgets import CreateDialog, button, choose_folder, label, nav_button


class Results(QObject):
    finished = Signal(object)


class Activation(QRunnable):
    def __init__(self, manager: LibraryManager, request: Request, results: Results) -> None:
        super().__init__()
        self.manager = manager
        self.request = request
        self.results = results

    def run(self) -> None:
        try:
            self.results.finished.emit(self.manager.activate(self.request))
        except LibraryError as exc:
            self.results.finished.emit(exc.problem)
        except UpgradeRequired as exc:
            self.results.finished.emit(exc.with_traceback(None))


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication, manager: LibraryManager, profile: UserSettings,
                 accent: QColor, recovery: Recovery, automatic: AutomaticBackups, *,
                 logging_available: bool = True) -> None:
        super().__init__()
        self.app = app
        self.manager = manager
        self.profile = profile
        self.logging_available = logging_available
        self.accent = accent
        self.prefs = profile.load()
        self.current: Library | None = None
        self.request: Request | None = None
        self.busy = False
        self._closed = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.jobs = Jobs(self.pool, manager.events)
        self.results = Results(self)
        self.results.finished.connect(self._finished, Qt.ConnectionType.QueuedConnection)
        self.setWindowTitle("MakerHub")
        self.setMinimumSize(720, 440)
        self._build(recovery, automatic)
        self._restore_geometry()
        self._apply_theme()
        self.app.styleHints().colorSchemeChanged.connect(self._system_changed)
        self._warn(profile.warning)
        if self.prefs.last:
            last = self.prefs.last
            self.chooser.last.display(f"Last library    {last.root}")
            self.chooser.last.show()
            self.activate(Request(last.root, expected=last.library_id))
        else:
            self.chooser.create.setFocus()

    def _build(self, recovery: Recovery, automatic: AutomaticBackups) -> None:
        base = QWidget()
        self.setCentralWidget(base)
        row = QHBoxLayout(base)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._sidebar())
        scroll = self.scroller = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        canvas = QWidget()
        canvas.setObjectName("canvas")
        frame = QHBoxLayout(canvas)
        frame.setContentsMargins(32, 24, 32, 24)
        center = QWidget()
        center.setMaximumWidth(700)
        content = QVBoxLayout(center)
        content.setContentsMargins(0, 0, 0, 0)
        content.setSpacing(14)
        content.addStretch()
        self.pages = QStackedWidget()
        self.chooser = Chooser()
        self.details = Details()
        self.settings = Settings()
        for page in (self.chooser, self.details, self.settings):
            self.pages.addWidget(page)
        content.addWidget(self.pages)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setAccessibleName("Checking library")
        self.progress.hide()
        content.addWidget(self.progress)
        self.message = label("", "notice", wrap=True)
        self.message.hide()
        content.addWidget(self.message)
        self.retry = button("Retry")
        self.retry.hide()
        content.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignLeft)
        content.addStretch()
        frame.addWidget(center)
        scroll.setWidget(canvas)
        self.surface = QStackedWidget()
        self.surface.addWidget(scroll)
        self.browser = Browser(self.jobs)
        self.surface.addWidget(self.browser)
        self.recovery = RecoveryPanel(self.jobs, recovery, lambda: self.prefs, self.browser.flush)
        self.automatic = AutomaticPanel(automatic, self.jobs, lambda: self.prefs.theme,
                                        self.browser.flush, lambda: self.busy or self._closed)
        self.settings.layout().addWidget(self.automatic)
        self.settings.layout().addWidget(self.recovery)
        self.recovery.switched.connect(self._restored)
        self.inventory = Inventory(self.jobs)
        self.inventory.changed.connect(self.browser.reload)
        self.surface.addWidget(self.inventory)
        self.inventory_nav.clicked.connect(self._inventory)
        self.materials = Materials(self.jobs)
        self.machines = Machines(self.jobs)
        self.production = ProductionPanel(self.jobs)
        self.sales = SalesPanel(self.jobs)
        self.dashboard = DashboardPanel(self.jobs)
        self.reports = ReportsPanel(self.jobs)
        self.dashboard.open_reports.clicked.connect(self.reports_nav.click)
        editors = (self.materials, self.machines, self.production, self.sales)
        for editor in editors:
            editor.changed.connect(self.browser.reload)
        self.work_pages = (self.dashboard, *editors, self.reports)
        for nav, page in zip(self.work_nav, self.work_pages, strict=True):
            self.surface.addWidget(page)
            nav.clicked.connect(lambda checked=False, p=page: self._work(p))

        self.settings.production.clicked.connect(self._production_settings)
        self.settings.currency.clicked.connect(self._currency)
        workspace = QVBoxLayout()
        self.warning = label("", "notice", wrap=True)
        self.warning.setContentsMargins(23, 12, 23, 0)
        workspace.addWidget(self.warning)
        self.backup_alert = QWidget()
        alert = QHBoxLayout(self.backup_alert)
        alert.setContentsMargins(23, 12, 23, 0)
        self.backup_notice = label("", "notice", wrap=True)
        self.review_backups = button("Review backups")
        self.review_backups.clicked.connect(self._review_backups)
        alert.addWidget(self.backup_notice, 1)
        alert.addWidget(self.review_backups)
        self.backup_alert.hide()
        self.automatic.notice.connect(self._backup_notice)
        workspace.addWidget(self.backup_alert)
        workspace.addWidget(self.surface, 1)
        row.addLayout(workspace, 1)
        self.retry.clicked.connect(self._retry)
        self.chooser.create.clicked.connect(self._create)
        self.chooser.open.clicked.connect(self._open)
        self.chooser.cancel.clicked.connect(self._library)
        self.details.switch.clicked.connect(self._choose)
        self.chooser.themes.selected.connect(self._select_theme)
        self.settings.themes.selected.connect(self._select_theme)
        self.library_nav.clicked.connect(self._library)
        self.settings_nav.clicked.connect(self._settings)
        self.collections_nav.clicked.connect(self._collections)
        self.details_nav.clicked.connect(self._details)

    def _sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        sidebar.setFixedWidth(190)
        column = QVBoxLayout(sidebar)
        column.setContentsMargins(14, 19, 14, 15)
        column.setSpacing(3)
        logo = QHBoxLayout()
        logo.setContentsMargins(9, 0, 0, 0)
        logo.setSpacing(9)
        logo.addWidget(Icon("logo", 32))
        logo.addWidget(label("MakerHub", "brand"))
        logo.addStretch()
        column.addLayout(logo)
        column.addSpacing(12)
        self.dashboard_nav = nav_button("Dashboard", "dashboard")
        self.library_nav = nav_button("Library", "library")
        self.collections_nav = nav_button("Collections", "open")
        self.collections_nav.hide()
        self.inventory_nav = nav_button("Inventory", "inventory")
        self.inventory_nav.hide()
        self.materials_nav = nav_button("Materials", "materials")
        self.machines_nav = nav_button("Machines", "machines")
        self.production_nav = nav_button("Production", "production")
        self.sales_nav = nav_button("Sales", "sales")
        self.reports_nav = nav_button("Reports", "reports")
        sections = (self.materials_nav, self.machines_nav, self.production_nav, self.sales_nav, self.reports_nav)
        self.work_nav = (self.dashboard_nav, *sections)
        for nav in self.work_nav:
            nav.hide()
        self.settings_nav = nav_button("Settings", "settings")
        group = QButtonGroup(self)
        for nav in (self.dashboard_nav, self.library_nav, self.collections_nav, self.inventory_nav,
                    *sections, self.settings_nav):
            column.addWidget(nav)
            group.addButton(nav)
        self.library_nav.setChecked(True)
        column.addStretch()
        self.details_nav = nav_button("Library details", "info")
        self.details_nav.hide()
        group.addButton(self.details_nav)
        column.addWidget(self.details_nav)
        status = QHBoxLayout()
        status.setContentsMargins(10, 0, 0, 0)
        status.addWidget(Icon("pc", 17))
        self.status = label("No library open", "fine")
        status.addWidget(self.status)
        status.addStretch()
        column.addLayout(status)
        return sidebar

    def _restore_geometry(self) -> None:
        area = self.screen().availableGeometry()
        self.resize(min(1152, area.width()), min(758, area.height()))
        if self.prefs.bounds:
            frame = QRect(*self.prefs.bounds)
            for screen in QGuiApplication.screens():
                bounds = screen.availableGeometry()
                if bounds.contains(frame.topLeft()):
                    frame.setSize(frame.size().expandedTo(self.minimumSize()).boundedTo(bounds.size()))
                    frame.moveLeft(min(frame.x(), bounds.right() - frame.width() + 1))
                    frame.moveTop(min(frame.y(), bounds.bottom() - frame.height() + 1))
                    self.setGeometry(frame)
                    break
        if self.prefs.maximized:
            self.setWindowState(Qt.WindowState.WindowMaximized)

    def _warn(self, text: str) -> None:
        if not self.logging_available:
            text = (text + " Local logging is unavailable. Check profile permissions.").strip()
        self.warning.setText(text)
        self.warning.setVisible(bool(text))

    def _save(self) -> None:
        self.profile.save(self.prefs)
        self._warn(self.profile.warning)

    def _apply_theme(self) -> None:
        apply_theme(self.app, self.prefs.theme, self.accent)
        self.chooser.themes.show_choice(self.prefs.theme)
        self.settings.themes.show_choice(self.prefs.theme)

    def _select_theme(self, theme: Theme) -> None:
        self.prefs = replace(self.prefs, theme=theme)
        self._apply_theme()
        self._save()

    def _system_changed(self, scheme: Qt.ColorScheme) -> None:
        if self.prefs.theme == Theme.SYSTEM:
            QTimer.singleShot(0, self, self._apply_theme)

    def _show(self, page: QWidget) -> None:
        self.surface.setCurrentIndex(0)
        self.message.hide()
        self.retry.hide()
        self.pages.setCurrentWidget(page)
        self.scroller.verticalScrollBar().setValue(0)

    def _choose(self) -> None:
        self.chooser.cancel.setVisible(self.current is not None)
        self.chooser.title.setText("Switch library" if self.current else "Choose a library")
        self.chooser.last.setVisible(self.current is None and self.prefs.last is not None)
        self._show(self.chooser)
        self.chooser.open.setFocus()

    def _library(self) -> None:
        self.library_nav.setChecked(True)
        if self.current:
            self.surface.setCurrentWidget(self.browser)
            if self.browser.catalog is None:
                self.browser.start(self.manager.catalog, self.current.location.root.name)
            self.browser.search.setFocus()
        else:
            self._choose()

    def _collections(self) -> None:
        self._library()
        self.browser.collections(self.collections_nav)

    def _details(self) -> None:
        self._show(self.details)
        self.details.switch.setFocus()

    def _backup_notice(self, message: str) -> None:
        self.backup_notice.setText(message)
        self.backup_alert.setVisible(bool(message))

    def _review_backups(self) -> None:
        self.settings_nav.click()
        QTimer.singleShot(0, self, lambda: self.scroller.ensureWidgetVisible(self.automatic))

    def _production_settings(self) -> None:
        prod = self.manager.catalog.production
        try:
            dialog = ProductionPreferences(self, self.jobs.call(self, prod.settings))
            edit(dialog, dialog.value, self.jobs, prod.save_settings)
        except CatalogError as exc:
            self._warn(str(exc))

    def _settings(self) -> None:
        self._show(self.settings)
        self.recovery.refresh(self.current is not None)
        self.settings.production.setVisible(bool(self.current))
        self.settings.currency.setVisible(bool(self.current))
        if self.current:
            try:
                unit, locked = self.jobs.call(self, self.manager.catalog.workshop.currency)
                self.settings.currency.setText(f"Library currency    {unit.code}   ·   {unit.digits} decimals"
                                               + ("   ·   Locked" if locked else "     Change…"))
                self.settings.currency.setEnabled(not locked)
            except CatalogError as exc:
                self._warn(str(exc))
        self.settings.themes.options[self.prefs.theme].setFocus()

    def _restored(self, result: Restored) -> None:
        self.browser.detach()
        self.prefs = replace(self.prefs, theme=result.theme)
        self._apply_theme()
        self._finished(result.library)
        self.details_nav.setChecked(True)
        self._details()
        message = "Restored library open. Use Switch library to reopen another copy."
        if result.safety:
            message += f" Verified safety backup saved to {result.safety}."
        self.message.setText(message)
        self.message.show()

    def _work(self, page: Materials | Machines | ProductionPanel | SalesPanel | DashboardPanel | ReportsPanel) -> None:
        if self.current:
            self.surface.setCurrentWidget(page)
            page.start(self.manager.catalog)

    def _inventory(self) -> None:
        if self.current:
            self.surface.setCurrentWidget(self.inventory)
            self.inventory.start(self.manager.catalog)

    def _currency(self) -> None:
        shop = self.manager.catalog.workshop
        try:
            unit, locked = self.jobs.call(self, shop.currency)
            if locked:
                return
            dialog = CurrencyDialog(self, unit)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                choice = dialog.value()
                self.jobs.call(self, lambda: shop.set_currency(choice))
                self.browser.reload()
                self._settings()
            dialog.deleteLater()
        except CatalogError as exc:
            self._warn(str(exc))

    def _create(self) -> None:
        dialog = CreateDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.activate(Request(Path(dialog.folder.text().strip()), name=dialog.name.text()))
        dialog.deleteLater()

    def _open(self) -> None:
        if folder := choose_folder(self, "Open MakerHub library"):
            self.activate(Request(Path(folder)))

    def _retry(self) -> None:
        if self.request:
            self.activate(self.request)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.pages.setEnabled(not busy)
        self.library_nav.setEnabled(not busy)
        self.collections_nav.setEnabled(not busy)
        self.inventory_nav.setEnabled(not busy)
        for nav in self.work_nav:
            nav.setEnabled(not busy)
        self.details_nav.setEnabled(not busy)
        self.settings_nav.setEnabled(not busy)
        self.review_backups.setEnabled(not busy)
        self.progress.setVisible(busy)
        self.status.setText("Checking library…" if busy else
                            ("Library open" if self.current else "No library open"))

    def activate(self, request: Request) -> None:
        if self.busy or self._closed:
            return
        self.browser.flush()
        self.browser.detach()
        self.surface.setCurrentIndex(0)
        self.request = request
        self.message.hide()
        self.retry.hide()
        self._set_busy(True)
        self.pool.start(Activation(self.manager, request, self.results))

    @Slot(object)
    def _finished(self, result: Library | UpgradeRequired | Problem) -> None:
        if self._closed:
            return
        if isinstance(result, Library):
            self.current = result
            self.prefs = replace(self.prefs, last=result.location)
            self.details.display(result)
            self.pages.setCurrentWidget(self.details)
            self.collections_nav.show()
            self.inventory_nav.show()
            self.inventory.detach()
            self.automatic.attach()
            for nav in self.work_nav:
                nav.show()
            for page in self.work_pages:
                page.detach()
            self.details_nav.show()
            self._set_busy(False)
            self._library()
            self._save()
            return
        self._set_busy(False)
        self._choose()
        if isinstance(result, UpgradeRequired):
            self._confirm_upgrade(result)
            return
        self.message.setText(result.value)
        self.message.show()
        self.retry.setVisible(result in {Problem.BUSY, Problem.ACCESS, Problem.IO})
        if result == Problem.MISSING:
            self.chooser.open.setAccessibleName("Open library or locate a moved library")

    def _confirm_upgrade(self, upgrade: UpgradeRequired) -> None:
        library = upgrade.library
        confirm = QMessageBox.question(
            self, "Upgrade library?",
            f"Upgrade {library.location.root.name} from {library.revision} to {upgrade.target}?\n\n"
            "MakerHub will keep a verified copy of the original database in the recovery folder. "
            "Older versions may no longer open this library.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if confirm == QMessageBox.StandardButton.Yes:
            self.activate(Request(library.location.root, expected=library.location.library_id,
                                  approved=library))

    def closeEvent(self, event: QCloseEvent) -> None:
        if self.busy:
            self.message.setText("Please wait for the library check to finish before closing.")
            self.message.show()
            event.ignore()
            return
        bounds = self.normalGeometry() if self.isMaximized() or self.isMinimized() else self.geometry()
        self.prefs = replace(self.prefs, bounds=bounds.getRect(), maximized=self.isMaximized())
        self._save()
        self.shutdown()
        event.accept()

    def shutdown(self) -> None:
        if not self._closed:
            self._closed = True
            self.browser.flush()
            self.browser.detach()
            self.automatic.timer.stop()
            self.dashboard.detach()
            self.reports.detach()
            self.pool.waitForDone()
            self.manager.close()
