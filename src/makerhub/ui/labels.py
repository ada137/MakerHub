"""Preview the exact PDF bytes that can be exported, or print at physical size."""

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSignalBlocker, Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtPrintSupport import QAbstractPrintDialog, QPrintDialog, QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QDoubleSpinBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMessageBox, QScrollArea, QWidget,
)

from makerhub.domain.catalog import CatalogError, Product
from makerhub.domain.costing import Costs
from makerhub.domain.labels import Label, Preset
from makerhub.integrations.labels import draw, label_pdf, page, render
from makerhub.services.catalog import Catalog
from makerhub.ui.file_dialogs import Form
from makerhub.ui.jobs import Jobs
from makerhub.ui.widgets import ChoiceBox, button, label


def _millimeters(name: str, minimum: int, value: int) -> QDoubleSpinBox:
    box = QDoubleSpinBox()
    box.setDecimals(3)
    box.setAccessibleName(name)
    box.setRange(minimum, 150)
    box.setSuffix(" mm")
    box.setValue(value)
    box.setKeyboardTracking(False)
    return box


class LabelDialog(Form):
    def __init__(self, parent: QWidget, catalog: Catalog, jobs: Jobs, product: Product, costs: Costs) -> None:
        super().__init__(parent, "Product label", 695, 535)
        self.catalog, self.jobs, self.product, self.costs = catalog, jobs, product, costs
        self.pdf = b""
        self.image = QImage()
        self.design: Label | None = None
        self.presets = jobs.call(self, catalog.label_presets)
        self.preset = ChoiceBox()
        self.preset.setAccessibleName("Label preset")
        self.preset.setSizeAdjustPolicy(ChoiceBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preset.addItem("Custom")
        self.preset.addItems([v.name for v in self.presets])
        self.save_preset = button("Save preset…")
        self.save_preset.clicked.connect(self._save_preset)
        presets = QHBoxLayout()
        presets.addWidget(label("Preset"))
        presets.addWidget(self.preset, 1)
        presets.addWidget(self.save_preset)
        self.body.addLayout(presets)
        self.width_mm = _millimeters("Label width", 25, 60)
        self.height_mm = _millimeters("Label height", 20, 35)
        self.price = QCheckBox("Include price" if costs.sale is not None else "No sale price set")
        self.price.setEnabled(costs.sale is not None)
        line = QHBoxLayout()
        for title, box in (("Width", self.width_mm), ("Height", self.height_mm)):
            line.addWidget(label(title))
            line.addWidget(box)
            box.valueChanged.connect(self._custom)
        line.addStretch()
        line.addWidget(self.price)
        self.price.toggled.connect(self._custom)
        self.preset.currentIndexChanged.connect(self._select)
        self.body.addLayout(line)
        self.preview = QLabel()
        self.preview.setAccessibleName("Label PDF preview")
        self.scroll = QScrollArea()
        self.scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scroll.setWidget(self.preview)
        self.body.addWidget(self.scroll, 1)
        self.scroll.viewport().installEventFilter(self)
        self.actual = QCheckBox("Actual size on screen")
        self.actual.toggled.connect(self._scale)
        view = QHBoxLayout()
        view.addWidget(label("PDF preview    ·    One label per page", "muted"))
        view.addStretch()
        view.addWidget(self.actual)
        self.body.addLayout(view)
        self.status = label("Screen size depends on monitor calibration. Print at 100% scale.", "muted", wrap=True)
        self.body.addWidget(self.status)
        self.export = button("Save PDF…", "primary")
        self.export.clicked.connect(self._save)
        self.print_button = button("Print…")
        self.print_button.clicked.connect(self._print)
        close = button("Close")
        close.clicked.connect(self.accept)
        actions = QHBoxLayout()
        actions.addWidget(close)
        actions.addStretch()
        actions.addWidget(self.print_button)
        actions.addWidget(self.export)
        self.body.addLayout(actions)
        self._refresh()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Resize:
            self._scale()
        return super().eventFilter(watched, event)

    def _scale(self) -> None:
        if not self.design:
            return
        view = self.scroll.viewport()
        dpr = view.devicePixelRatioF()
        if self.actual.isChecked():
            width = self.design.width * view.screen().physicalDotsPerInch() / 25.4
        else:
            width = min(view.width()-24, (view.height()-24)*self.image.width()/self.image.height())
        pixmap = QPixmap.fromImage(self.image.scaledToWidth(max(1, round(width*dpr)),
                                                           Qt.TransformationMode.SmoothTransformation))
        pixmap.setDevicePixelRatio(dpr)
        self.preview.setPixmap(pixmap)
        self.preview.setFixedSize(pixmap.deviceIndependentSize().toSize())

    def _custom(self) -> None:
        with QSignalBlocker(self.preset):
            self.preset.setCurrentIndex(0)
        self._refresh()

    def _select(self, index: int) -> None:
        if index <= 0:
            return
        preset = self.presets[index-1]
        with QSignalBlocker(self.width_mm), QSignalBlocker(self.height_mm), QSignalBlocker(self.price):
            self.width_mm.setValue(preset.width_um / 1000)
            self.height_mm.setValue(preset.height_um / 1000)
            self.price.setChecked(preset.show_price and self.price.isEnabled())
        self._refresh()
        if self.pdf and preset.show_price and not self.price.isEnabled():
            self.status.setText("Price omitted. Set a sale price under Costs to include it on this label.")

    def _save_preset(self) -> None:
        name, ok = QInputDialog.getText(self, "Save label preset", "Name for these dimensions and price setting")
        if not ok:
            return
        preset = Preset(name.strip(), round(self.width_mm.value()*1000), round(self.height_mm.value()*1000),
                        self.price.isChecked())
        try:
            self.jobs.call(self, lambda: self.catalog.save_label_preset(preset))
        except CatalogError as exc:
            QMessageBox.warning(self, "Check label preset", str(exc))
            return
        self.presets = (*self.presets, preset)
        self.preset.addItem(preset.name)
        self.preset.setCurrentIndex(len(self.presets))

    def _refresh(self) -> None:
        try:
            design = Label.for_product(self.product, self.costs, self.width_mm.value(), self.height_mm.value(),
                                       self.price.isChecked())
            pdf = label_pdf(design)
            image = render(pdf)
        except CatalogError as exc:
            self.design = None
            self.pdf = b""
            self.preview.clear()
            self.status.setText(str(exc))
        else:
            self.design, self.pdf, self.image = design, pdf, image
            self.preview.setAccessibleDescription(f"{design.name} {design.display_id} {design.price}")
            self.status.setText("Screen size depends on monitor calibration. Print at 100% scale.")
            self._scale()
        self.save_preset.setEnabled(bool(self.pdf))
        self.export.setEnabled(bool(self.pdf))
        self.print_button.setEnabled(bool(self.pdf))

    def _save(self) -> None:
        name, _ = QFileDialog.getSaveFileName(
            self, "Save a new label PDF", f"{self.product.display_id}.pdf", "PDF files (*.pdf)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not name:
            return
        path = Path(name if name.casefold().endswith(".pdf") else name+".pdf")
        pdf = self.pdf
        try:
            self.jobs.call(self, lambda: self.catalog.files.exports.label(path, pdf))
            self.status.setText(f"Saved {path}")
        except CatalogError as exc:
            QMessageBox.warning(self, "Label not saved", str(exc))

    def _print(self) -> None:
        if not self.design:
            return
        if not QPrinterInfo.availablePrinterNames():
            QMessageBox.information(self, "No printer available", "Use Save PDF to print the label later.")
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setDocName(self.design.display_id)
        printer.setPageSize(page(self.design))
        dialog = QPrintDialog(printer, self)
        dialog.setOption(QAbstractPrintDialog.PrintDialogOption.PrintToFile, False)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            if printer.outputFileName():
                raise CatalogError("Use Save PDF to create a file.")
            draw(printer, self.design)
            self.status.setText("Label sent to the printer.")
        except CatalogError as exc:
            QMessageBox.warning(self, "Check label printing", str(exc))
        finally:
            dialog.deleteLater()
