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
from makerhub.domain.production import Step
from makerhub.services.library import Request
from makerhub.ui.detail import Detail
from makerhub.ui.file_dialogs import TargetProduct
from makerhub.ui.job_forms import CompletionForm, PlanForm, RecordForm, ReverseJobForm
from makerhub.ui.production import ProductionPanel
from makerhub.ui.production_costs import CostAdjustment, ProductionPreferences
from makerhub.ui.recipes import InputForm, JobRecipeForm, RecipeConfirmation, RecipeForm, StepForm
from makerhub.ui.sale_forms import LineForm, ReceiptForm, SaleForm
from makerhub.ui.stock import MovementDialog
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
        with pytest.raises(CatalogError, match="accepted pieces"):
            dialog.value()
        dialog.good.setText("4")
        dialog.rejected.setText("1")
        dialog.note.setText("One rejected")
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


@pytest.mark.parametrize("rejections", [0, 2])
def test_row_actions_and_pending_totals(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                                        monkeypatch: pytest.MonkeyPatch, rejections: int) -> None:
    ui = launch()
    ui.resize(900, 600)
    ui.activate(Request(tmp_path, "Jobs"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    pid = catalog.create(Metadata("Gift")).id
    prod = catalog.production
    recipe = prod.save_recipe(pid, "Main", (Step("Print"),))
    for _ in range(2):
        prod.schedule(recipe.id, 5, catalog.workshop.stock(pid).default)
    ui.production_nav.click()
    panel = ui.production
    assert panel.current.state == "Planned"
    assert panel.accepted.isVisible() and panel.rows.rowCount() == 2
    panel.accepted.setText("3")
    panel.rejected.setText("1")
    assert "+3" in panel.preview.full_text
    buttons = QMessageBox.StandardButton
    answers = iter([buttons.Cancel, buttons.Save, buttons.Discard])
    monkeypatch.setattr(QMessageBox, "question", lambda *args: next(answers))
    panel.rows.selectRow(1)
    assert panel.rows.currentRow() == 0 and panel.accepted.text() == "3"
    panel.rows.selectRow(1)
    assert panel.rows.currentRow() == 1 and panel.accepted.text() == "0"
    panel.accepted.setText("2")
    panel.rows.selectRow(0)
    assert panel.current.percent == 60 and panel.early.isVisible()
    panel.save.click()
    assert catalog.workshop.stock(pid).total == 3
    prompts = []

    def answer(*args) -> QMessageBox.StandardButton:
        prompts.append(args[2])
        return buttons.No if len(prompts) % 2 else buttons.Yes

    monkeypatch.setattr(QMessageBox, "question", answer)
    panel.delete.trigger()
    assert not panel.current.archived and "Stock remains available" in prompts[-1]
    panel.delete.trigger()
    assert all(not job.archived for job in panel.items)
    panel.filter.setCurrentText("Archived")
    assert panel.current.archived
    panel.restore.click()
    assert panel.current.accepted == 3 and panel.current.started
    for status in ("Planned", "In progress", "Cancelled"):
        panel.duplicate.click()
        if status != "Planned":
            panel.start_job.click()
        if rejections:
            panel.rejected.setText(str(rejections))
            panel.save.click()
        if status == "Cancelled":
            panel._transition("cancel")
            panel.filter.setCurrentText("Cancelled")
        before = prod.jobs()
        assert panel.current.state == status
        panel.delete.trigger()
        assert len(prod.jobs()) == len(before) and f"Rejected {rejections}" in prompts[-1]
        panel.delete.trigger()
        assert len(prod.jobs()) == len(before) - 1
        panel.filter.setCurrentText("In progress")
    assert catalog.workshop.stock(pid).total == 3 and not panel.error.isVisible()


def test_quick_controls_and_cost_review(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                                        monkeypatch: pytest.MonkeyPatch) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Plans"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Token"))
    prod = catalog.production
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _, title, text, *a: warnings.append(text))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    def preferences(dialog: ProductionPreferences) -> int:
        show(dialog)
        dialog.fields[2].setChecked(True)
        dialog.fields[1].click()
        assert dialog.fields[2].isChecked() and dialog.fields[2].isEnabled() == dialog.fields[1].isChecked()
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(ProductionPreferences, "exec", preferences)
    ui.settings_nav.click()
    ui.settings.production.click()
    assert not prod.settings().track_costs
    detail = Detail(ui, catalog, ui.jobs, product)
    show(detail)
    panel = detail.production
    detail.tabs.setCurrentWidget(panel)

    def plan(dialog: PlanForm) -> int:
        show(dialog)
        assert dialog.version.currentText() == "No recipe" and not dialog.total.isVisible()
        dialog.count.setText("5")
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(PlanForm, "exec", plan)
    panel.plan.click()
    assert panel.current.planned == 5 and not panel.current.recipe
    panel.accepted.setText("3")
    panel.rejected.setText("1")
    panel.save.click()
    assert panel.current.percent == 60

    def close(dialog: CompletionForm) -> int:
        show(dialog)
        assert dialog.tabs.count() == 2 and not dialog.steps[0].energy.isVisible()
        assert (dialog.good.text(), dialog.rejected.text(), dialog.note.text()) == ("3", "1", "Enough pieces made")
        dialog.submit.click()
        return dialog.result()

    def confirm(dialog: RecordForm) -> int:
        show(dialog)
        text = dialog.summary.toPlainText()
        assert "COSTS" not in text and "No stock changes" in text
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(CompletionForm, "exec", close)
    monkeypatch.setattr(RecordForm, "exec", confirm)
    panel.early.click()
    assert panel.current.closed and not panel.cost.isVisible()
    detail.reject()
    ui.settings.production.click()
    assert prod.settings().track_costs and prod.settings().require_estimate
    ui.production_nav.click()
    panel = ui.production
    panel.filter.setCurrentText("Completed")
    assert panel.cost.isVisible() and panel.cost.text() == "Add cost…"

    def adjust(dialog: CostAdjustment) -> int:
        show(dialog)
        dialog.total.setText("18")
        dialog.reason.setText("Invoice")
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(CostAdjustment, "exec", adjust)
    panel.cost.click()
    assert panel.cost.text() == "Correct cost…" and "18.00" in panel.info.full_text
    detail = Detail(ui, catalog, ui.jobs, product)
    show(detail)
    detail.tabs.setCurrentWidget(detail.production)
    monkeypatch.setattr(CompletionForm, "exec", lambda d: 0)
    detail.production.direct.click()
    assert len(prod.jobs()) == 1

    def record(dialog: CompletionForm) -> int:
        show(dialog)
        dialog.good.setText("2")
        dialog.extras[0].setText("bad")
        dialog.method.setCurrentIndex(1)
        dialog.total.setText("0")
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(CompletionForm, "exec", record)
    monkeypatch.setattr(RecordForm, "exec", lambda d: 1)
    detail.production.direct.click()
    assert len(prod.jobs()) == 2 and catalog.workshop.stock(product.id).total == 5
    assert prod.record(detail.production.current.id).estimate.total == 0
    assert not warnings
    detail.reject()


def test_inventory_actions_and_recipe_scope(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Recipe reuse"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    product = catalog.create(Metadata("Sign"))
    prod = catalog.production
    recipe = prod.save_recipe(product.id, "Cut", (Step("Cut"),))
    for _ in range(3):
        prod.schedule(recipe.id, 12, catalog.workshop.stock(product.id).default)
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _, title, text, *a: warnings.append(text))
    ui.production_nav.click()
    panel = ui.production
    publish = iter([False, True])

    def edit_recipe(dialog: JobRecipeForm) -> int:
        show(dialog)
        assert dialog.scope.currentText() == "This job only"
        dialog.scope.setCurrentIndex(int(next(publish)))
        dialog.name.setText("Cut")
        dialog.submit.click()
        return dialog.result()

    def approve(dialog: RecipeConfirmation) -> int:
        show(dialog)
        assert dialog.others.count() == int(dialog.review.publish)
        if dialog.others.count():
            dialog.others.item(0).setCheckState(Qt.CheckState.Checked)
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(JobRecipeForm, "exec", edit_recipe)
    monkeypatch.setattr(RecipeConfirmation, "exec", approve)
    panel.edit_recipe.click()
    assert prod.recipe(panel.current.recipe).local
    panel.rows.selectRow(1)
    panel.edit_recipe.click()
    assert not warnings and prod.recipes(product.id)[0].version == 2
    assert sum(job.recipe == panel.current.recipe for job in prod.jobs()) == 2
    panel.accepted.setText("12")
    panel.save.click()
    ui.inventory_nav.click()
    inventory = ui.inventory
    assert inventory.rows[0].stock == 12

    def remove(dialog: MovementDialog) -> int:
        show(dialog)
        dialog.amount.setText("2")
        if dialog.removal == "Remove from stock":
            assert not dialog.submit.isEnabled()
            dialog.note.setText("Damaged")
        assert dialog.submit.isEnabled() and dialog.movement().delta == -2
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(MovementDialog, "exec", remove)
    for action in inventory.remove.menu().actions():
        action.trigger()
    assert inventory.rows[0].stock == 4 and not catalog.sales.history()
    entries = catalog.workshop.stock(product.id).entries
    assert [entry.movement.note for entry in entries[1:]] == ["Damaged", "Personal use", "Gift", "Prototype / testing"]

    def line(dialog: LineForm) -> int:
        show(dialog)
        assert dialog.product.id == product.id
        dialog.price.setText("30")
        dialog.qty.setText("2")
        dialog.submit.click()
        return dialog.result()

    def sale(dialog: SaleForm) -> int:
        show(dialog)
        assert len(dialog.items) == 1
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(LineForm, "exec", line)
    monkeypatch.setattr(ReceiptForm, "exec", lambda d: 1)
    monkeypatch.setattr(SaleForm, "exec", sale)
    inventory.sale.click()
    assert not warnings and inventory.rows[0].stock == 2
    receipt, = catalog.sales.history()
    assert receipt.net.revenue == 6000
    assert list(job.accepted for job in prod.jobs()).count(12) == 1


def test_edit_plan_and_change_product(launch: Callable[[], MainWindow], tmp_path: Path, qtbot: QtBot,
                                      monkeypatch: pytest.MonkeyPatch) -> None:
    ui = launch()
    ui.activate(Request(tmp_path, "Plans"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    prod = catalog.production
    one = catalog.create(Metadata("Ring"))
    two = catalog.create(Metadata("Stand"))
    recipe = prod.save_recipe(one.id, "Print", (Step("Print"),))
    other = prod.save_recipe(one.id, "Print", (Step("Print again"),))
    job = prod.schedule(recipe.id, 5, catalog.workshop.stock(one.id).default)
    ui.production_nav.click()
    panel = ui.production
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    def revise(dialog: PlanForm) -> int:
        show(dialog)
        assert dialog.day.date().toPython() == job.day
        if dialog.product == one.id:
            assert dialog.version.currentData() == recipe.id
            dialog.version.setCurrentIndex(dialog.version.findData(other.id))
            dialog.count.setText("8")
        else:
            assert dialog.product == two.id and dialog.version.currentData() is None
            assert dialog.version.count() == 1
        dialog.submit.click()
        return dialog.result()

    def choose_product(dialog: TargetProduct) -> int:
        show(dialog)
        dialog.search.setText(two.display_id)
        dialog.refresh()
        dialog.results.setCurrentRow(0)
        dialog.submit.click()
        return dialog.result()

    monkeypatch.setattr(PlanForm, "exec", revise)
    monkeypatch.setattr(TargetProduct, "exec", choose_product)
    panel.modify.click()
    assert panel.current.planned == 8 and panel.current.recipe == other.id
    panel.reassign.trigger()
    assert panel.current.id == job.id and panel.current.product == two.id and not panel.current.recipe
    panel.start_job.click()
    assert not panel.reassign.isVisible()
    assert len(prod.recipes(one.id)) == 2 and not prod.recipes(two.id)
