import os
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLineEdit, QMessageBox
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata
from makerhub.domain.costing import Material
from makerhub.domain.models import Theme
from makerhub.services.library import Request
from makerhub.ui.costs import CostEditor, LineEditor
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import Form
from makerhub.ui.inventory import CurrencyDialog
from makerhub.ui.stock import MovementDialog
from makerhub.ui.widgets import ChoiceBox
from makerhub.ui.window import MainWindow


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_workshop_controls(
    launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch, theme: Theme,
) -> None:
    ui = launch()
    ui._select_theme(theme)
    ui.activate(Request(tmp_path, "Inventory"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    product = ui.manager.catalog.create(Metadata("Test jig"))
    ui.settings_nav.click()
    assert ui.settings.currency.isEnabled()

    def currency(dialog: CurrencyDialog) -> int:
        show(dialog)
        dialog.code.setText("€")
        assert not dialog.submit.isEnabled()
        dialog.code.setText("czk")
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(CurrencyDialog, "exec", currency)
    ui.settings.currency.click()
    qtbot.waitUntil(lambda: not ui.browser.loading)
    ui.inventory_nav.click()
    inventory = ui.inventory
    assert inventory.isVisible() and inventory.rows[0].id == product.id

    def settings(dialog: Form) -> int:
        show(dialog)
        dialog.findChild(ChoiceBox).setEditText("Bench")
        dialog.findChild(QLineEdit, options=Qt.FindChildOption.FindDirectChildrenOnly).setText("4")
        dialog.submit.click()
        return dialog.result()

    moves = iter((("opening", "5"), ("use", "2")))

    def record(dialog: MovementDialog) -> int:
        show(dialog)
        assert dialog.place.currentText() == "Bench"
        reason, count = next(moves)
        dialog.reason.setCurrentIndex(dialog.reason.findData(reason))
        if reason == "use":
            dialog.amount.setText("6")
            assert not dialog.submit.isEnabled() and "Only 5" in dialog.info.text()
        dialog.amount.setText(count)
        assert dialog.submit.isEnabled()
        dialog.submit.click()
        return dialog.result()

    def line(dialog: LineEditor) -> int:
        show(dialog)
        if isinstance(dialog.line, Material):
            dialog.name.setText("PLA")
            dialog.quantity.setText("150")
            dialog.quote.setCurrentText("kg")
            dialog.price.setText("400")
        else:
            dialog.name.setText("Printer")
            dialog.minutes.setText("90")
            dialog.hourly.setText("12")
            dialog.watts.setText("200")
            dialog.tariff.setText("5")
        dialog.submit.click()
        assert dialog.result() == QDialog.DialogCode.Accepted
        return dialog.result()

    def edit(dialog: CostEditor) -> int:
        show(dialog)
        dialog.sale.setText("299")
        dialog.mode.setCurrentIndex(1)
        dialog.good.setText("4")
        dialog.labor.setText("30")
        dialog.consumables.setText("5")
        assert "Missing" in dialog.feedback.text()
        dialog.other.setText("0")
        dialog.material.click()
        dialog.machine.click()
        assert "114.50" in dialog.feedback.text() and "28.63" in dialog.feedback.text()
        dialog.tabs.setCurrentIndex(0)
        dialog.manual.setText("26")
        dialog.mode.setCurrentIndex(0)
        assert "26.00" in dialog.feedback.text()
        dialog.submit.click()
        return dialog.result()

    def details(dialog: Detail) -> int:
        show(dialog)
        assert dialog.tabs.currentWidget() == dialog.stock
        dialog.stock.settings.click()
        dialog.stock.record.click()
        dialog.stock.record.click()
        assert dialog.stock.stock.total == 3 and dialog.stock.stock.low
        dialog.stock.scope.setCurrentIndex(dialog.stock.scope.findText("Bench   ·   3"))
        assert dialog.stock.table.item(0, 4).text() == "3"
        dialog.stock.reverse.click()
        assert dialog.stock.stock.total == 5 and not dialog.stock.reverse.isEnabled()
        dialog.tabs.setCurrentWidget(dialog.costs)
        dialog.costs.edit.click()
        assert "26.00" in dialog.costs.selected.text() and "28.63" in dialog.costs.result.text()
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(Form, "exec", settings)
    monkeypatch.setattr(Detail, "exec", details)
    monkeypatch.setattr(MovementDialog, "exec", record)
    monkeypatch.setattr(CostEditor, "exec", edit)
    monkeypatch.setattr(LineEditor, "exec", line)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    inventory.open.click()
    qtbot.waitUntil(lambda: not ui.browser.loading)
    assert inventory.rows[0].stock == 5 and ui.browser.model.rows[0].cost == 2600
    inventory.filter.setCurrentText("Low stock")
    assert not inventory.rows
    ui.settings_nav.click()
    assert not ui.settings.currency.isEnabled()
    ui.close()
    ui = launch()
    qtbot.waitUntil(lambda: not ui.browser.loading)
    assert ui.browser.model.rows[0].stock == 5
    assert ui.manager.catalog.workshop.costs(product.id).sale == 29900
