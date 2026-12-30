"""Exercise report navigation, data, filters and both Save actions in disposable libraries."""

from collections.abc import Callable
import csv
from datetime import date
from pathlib import Path

from openpyxl import load_workbook
import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QFileDialog
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.inventory import Movement
from makerhub.domain.models import Theme
from makerhub.domain.reports import Kind
from makerhub.domain.sales import Sale, SaleLine
from makerhub.services.library import Request
from makerhub.ui.window import MainWindow


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_reports_desktop(launch: Callable[[], MainWindow], qtbot: QtBot, tmp_path: Path,
                         monkeypatch: pytest.MonkeyPatch, theme: Theme) -> None:
    ui = launch()
    ui.resize(900, 600)
    ui._select_theme(theme)
    assert not ui.dashboard_nav.isVisible() and not ui.reports_nav.isVisible()
    ui.activate(Request(tmp_path, "Market"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    assert ui.browser.isVisible()
    catalog = ui.manager.catalog
    shop = catalog.workshop
    pid = catalog.create(Metadata("Žlutý drak")).id
    lid = shop.stock(pid).default
    shop.configure(pid, lid, 3)
    shop.post(Movement(pid, lid, "opening", 5))
    shop.save_costs(pid, Costs(Currency(), manual=2600, sale=10000))
    original = catalog.sales.post(Sale((SaleLine(pid, lid, 3, 10000, 100),), date(2024, 2, 29), "Spring fair"))
    ui.dashboard_nav.click()
    dashboard = ui.dashboard
    qtbot.waitUntil(lambda: dashboard.summary.isVisible())
    assert [card.value.full_text for card in dashboard.cards] == ["1", "2", "0", "0", "1"]
    assert dashboard.low.rows.table.rows[0][0] == "Žlutý drak"
    assert dashboard.recent.rows.table.rows[0][1] == "Sale"
    dashboard.open_reports.click()
    panel = ui.reports
    qtbot.waitUntil(lambda: panel.current is not None)
    assert panel.isVisible() and ui.reports_nav.isChecked()
    assert panel.current.table.rows[0][2] == "Žlutý drak"
    assert panel.cards[-1].value.full_text == "221.00 CZK"
    assert panel.table.rows.index(0, 5).data() == "299.00"
    ui.library_nav.click()
    catalog.sales.post(original.reverse(day=date(2024, 3, 1)))
    ui.reports_nav.click()
    qtbot.waitUntil(lambda: panel.current is not None)
    assert len(panel.current.table.rows) == 2
    panel.period.setCurrentText("Today")
    panel.period.setCurrentText("Last 30 days")
    panel.period.setCurrentText("Month to date")
    panel.period.setCurrentText("Custom dates")
    panel.start_date.setDate(QDate(2024, 3, 1))
    panel.end_date.setDate(QDate(2024, 2, 29))
    qtbot.waitUntil(lambda: panel.error.isVisible())
    assert "start date" in panel.error.text() and not panel.csv.isEnabled() and not panel.current
    panel.end_date.setDate(QDate(2024, 3, 1))
    panel.daily.click()
    qtbot.waitUntil(lambda: panel.current is not None)
    assert panel.current.request.daily and len(panel.current.table.rows) == 1
    assert panel.cards[1].value.full_text == "-299.00 CZK"
    assert panel.current.table.rows[0][0] == date(2024, 3, 1)
    assert ui.width() == 900 and ui.height() == 600
    path = tmp_path / "Returns"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(path), ""))
    panel.csv.click()
    with path.with_suffix(".csv").open(newline="", encoding="utf-8-sig") as file:
        row, = csv.DictReader(file)
        assert row["Revenue"] == "-299.00" and row["Currency"] == "CZK"
    panel.csv.click()
    assert panel.error.isVisible() and "already exists" in panel.error.text()
    panel.xlsx.click()
    book = load_workbook(path.with_suffix(".xlsx"))
    assert book.active["D2"].value == -299 and book.active.max_row == 2
    book.close()
    assert "Saved" in panel.status.full_text and not panel.error.isVisible()
    for kind in Kind:
        panel.kind.setCurrentText(kind.value)
        qtbot.waitUntil(lambda: panel.current is not None)
        assert panel.current.request.kind == kind
        assert panel.period.isVisible() != kind.current
        assert panel.dates.isVisible() != kind.current
        if kind == Kind.STOCK:
            assert panel.current.table.rows[0][3] == 5
    panel.kind.setCurrentText(Kind.SALES.value)
    ui.dashboard_nav.click()
    qtbot.waitUntil(lambda: dashboard.summary.isVisible())
    assert dashboard.low.empty.isVisible() and dashboard.cards[1].value.full_text == "5"
    ui.activate(Request(tmp_path, "Empty"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    assert not panel.current and not dashboard.recent.rows.table.rows
    ui.reports_nav.click()
    qtbot.waitUntil(lambda: panel.current is not None)
    assert not panel.current.table.rows and panel.table.empty.isVisible()
    assert not panel.daily.isChecked() and panel.period.currentText() == "All dates"
