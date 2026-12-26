"""One queue for library changes, database commands and file work."""

from collections.abc import Callable
from threading import Event
from time import monotonic
from typing import Any

from PySide6.QtCore import QEventLoop, QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtWidgets import QDialog, QProgressBar, QVBoxLayout, QWidget

from makerhub.domain.assets import Cancelled, Update
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError
from makerhub.services.gallery import Progress
from makerhub.services.library import Recorder
from makerhub.ui.widgets import button, label


class _Task(QRunnable):
    def __init__(self, owner: Jobs, token: int, operation: Callable[[], object]) -> None:
        super().__init__()
        self.owner, self.token, self.operation = owner, token, operation

    def run(self) -> None:
        try:
            value = self.operation()
        except Cancelled as exc:
            self.owner.finished.emit(self.token, exc, str(exc))
        except (CatalogError, LibraryError) as exc:
            self.owner.finished.emit(self.token, None, str(exc))
        except Exception:
            self.owner.events.record("catalog", "failed")
            self.owner.finished.emit(self.token, None, "Catalog operation failed. Check the drive and permissions.")
        else:
            self.owner.finished.emit(self.token, value, "")


class _BatchDialog(QDialog):
    """Remain modal while a cancelled import is rolling back."""

    progress = Signal(int, int)
    transfer = Signal(object, object, object, object)

    def __init__(self, parent: QWidget, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("MakerHub")
        self.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.setMinimumWidth(360)
        self.stop = Event()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)
        self.message = label(title, "section")
        layout.addWidget(self.message)
        self.details = label("", "muted")
        self.details.hide()
        layout.addWidget(self.details)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName(title)
        layout.addWidget(self.bar)
        self.cancel = button("Cancel")
        self.cancel.clicked.connect(self.reject)
        layout.addWidget(self.cancel, 0, Qt.AlignmentFlag.AlignRight)
        self.progress.connect(self._display, Qt.ConnectionType.QueuedConnection)
        self.transfer.connect(self._transfer, Qt.ConnectionType.QueuedConnection)

    @Slot(object, object, object, object)
    def _transfer(self, done: int, total: int, processed: int, size: int) -> None:
        if not total:
            return
        self.details.setText(f"{done:,} of {total:,} files    ·    {processed:,} bytes processed")
        self.details.show()
        self.bar.setRange(0, 1000)
        percent = processed / size if size else done / total
        self.bar.setValue(1000 if done == total else min(999, int(1000 * percent)))
        self.cancel.setDisabled(done == total or self.stop.is_set())

    @Slot(int, int)
    def _display(self, done: int, total: int) -> None:
        self.bar.setMaximum(total)
        self.bar.setValue(done)
        if done == total:
            self.cancel.setEnabled(False)

    def reject(self) -> None:
        if self.cancel.isEnabled():
            self.stop.set()
            self.cancel.setEnabled(False)
            self.message.setText("Cancelling…")


class Jobs(QObject):
    finished = Signal(int, object, str)

    def __init__(self, pool: QThreadPool, events: Recorder) -> None:
        super().__init__(pool)
        self.pool = pool
        self.events = events
        self._counter = 0
        self._previews: set[Event] = set()
        self._callbacks: dict[int, Callable[[Any, str], None]] = {}
        self.finished.connect(self._receive, Qt.ConnectionType.QueuedConnection)

    @Slot(int, object, str)
    def _receive(self, token: int, result: Any, error: str) -> None:
        self._callbacks.pop(token)(result, error)

    @property
    def pending(self) -> bool:
        return bool(self._callbacks)

    def interrupt_previews(self) -> None:
        for stop in self._previews:
            stop.set()

    def thumbnail(self, op: Callable[[Update], bytes | None], current: Callable[[], bool],
                  callback: Callable[[bytes | None, str], None]) -> None:
        """Yield to commands. Retry only if the page or detail request still exists."""
        stop = Event()
        self._previews.add(stop)

        def complete(image: bytes | None, error: str) -> None:
            self._previews.discard(stop)
            if current():
                if stop.is_set():
                    self.thumbnail(op, current, callback)
                else:
                    callback(image, error)

        def read() -> bytes | None:
            return None if stop.is_set() else op(lambda *_: not stop.is_set())

        self._enqueue(read, complete, -1)

    def submit(self, op: Callable[[], object], callback: Callable[[Any, str], None]) -> None:
        self.interrupt_previews()
        self._enqueue(op, callback, 0)

    def _enqueue(self, op: Callable[[], object], callback: Callable[[Any, str], None], priority: int) -> None:
        self._counter += 1
        self._callbacks[self._counter] = callback
        self.pool.start(_Task(self, self._counter, op), priority)

    def call[T](self, parent: QWidget, op: Callable[[], T], *, modal: bool = False) -> T:
        """Wait for a dialog command while dispatching worker completions and paint events."""
        loop = QEventLoop()
        outcome: list[Any] = []

        def accept(result: T, error: str) -> None:
            outcome.extend((result, error))
            loop.quit()

        self.submit(op, accept)
        if modal:
            loop.exec()
        else:
            loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        result, error = outcome
        if isinstance(result, Cancelled):
            raise result
        if error:
            raise CatalogError(error)
        return result

    def batch[T](self, parent: QWidget, title: str, op: Callable[[Progress], T]) -> T:
        dialog = _BatchDialog(parent, title)
        stop, report = dialog.stop, dialog.progress.emit

        def advance(done: int, total: int) -> bool:
            report(done, total)
            return not stop.is_set()

        dialog.show()
        try:
            return self.call(parent, lambda: op(advance), modal=True)
        finally:
            dialog.done(QDialog.DialogCode.Accepted)
            dialog.deleteLater()

    def transfer[T](self, parent: QWidget, title: str, op: Callable[[Update], T]) -> T:
        dialog = _BatchDialog(parent, title)
        stop, report = dialog.stop, dialog.transfer.emit
        last = 0.0

        def advance(done: int, count: int, processed: int, size: int) -> bool:
            nonlocal last
            now = monotonic()
            if now - last >= 0.05 or (count and done == count):
                last = now
                report(done, count, processed, size)
            return not stop.is_set()

        dialog.show()
        try:
            return self.call(parent, lambda: op(advance), modal=True)
        finally:
            dialog.done(QDialog.DialogCode.Accepted)
            dialog.deleteLater()
