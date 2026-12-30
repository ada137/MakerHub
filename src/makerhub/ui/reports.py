"""Workshop overview and dated ledger reports. Export exactly the table on screen."""

from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QDate
from PySide6.QtWidgets import QButtonGroup, QDateEdit, QFileDialog, QFrame, QHBoxLayout, QWidget

from makerhub.domain.catalog import CatalogError
from makerhub.domain.reports import Dashboard, Kind, Report, Request, Table
from makerhub.ui.jobs import Jobs
from makerhub.ui.report_views import ReadPage, ReportTable
from makerhub.ui.widgets import ChoiceBox, ElidedLabel, button, label

_EMPTY = Table((), ())


class DashboardPanel(ReadPage):
    def __init__(self, jobs: Jobs) -> None:
        super().__init__(jobs, "Dashboard", metrics=5)
        self.open_reports = button("View reports", "primary")
        self.heading.addWidget(self.open_reports)
        self.body.addWidget(self.summary)
        self.low = ReportTable("Low stock")
        self.recent = ReportTable("Recent activity")
        for title, description, table in (
            ("Low stock", "All locations combined", self.low),
            ("Recent activity", "Last 12 postings · newest first", self.recent),
        ):
            line = QHBoxLayout()
            line.addWidget(label(title, "section"), 1)
            line.addWidget(label(description, "fine"))
            self.body.addLayout(line)
            self.body.addWidget(table, 1)

    def _clear(self, message: str) -> None:
        self.low.display(_EMPTY, message)
        self.recent.display(_EMPTY, message)

    def detach(self) -> None:
        super().detach()
        self._clear("")

    def failed(self) -> None:
        self._clear("Dashboard unavailable.")

    def refresh(self) -> None:
        self._clear("Loading…")
        if self.catalog:
            self.query(self.catalog.reports.dashboard, self._show)

    def _show(self, data: Dashboard) -> None:
        self.metrics(data.counts)
        self.low.display(data.low, "No low stock alerts. Set thresholds in Inventory or Materials.")
        self.recent.display(data.recent, "Stock changes, production, sales and returns will appear here.")


def _date_edit(name: str) -> QDateEdit:
    field = QDateEdit()
    field.setObjectName("reportDate")
    field.setCalendarPopup(True)
    field.setKeyboardTracking(False)
    field.setDisplayFormat("yyyy-MM-dd")
    field.setAccessibleName(name)
    return field


_HINTS = {
    Kind.SALES: "Revenue less returns. Estimated margin uses the cost saved at sale.",
    Kind.PRODUCTION: "Accepted output by posting date. Costs, time and rejects are counted on completion and reversed together.",
    Kind.USE: "Use is positive. Corrections subtract use. Each unit has its own total.",
    Kind.STOCK: "Current balances by location. Status uses the total across all locations.",
    Kind.MATERIALS: "Current balances in each material’s stock unit. Status uses all locations.",
    Kind.STOCK_LOG: "All stock changes. Stock-only sales and returns do not affect revenue.",
    Kind.MATERIAL_LOG: "Receipts add stock. Consumption subtracts stock. Units are shown separately.",
}


class ReportsPanel(ReadPage):
    def __init__(self, jobs: Jobs) -> None:
        super().__init__(jobs, "Reports")
        self.current: Report | None = None
        self.csv = button("Export CSV…")
        self.xlsx = button("Export Excel…", "primary")
        self.csv.clicked.connect(lambda: self._export(".csv"))
        self.xlsx.clicked.connect(lambda: self._export(".xlsx"))
        self.heading.addWidget(self.csv)
        self.heading.addWidget(self.xlsx)
        filters = QHBoxLayout()
        self.kind = ChoiceBox()
        self.kind.setAccessibleName("Report")
        self.kind.addItems([k.value for k in Kind])
        self.period = ChoiceBox()
        self.period.setAccessibleName("Business dates")
        self.period.addItems(["All dates", "Today", "Month to date", "Last 30 days", "Custom dates"])
        self.grouping = QFrame()
        self.grouping.setObjectName("segments")
        mode = QHBoxLayout(self.grouping)
        mode.setContentsMargins(3, 3, 3, 3)
        mode.setSpacing(2)
        self.detail = button("Entries", "option")
        self.daily = button("Daily totals", "option")
        group = QButtonGroup(self.grouping)
        for option in (self.detail, self.daily):
            option.setCheckable(True)
            group.addButton(option)
            mode.addWidget(option)
        self.detail.setChecked(True)
        filters.addWidget(self.kind, 3)
        filters.addWidget(self.period, 2)
        filters.addWidget(self.grouping)
        self.body.addLayout(filters)
        self.dates = QWidget()
        custom = QHBoxLayout(self.dates)
        custom.setContentsMargins(0, 0, 0, 0)
        self.start_date = _date_edit("From date")
        self.end_date = _date_edit("Through date")
        custom.addWidget(label("From"))
        custom.addWidget(self.start_date)
        custom.addWidget(label("Through"))
        custom.addWidget(self.end_date)
        custom.addStretch()
        self.body.addWidget(self.dates)
        self.hint = label("", "muted", wrap=True)
        self.body.addWidget(self.hint)
        self.body.addWidget(self.summary)
        self.table = ReportTable("Report results")
        self.body.addWidget(self.table, 1)
        self.status = ElidedLabel("muted")
        self.body.addWidget(self.status)
        self.detach()
        self.kind.currentIndexChanged.connect(self.refresh)
        self.period.currentIndexChanged.connect(self.refresh)
        self.daily.toggled.connect(self.refresh)
        self.start_date.dateChanged.connect(self.refresh)
        self.end_date.dateChanged.connect(self.refresh)

    def _reset(self, message: str) -> None:
        self.current = None
        self.csv.setEnabled(False)
        self.xlsx.setEnabled(False)
        self.table.display(_EMPTY, message)
        self.status.display("")

    def detach(self) -> None:
        super().detach()
        self._reset("")
        self.kind.setCurrentIndex(0)
        self.period.setCurrentIndex(0)
        self.detail.setChecked(True)
        today = QDate.currentDate()
        self.start_date.setDate(today.addDays(-29))
        self.end_date.setDate(today)
        self.dates.hide()

    def failed(self) -> None:
        self._reset("Check the selected report and dates.")

    def _request(self, kind: Kind) -> Request:
        if kind.current:
            return Request(kind)
        end = date.today()
        match self.period.currentText():
            case "Today":
                start = end
            case "Month to date":
                start = end.replace(day=1)
            case "Last 30 days":
                start = end - timedelta(days=29)
            case "Custom dates":
                start, end = self.start_date.date().toPython(), self.end_date.date().toPython()
            case _:
                start = end = None
        return Request(kind, start, end, self.daily.isChecked())

    def refresh(self) -> None:
        if not self.catalog:
            return
        kind = Kind(self.kind.currentText())
        self.period.setVisible(not kind.current)
        self.grouping.setVisible(not kind.current)
        self.dates.setVisible(not kind.current and self.period.currentText() == "Custom dates")
        self.hint.setText(_HINTS[kind])
        self._reset("Loading…")
        request = self._request(kind)
        reports = self.catalog.reports
        self.query(lambda stop: reports.run(request, stop), self._show)

    def _show(self, report: Report) -> None:
        self.current = report
        self.metrics(report.metrics)
        self.table.display(report.table, "No matching records.")
        request = report.request
        period = "Current balances" if request.kind.current else "All business dates"
        if request.start:
            period = str(request.start) if request.start == request.end else f"{request.start} through {request.end}"
        count = len(report.table.rows)
        self.status.display(f"{count:,} {'row' if count == 1 else 'rows'}   ·   {period}")
        if report.missing:
            self.hint.setText(_HINTS[request.kind] + f"   Unknown cost in {report.missing:,} entries.")
        self.csv.setEnabled(True)
        self.xlsx.setEnabled(True)

    def _export(self, extension: str) -> None:
        report, catalog = self.current, self.catalog
        if not report or not catalog:
            return
        kind = "Excel" if extension == ".xlsx" else "CSV"
        name, _ = QFileDialog.getSaveFileName(
            self, f"Save a new {kind} report", f"{report.request.kind.value}{extension}",
            f"{kind} files (*{extension})", options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not name or self.current is not report or self.catalog is not catalog:
            return
        path = Path(name if name.casefold().endswith(extension) else name + extension)
        self.error.hide()
        try:
            self.jobs.batch(self, f"Exporting {kind}…", lambda update: catalog.files.exports.report(path, report, update))
            self.status.display(f"Saved {path}")
        except CatalogError as exc:
            self.error.setText(str(exc))
            self.error.show()
