"""Small read-only views shared by Dashboard and Reports."""

from collections.abc import Callable
from decimal import Decimal
from html import escape
from threading import Event

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QHideEvent
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QHBoxLayout, QStackedWidget, QTableView, QVBoxLayout, QWidget,
)

from makerhub.domain.reports import Dashboard, Metric, Report, Table
from makerhub.services.catalog import Catalog
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ElidedLabel, label


class _Rows(QAbstractTableModel):
    def __init__(self, view: QTableView) -> None:
        super().__init__(view)
        self.table = Table((), ())

    def show_table(self, table: Table) -> None:
        self.beginResetModel()
        self.table = table
        self.endResetModel()

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.table.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.table.headers)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.table.headers[section]

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        value = self.table.rows[index.row()][index.column()]
        if role == Qt.ItemDataRole.TextAlignmentRole and isinstance(value, (int, Decimal)):
            return Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            text = "Unknown" if value is None else format(value, "f") if isinstance(value, Decimal) else str(value)
            if role == Qt.ItemDataRole.ToolTipRole:
                return "<qt>" + escape(text).replace("\n", "<br>") + "</qt>"
            return text


_WIDTH = {"Item": 174, "Type": 96, "Unit": 68, "On hand": 95, "Low at": 89, "ID or type": 115,
          "Activity": 156, "First item": 166, "Date": 106, "Business date": 119, "Event": 99,
          "Product": 165, "Material": 165, "Recipe": 215, "Note": 270, "Reference": 185,
          "Pieces": 72, "Good": 74, "Jobs": 70, "Line": 67, "Currency": 90,
          "Revenue": 104, "Cost": 92, "Est. margin": 111, "Product ID": 108, "Location": 120}


class ReportTable(QStackedWidget):
    def __init__(self, name: str) -> None:
        super().__init__()
        self.view = QTableView()
        self.view.setAccessibleName(name)
        self.rows = _Rows(self.view)
        self.view.setModel(self.rows)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.view.setAlternatingRowColors(True)
        self.view.setShowGrid(False)
        self.view.setWordWrap(False)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setDefaultSectionSize(35)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty = label("", "muted", wrap=True)
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.addWidget(self.view)
        self.addWidget(self.empty)

    def display(self, table: Table, empty: str) -> None:
        self.rows.show_table(table)
        self.empty.setText(empty)
        self.setCurrentWidget(self.view if table.rows else self.empty)
        if table.rows:
            for i, title in enumerate(table.headers):
                width = _WIDTH.get(title, 285 if title.endswith(" ID") and title != "Product ID" else 132)
                self.view.setColumnWidth(i, width)
            self.view.scrollToTop()
            self.view.horizontalScrollBar().setValue(0)


class MetricCard(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("panel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 11)
        layout.setSpacing(2)
        self.caption = ElidedLabel("fine")
        self.value = ElidedLabel("metric")
        layout.addWidget(self.caption)
        layout.addWidget(self.value)


class ReadPage(QWidget):
    """Only the newest query for the visible library can populate this page."""

    def __init__(self, jobs: Jobs, title: str, metrics: int = 4) -> None:
        super().__init__()
        self.jobs = jobs
        self.catalog: Catalog | None = None
        self.stop = Event()
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(23, 22, 23, 16)
        self.body.setSpacing(12)
        self.heading = QHBoxLayout()
        self.heading.addWidget(label(title, "title"), 1)
        self.body.addLayout(self.heading)
        self.error = label("", "notice", wrap=True)
        self.error.hide()
        self.body.addWidget(self.error)
        self.summary = QWidget()
        strip = QHBoxLayout(self.summary)
        strip.setContentsMargins(0, 0, 0, 0)
        strip.setSpacing(10)
        self.cards = [MetricCard() for _ in range(metrics)]
        for card in self.cards:
            strip.addWidget(card, 1)
        self.summary.hide()

    def metrics(self, values: tuple[Metric, ...]) -> None:
        for i, card in enumerate(self.cards):
            card.setVisible(i < len(values))
            if i < len(values):
                caption, value = values[i]
                card.caption.display(caption)
                card.value.display(value)
        self.summary.setVisible(bool(values))

    def start(self, catalog: Catalog) -> None:
        self.catalog = catalog
        self.refresh()

    def refresh(self) -> None:
        raise NotImplementedError

    def query[T: (Dashboard, Report)](self, read: Callable[[Callable[[], bool]], T],
                                     display: Callable[[T], None]) -> None:
        self.stop.set()
        stop = self.stop = Event()
        self.error.hide()
        self.summary.hide()

        def complete(result: T, error: str) -> None:
            if stop.is_set():
                return
            if error:
                self.error.setText(error)
                self.error.show()
                self.failed()
            else:
                display(result)

        self.jobs.submit(lambda: read(stop.is_set), complete)

    def failed(self) -> None:
        raise NotImplementedError

    def hideEvent(self, event: QHideEvent) -> None:
        if self.isHidden():
            self.stop.set()
        super().hideEvent(event)

    def detach(self) -> None:
        self.stop.set()
        self.catalog = None
        self.metrics(())
        self.error.hide()
