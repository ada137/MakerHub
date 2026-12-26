"""Opt-in controls and a wall-clock check for the current open library."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTime, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication, QDialog, QFrame, QHBoxLayout, QPlainTextEdit, QSpinBox, QStyleFactory, QTimeEdit,
    QVBoxLayout, QWidget,
)

from makerhub.domain.backup import Summary
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Theme
from makerhub.domain.schedules import MAX_KEEP, Issue, Policy, Schedule
from makerhub.services.automatic import AutomaticBackups
from makerhub.ui.file_dialogs import Form
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ElidedLabel, button, choose_folder, label


def _local(instant: datetime | None) -> str:
    return instant.astimezone().strftime("%d %b %Y, %H:%M") if instant else "Never"


class ScheduleDialog(Form):
    def __init__(self, parent: QWidget, service: AutomaticBackups, jobs: Jobs,
                 summary: Summary, current: Schedule | None) -> None:
        super().__init__(parent, "Automatic backups", 630, 500)
        self.service, self.jobs = service, jobs
        self.summary = summary
        self.target = current.target if current else None
        policy = current.policy if current else Policy()
        library = ElidedLabel("muted")
        library.display(str(summary.library.location.root))
        self.body.addWidget(library)
        row = QHBoxLayout()
        row.addWidget(label("Daily at"))
        self.daily = QTimeEdit(QTime(policy.daily.hour, policy.daily.minute))
        self.daily.setAccessibleName("Daily backup time")
        self.spin_style = QStyleFactory.create("Fusion")
        self.spin_style.setParent(self)
        self.daily.setStyle(self.spin_style)
        self.daily.setDisplayFormat("HH:mm")
        self.daily.setMinimumSize(95, 34)
        row.addWidget(self.daily)
        row.addWidget(label("local time", "muted"))
        row.addStretch()
        row.addWidget(label("Keep"))
        self.keep = QSpinBox()
        self.keep.setRange(1, MAX_KEEP)
        self.keep.setValue(policy.keep)
        self.keep.setAccessibleName("Automatic backups to keep")
        self.keep.setStyle(self.spin_style)
        self.keep.setAccelerated(True)
        self.keep.setMinimumSize(80, 34)
        row.addWidget(self.keep)
        row.addWidget(label("verified copies"))
        self.body.addLayout(row)
        self.body.addWidget(label(
            "Runs while this library is open. If a day is missed, MakerHub catches up once when it can.",
            "muted", wrap=True))
        destination = QHBoxLayout()
        destination.addWidget(label("Backup folder", "section"), 1)
        self.choose = button("Choose parent folder…")
        self.choose.clicked.connect(self._choose)
        destination.addWidget(self.choose)
        self.body.addLayout(destination)
        self.path = QPlainTextEdit()
        self.path.setAccessibleName("Automatic backup destination")
        self.path.setReadOnly(True)
        self.path.setFixedHeight(88)
        self.path.setPlaceholderText("Choose a private local folder, preferably on another drive.")
        self.body.addWidget(self.path)
        self.info = label("", "fine", wrap=True)
        self.body.addWidget(self.info)
        self.body.addWidget(label(
            f"Full, unencrypted copies include business data and external paths. "
            f"Keep separate copies of linked files ({len(summary.contents.links):,} excluded).",
            "muted", wrap=True))
        self.retention = label("", wrap=True)
        self.body.addWidget(self.retention)
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.body.addStretch()
        self.buttons("Save schedule" if current and current.enabled else "Enable backups")
        self.keep.valueChanged.connect(self._explain)
        self._explain()

    def _explain(self) -> None:
        count = self.keep.value()
        self.submit.setEnabled(self.target is not None)
        self.path.setPlainText(str(self.target.folder) if self.target else "")
        size = self.summary.required * (count + 1)
        self.info.setText(f"Allow about {(size + 1024**2 - 1) // 1024**2:,} MiB for {count} saved backups "
                          "and one new copy at the current library size.")
        self.retention.setText(
            f"After verifying a new backup, MakerHub keeps the newest {count} and removes older "
            "automatic copies it created in this folder. Manual and safety backups stay untouched.")

    def _choose(self) -> None:
        path = choose_folder(self, "Choose a parent for a new automatic backup folder")
        if not path:
            return
        try:
            self.target = self.jobs.call(self, lambda: self.service.select(Path(path)))
            self.error.hide()
        except CatalogError as exc:
            self.target = None
            self.error.setText(str(exc))
            self.error.show()
        self._explain()


class AutomaticPanel(QFrame):
    notice = Signal(str)

    def __init__(self, service: AutomaticBackups, jobs: Jobs, theme: Callable[[], Theme],
                 flush: Callable[[], None], busy: Callable[[], bool]) -> None:
        super().__init__()
        self.setObjectName("panel")
        self.service, self.jobs, self.theme = service, jobs, theme
        self.flush, self.busy = flush, busy
        self.state: Schedule | None = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.check)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(7)
        title = QHBoxLayout()
        title.addWidget(label("Automatic backups", "section"), 1)
        self.mode = label("", "muted")
        title.addWidget(self.mode)
        layout.addLayout(title)
        self.detail = label("", "muted", wrap=True)
        layout.addWidget(self.detail)
        self.destination = ElidedLabel("fine")
        layout.addWidget(self.destination)
        self.history = label("", "fine", wrap=True)
        layout.addWidget(self.history)
        actions = QHBoxLayout()
        self.edit = button("Set up…")
        self.run = button("Run now")
        self.run.setToolTip("Create a verified automatic copy and apply the retention setting.")
        self.pause = button("Turn off")
        self.retry = button("Reload settings")
        self.edit.clicked.connect(self._configure)
        self.run.clicked.connect(lambda: self._run(force=True))
        self.pause.clicked.connect(self._disable)
        self.retry.clicked.connect(self.attach)
        for action in (self.edit, self.run, self.pause, self.retry):
            actions.addWidget(action)
        actions.addStretch()
        layout.addLayout(actions)
        self.hide()

    def attach(self) -> None:
        """Read only the local receipt here. A missing drive must not block opening a library."""
        self.timer.stop()
        self.show()
        try:
            self._display(self.jobs.call(self, self.service.status))
        except CatalogError as exc:
            self._display(None, str(exc))

    def _display(self, state: Schedule | None, error: str = "") -> None:
        self.timer.stop()
        self.state = state
        enabled = bool(state and state.enabled)
        self.edit.setVisible(not error)
        self.retry.setVisible(bool(error))
        self.run.setVisible(enabled)
        self.pause.setVisible(enabled)
        self.destination.setVisible(state is not None)
        self.history.setVisible(state is not None)
        self.edit.setText("Edit schedule…" if enabled else "Set up…")
        self.mode.setText("Unavailable" if error else "On" if enabled else "Off")
        self.detail.setText("Schedule a daily copy for this library." if not error else "Check local settings.")
        self.destination.display("")
        self.history.clear()
        if state:
            self.destination.display(str(state.target.folder))
            self.history.setText(f"Last attempt   {_local(state.attempt)}     ·     "
                                 f"Last verified   {_local(state.verified)}")
            self.run.setText("Retry now" if state.issue not in (Issue.NONE, Issue.RETENTION) else "Run now")
            if enabled:
                policy = state.policy
                next_day = state.next_run.strftime("%d %b %Y")
                self.detail.setText(f"Daily at {policy.daily:%H:%M}   ·   Keep {policy.keep}   ·   Next due {next_day}")
                error = state.issue.message
                self.timer.start(500 if state.due(self.service.clock()) else 15000)
            else:
                self.detail.setText("Scheduling is off. Existing backups stay in their folder.")
        self.notice.emit(error)

    def _configure(self) -> None:
        self.timer.stop()
        self.flush()
        try:
            summary = self.jobs.transfer(self, "Checking library…", self.service.recovery.review)
            dialog = ScheduleDialog(self, self.service, self.jobs, summary, self.state)
            try:
                if dialog.exec() != QDialog.DialogCode.Accepted or dialog.target is None:
                    self._display(self.state)
                    return
                target = dialog.target
                policy = Policy(dialog.daily.time().toPython(), dialog.keep.value())
            finally:
                dialog.deleteLater()
            previous = self.state
            self._display(self.jobs.call(self, lambda: self.service.configure(target, policy, previous)))
        except CatalogError as exc:
            self.attach()
            self.notice.emit(str(exc))

    def _disable(self) -> None:
        if state := self.state:
            self.timer.stop()
            try:
                self._display(self.jobs.call(self, lambda: self.service.disable(state)))
            except CatalogError as exc:
                self.attach()
                self.notice.emit(str(exc))

    def check(self) -> None:
        state = self.state
        if not state or not state.enabled:
            return
        if not state.due(self.service.clock()):
            self.timer.start(15000)
        elif (self.busy() or self.jobs.pending or QApplication.activeModalWidget()
              or QApplication.activePopupWidget()):
            self.timer.start(1000)
        else:
            self._run(force=False)

    def _run(self, *, force: bool) -> None:
        state = self.state
        if not state or not state.enabled:
            return
        self.timer.stop()
        self.flush()
        theme = self.theme()
        try:
            updated = self.jobs.transfer(
                self.window(), "Creating and verifying automatic backup…",
                lambda update: self.service.run(state, theme, update, force=force),
            )
            self._display(updated)
        except CatalogError as exc:
            # Do not keep triggering an overdue slot if the claim itself could not be saved.
            self._display(None, str(exc))
