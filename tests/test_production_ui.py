"""Exercise production through real Windows controls in a disposable, offline library."""

from collections.abc import Callable
import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from pytestqt.qtbot import QtBot

from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import SCALE
from makerhub.domain.models import Theme
from makerhub.services.library import Request
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import TargetProduct
from makerhub.ui.job_forms import CompletionForm, PlanForm, RecordForm, ReverseJobForm
from makerhub.ui.production import ProductionPanel
from makerhub.ui.recipes import InputForm, RecipeForm, StepForm
from makerhub.ui.resource_forms import MachineForm, MaterialForm, MaterialMovementForm, choose
from makerhub.ui.window import MainWindow


def show(dialog: QDialog) -> None:
    if os.environ.get("MAKERHUB_DESKTOP_TEST") != "1":
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
    dialog.show()
    QApplication.processEvents()


@pytest.mark.parametrize("theme", [Theme.LIGHT, Theme.DARK])
def test_production_desktop(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                            monkeypatch: pytest.MonkeyPatch, theme: Theme) -> None:
    ui = launch()
    ui._select_theme(theme)
    ui.activate(Request(tmp_path, "Workroom"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Figure", materials=("Grey resin",)))
    source = tmp_path / "figure.ctb"
    source.write_bytes(b"fixture")
    asset, = catalog.files.import_files(product.id, catalog.files.review([source]).accepted)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _, title, text, *a: warnings.append(text))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    def material(dialog: MaterialForm) -> int:
        show(dialog)
        dialog.name.setCurrentText("Grey resin")
        dialog.kind.setText("UV")
        choose(dialog.unit, "L")
        dialog.rate.setText("500")
        dialog.threshold.setText("0.1")
        dialog.supplier.setText("Local")
        choose(dialog.unit, "mL")
        assert dialog.rate.text() == "0.5" and dialog.threshold.text() == "100"
        choose(dialog.unit, "L")
        assert dialog.rate.text() == "500" and dialog.threshold.text() == "0.1"
        dialog.submit.click()
        return dialog.result()

    def opening(dialog: MaterialMovementForm) -> int:
        show(dialog)
        assert dialog.reason.currentData() == "opening"
        choose(dialog.unit, "mL")
        dialog.qty.setText("250")
        assert "250 mL" in dialog.balance.text()
        dialog.submit.click()
        return dialog.result()

    def machine(dialog: MachineForm) -> int:
        show(dialog)
        dialog.name.setText("Resin printer")
        dialog.model.setText("Workshop")
        dialog.watts.setText("100")
        dialog.hourly.setText("20")
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(MaterialForm, "exec", material)
    monkeypatch.setattr(MachineForm, "exec", machine)
    monkeypatch.setattr(MaterialMovementForm, "exec", opening)
    qtbot.keyClick(ui.materials_nav, Qt.Key.Key_Space)
    assert ui.materials.isVisible() and not ui.materials.modify.isEnabled()
    ui.materials.add.click()
    assert not warnings and ui.materials.current.profile.name == "Grey resin"
    ui.materials.post.click()
    assert ui.materials.current.total == 250*SCALE and ui.materials.history.rowCount() == 1
    ui.machines_nav.click()
    ui.machines.add.click()
    assert not warnings and ui.machines.current.name == "Resin printer"
    ui.machines.archive.click()
    assert ui.machines.current.archived
    ui.machines.archive.click()
    mid = ui.machines.current.id
    ui.library_nav.click()

    def material_line(dialog: InputForm) -> int:
        show(dialog)
        assert dialog.unit.currentText() == "mL"
        dialog.qty.setText("150" if dialog.actual else "25")
        dialog.submit.click()
        return dialog.result()

    names = iter(("Print", "Wash"))

    def step(dialog: StepForm) -> int:
        show(dialog)
        name = next(names)
        dialog.name.setText(name)
        if name == "Print":
            choose(dialog.machine, mid)
            dialog.duration.hours.setValue(2)
            dialog.settings.setText("0.05 mm")
            dialog.inputs.add.click()
            assert dialog.inputs.rows.rowCount() == 1
            dialog.pins.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.submit.click()
        return dialog.result()

    def recipe(dialog: RecipeForm) -> int:
        show(dialog)
        dialog.name.setText("Resin batch")
        dialog.add.click()
        dialog.add.click()
        assert len(dialog.steps) == 2
        dialog.up.click()
        assert dialog.steps[0].name == "Wash"
        dialog.down.click()
        assert dialog.steps[0].name == "Print"
        dialog.submit.click()
        return dialog.result()

    def plan(dialog: PlanForm) -> int:
        show(dialog)
        assert "figure.ctb" in dialog.details.toPlainText()
        dialog.count.setText("5")
        dialog.submit.click()
        return dialog.result()

    for cls, handler in ((InputForm, material_line), (StepForm, step), (RecipeForm, recipe), (PlanForm, plan)):
        monkeypatch.setattr(cls, "exec", handler)
    detail = Detail(ui, catalog, ui.jobs, catalog.get(product.id))
    show(detail)
    panel = detail.production
    detail.tabs.setCurrentWidget(panel)
    panel.add.click()
    assert not warnings and panel.recipes[0].steps[0].revisions == (asset.current.id,)
    panel.plan.click()
    assert not warnings and panel.current.planned == 5
    job = panel.current
    detail.reject()
    ui.production_nav.click()
    assert ui.production.current == job

    def choose_product(dialog: TargetProduct) -> int:
        show(dialog)
        dialog.search.setText(product.display_id)
        dialog.refresh()
        assert len(dialog.rows) == 1
        dialog.results.setCurrentRow(0)
        dialog.submit.click()
        return dialog.result()

    opened = []

    def for_product(dialog: QDialog) -> int:
        show(dialog)
        view = dialog.findChild(ProductionPanel)
        opened.append(view.current)
        assert view.product.id == product.id and view.versions.count() == 1
        dialog.reject()
        return dialog.result()

    with monkeypatch.context() as picker:
        picker.setattr(TargetProduct, "exec", choose_product)
        picker.setattr(QDialog, "exec", for_product)
        ui.production.pick.click()
    assert opened == [job]
    receipts = []

    def confirm(dialog: RecordForm) -> int:
        show(dialog)
        text = dialog.summary.toPlainText()
        receipts.append(text)
        assert "figure.ctb" in text and "0.15 L" in text and "116.00 CZK" in text
        if len(receipts) == 1:
            dialog.reject()
        else:
            dialog.submit.click()
        return dialog.result()

    def finish(dialog: CompletionForm) -> int:
        show(dialog)
        dialog.good.clear()
        with pytest.raises(CatalogError, match="good pieces"):
            dialog.value()
        dialog.good.setText("4")
        dialog.rejected.setText("1")
        dialog.tabs.setCurrentIndex(1)
        first = dialog.steps[0]
        assert first.inputs.items[0].quantity == 125*SCALE
        first.inputs.modify.click()
        first.energy.setText("5")
        dialog.submit.click()
        assert catalog.production.jobs()[0].state == "Planned"
        assert not catalog.workshop.stock(product.id).entries
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(RecordForm, "exec", confirm)
    monkeypatch.setattr(CompletionForm, "exec", finish)
    ui.production.open.click()
    assert not warnings and ui.production.current.state == "Completed"
    assert catalog.workshop.stock(product.id).total == 4 and len(receipts) == 2
    ui.production.open.click()
    assert len(receipts) == 3
    ui.production.estimate.click()
    assert catalog.workshop.costs(product.id).effective == 2900
    ui.materials_nav.click()
    assert ui.materials.current.low and ui.materials.current.total == 100*SCALE
    assert not ui.materials.reverse.isEnabled()
    ui.production_nav.click()

    def undo(dialog: ReverseJobForm) -> int:
        show(dialog)
        assert not dialog.submit.isEnabled()
        assert "0.1 L" in dialog.summary.toPlainText() and "0.25 L" in dialog.summary.toPlainText()
        dialog.reason.setText("Correction")
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(ReverseJobForm, "exec", lambda d: QDialog.DialogCode.Rejected)
    ui.production.reverse.click()
    assert catalog.workshop.stock(product.id).total == 4
    monkeypatch.setattr(ReverseJobForm, "exec", undo)
    ui.production.reverse.click()
    assert ui.production.current.reversed and not ui.production.reverse.isEnabled()
    assert catalog.workshop.stock(product.id).total == 0
    assert catalog.workshop.costs(product.id).effective == 2900
    ui.materials_nav.click()
    assert ui.materials.current.total == 250*SCALE and not ui.materials.current.low
    ui.activate(Request(tmp_path, "Another"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    ui.materials_nav.click()
    assert not ui.materials.current and not ui.materials.entries
    ui.production_nav.click()
    assert not ui.production.items and not warnings
