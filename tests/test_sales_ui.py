"""Drive actual sales controls through modal dialogs in disposable Windows libraries."""

from collections.abc import Callable
import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import Metadata
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.inventory import Movement
from makerhub.domain.labels import PREFIX
from makerhub.domain.models import Theme
from makerhub.services.library import Request
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import TargetProduct
from makerhub.ui.sale_forms import LineForm, ReceiptForm, ReturnForm, SaleForm
from makerhub.ui.window import MainWindow


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_sales_desktop(launch: Callable[[], MainWindow], qtbot: QtBot, tmp_path: Path,
                       monkeypatch: pytest.MonkeyPatch, theme: Theme) -> None:
    ui = launch()
    ui.resize(900, 600)
    ui._select_theme(theme)
    ui.activate(Request(tmp_path, "Market"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    shop = catalog.workshop
    a = catalog.create(Metadata("Coaster set"))
    b = catalog.create(Metadata("Žlutý drak"))
    for item in (a, b):
        lid = shop.stock(item.id).default
        shop.post(Movement(item.id, lid, "opening", 5))
    shop.save_costs(a.id, Costs(Currency(), manual=2600, sale=10000))
    warnings, reviews = [], []
    monkeypatch.setattr(QMessageBox, "warning", lambda _, title, text, *args: warnings.append(text))
    ui.sales_nav.click()
    panel = ui.sales
    assert panel.isVisible() and not panel.current and not panel.reverse.isEnabled()

    def choose(dialog: TargetProduct) -> int:
        show(dialog)
        dialog.search.setText(a.display_id)
        dialog.refresh()
        dialog.results.setCurrentRow(0)
        dialog.submit.click()
        return dialog.result()

    def line(dialog: LineForm) -> int:
        show(dialog)
        if dialog.product.id == a.id:
            assert dialog.price.text() == "100"
            dialog.qty.setText("3")
            dialog.discount.setText("1")
            assert "299.00 CZK" in dialog.hint.text()
        else:
            assert not dialog.price.text()
            dialog.price.setText("25")
        dialog.submit.click()
        return dialog.result()

    def check(dialog: ReceiptForm) -> int:
        show(dialog)
        reviews.append(dialog.text.toPlainText())
        if len(reviews) == 1:
            dialog.reject()
        else:
            dialog.submit.click()
        return dialog.result()

    def sale(dialog: SaleForm) -> int:
        show(dialog)
        assert not dialog.submit.isEnabled()
        dialog.reference.setText("Market 1")
        dialog.note.setText("Stall 3")
        dialog.add.click()
        dialog.modify.click()
        dialog.code.setText(PREFIX + b.id)
        qtbot.keyClick(dialog.code, Qt.Key.Key_Return)
        assert dialog.rows.rowCount() == 2 and "324.00 CZK" in dialog.total.text()
        dialog.submit.click()
        assert shop.stock(a.id).total == 5 and not catalog.sales.history()
        assert "Unknown unit cost" in reviews[0] and "5 → 2" in reviews[0]
        dialog.submit.click()
        return dialog.result()

    for cls, handler in ((TargetProduct, choose), (LineForm, line), (ReceiptForm, check), (SaleForm, sale)):
        monkeypatch.setattr(cls, "exec", handler)
    panel.new.click()
    assert not warnings and panel.current and panel.current.state == "Sold"
    assert panel.current.net.revenue == 32400 and panel.rows.item(0, 4).text() == "Unknown"
    assert shop.stock(a.id).total == 2 and shop.stock(b.id).total == 4
    panel.view.click()
    assert "Market 1" in reviews[-1] and "26.00 CZK (manual)" in reviews[-1]

    def partial(dialog: ReturnForm) -> int:
        show(dialog)
        assert not dialog.submit.isEnabled()
        dialog.quantities[0].setText("4")
        assert not dialog.submit.isEnabled()
        dialog.quantities[0].setText("1")
        assert "99.67 CZK" in dialog.total.text()
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(ReturnForm, "exec", partial)
    panel.partial.click()
    assert panel.current.state == "Partial return" and panel.current.net.revenue == 22433
    assert shop.stock(a.id).total == 3 and shop.stock(b.id).total == 4

    def full(dialog: ReturnForm) -> int:
        show(dialog)
        assert [f.text() for f in dialog.quantities] == ["2", "1"]
        assert all(f.isReadOnly() for f in dialog.quantities)
        assert "224.33 CZK" in dialog.total.text()
        dialog.submit.click()
        return dialog.result()

    def product(dialog: Detail) -> int:
        show(dialog)
        assert dialog.product.id == a.id
        dialog.tabs.setCurrentWidget(dialog.sales)
        assert dialog.sales.current == panel.current
        dialog.sales.reverse.click()
        assert not dialog.sales.partial.isEnabled()
        dialog.tabs.setCurrentWidget(dialog.stock)
        assert not dialog.stock.reverse.isEnabled()
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(ReturnForm, "exec", full)
    monkeypatch.setattr(Detail, "exec", product)
    panel.code.setText(a.display_id)
    panel.find.click()
    assert not warnings and panel.current.state == "Returned" and not panel.reverse.isEnabled()
    assert panel.current.net.revenue == 0 and shop.stock(a.id).total == shop.stock(b.id).total == 5
    panel.view.click()
    assert "AFTER RETURNS" in reviews[-1] and "Refund 99.67 CZK" in reviews[-1]
    ui.activate(Request(tmp_path, "Empty"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    ui.sales_nav.click()
    assert not panel.items and not panel.current and not panel.view.isEnabled()
