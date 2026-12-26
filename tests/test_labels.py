from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image
from PySide6.QtCore import QMarginsF, Qt
from PySide6.QtGui import QPageLayout
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtWidgets import QApplication, QFileDialog, QInputDialog
from pytestqt.qtbot import QtBot
import zxingcpp

from makerhub.domain.catalog import CatalogError, Metadata, Product
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.labels import PREFIX, Label, Preset
from makerhub.integrations.labels import draw, label_pdf, page, render
from makerhub.services.catalog import Catalog
from makerhub.services.library import Request
from makerhub.ui.detail import Detail
from makerhub.ui.labels import LabelDialog
from makerhub.ui.window import MainWindow


def check_page(path: Path, label: Label) -> None:
    doc = QPdfDocument(None)
    assert doc.load(str(path)) == QPdfDocument.Error.None_
    assert doc.pageCount() == 1
    size = doc.pagePointSize(0)
    assert size.width() * 25.4 / 72 == pytest.approx(label.width, abs=0.19)
    assert size.height() * 25.4 / 72 == pytest.approx(label.height, abs=0.19)
    text = "".join(doc.getAllText(0).text().split())
    assert "".join(label.name.split()) in text and label.display_id in text
    assert ("CZK" in text) == bool(label.price)
    if label.price:
        assert label.price.replace(" ", "") in text
    doc.close()
    raster = render(path.read_bytes(), 850)
    img = Image.fromqimage(raster)
    decoded = zxingcpp.read_barcode(img)
    assert decoded and decoded.text == label.code


@pytest.mark.parametrize("width,height,price", [(60, 35, True), (40, 20, False), (32, 50, True)])
def test_pdf_and_print_device(qapp: QApplication, tmp_path: Path, catalog: Catalog,
                              width: int, height: int, price: bool) -> None:
    product = catalog.create(Metadata("Žlutý drak"))
    label = Label.for_product(product, Costs(Currency(), sale=29900), width, height, price)
    pdf = label_pdf(label)
    name = tmp_path / "output.pdf"
    catalog.files.exports.label(name, pdf)
    assert name.read_bytes() == pdf
    check_page(name, label)
    printed = tmp_path / "print.pdf"
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(printed))
    printer.setPageLayout(QPageLayout(page(label), QPageLayout.Orientation.Portrait, QMarginsF(),
                                      QPageLayout.Unit.Millimeter))
    draw(printer, label)
    check_page(printed, label)
    with pytest.raises(CatalogError):
        catalog.files.exports.label(name, pdf)
    assert name.read_bytes() == pdf
    with pytest.raises(CatalogError):
        catalog.files.exports.label(tmp_path / "Catalog" / "inside.pdf", pdf)
    assert not (tmp_path / "Catalog" / "inside.pdf").exists()


def test_stable_lookup_and_label_limits(catalog: Catalog, qapp: QApplication) -> None:
    item = catalog.create(Metadata("Original"))
    label = Label.for_product(item, Costs(Currency()), 60, 35, False)
    assert label.code == PREFIX + item.id
    catalog.update(item.id, Metadata("Renamed"))
    for code in (item.uuid, item.id, label.code + "\r\n", item.display_id):
        assert catalog.lookup(code).metadata.name == "Renamed"
    for invalid in ("", "Original", "https://example.test", "file:///C:/test", PREFIX+uuid4().hex,
                    label.code+"/open", "makerhub:v2:product:"+item.id, "MH-12"):
        with pytest.raises(CatalogError):
            catalog.lookup(invalid)
    with pytest.raises(CatalogError):
        Label.for_product(item, Costs(Currency()), 60, 35, True)
    with pytest.raises(CatalogError):
        Label.for_product(item, Costs(Currency()), 60, 900, False)
    long = catalog.update(item.id, Metadata("W"*200))
    with pytest.raises(CatalogError, match="does not fit"):
        label_pdf(Label.for_product(long, Costs(Currency()), 40, 20, False))
    catalog.archive(item.id, True)
    assert catalog.lookup(label.code).archived_at is not None


def test_scan_and_label_dialog(launch, tmp_path: Path, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch) -> None:
    ui: MainWindow = launch()
    ui.activate(Request(tmp_path, "Maker"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    catalog = ui.manager.catalog
    product: Product = catalog.create(Metadata("Podtácky"))
    catalog.workshop.save_costs(product.id, Costs(Currency(), sale=0))
    path = tmp_path / "Label.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (str(path), ""))
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("Market", True))
    opened = []

    def preview(dialog: LabelDialog) -> int:
        dialog.show()
        QApplication.processEvents()
        assert dialog.design.price == "" and not dialog.preview.pixmap().isNull()
        dialog.price.click()
        dialog.width_mm.setValue(70.5)
        dialog.save_preset.click()
        dialog.width_mm.setValue(40)
        dialog.price.click()
        assert dialog.preset.currentIndex() == 0
        dialog.preset.setCurrentIndex(1)
        dialog.actual.click()
        assert dialog.design.price == "0.00 CZK" and dialog.design.width == 70.5
        dialog.export.click()
        assert path.read_bytes() == dialog.pdf
        check_page(path, dialog.design)
        dialog.accept()
        return dialog.result()

    def detail(dialog: Detail) -> int:
        opened.append(dialog.product.id)
        dialog.label_button.click()
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(LabelDialog, "exec", preview)
    monkeypatch.setattr(Detail, "exec", detail)
    ui.browser.search.setText(PREFIX + product.id)
    qtbot.keyClick(ui.browser.search, Qt.Key.Key_Return)
    assert opened == [product.id] and path.exists()
    assert catalog.label_presets() == (Preset("Market", 70500, 35000, True),)
    with pytest.raises(CatalogError, match="already exists"):
        catalog.save_label_preset(Preset("MARKET", 60000, 35000, False))
    ui.activate(Request(tmp_path, "Another"))
    qtbot.waitUntil(lambda: not (ui.busy or ui.browser.loading))
    other = ui.manager.catalog.create(Metadata("Podtácky"))
    assert other.number == product.number and not ui.manager.catalog.label_presets()
    ui.browser.search.setText(PREFIX + product.id)
    qtbot.keyClick(ui.browser.search, Qt.Key.Key_Return)
    assert "open library" in ui.browser.error.text() and opened == [product.id]
