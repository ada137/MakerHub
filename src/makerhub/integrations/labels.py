"""One physical layout for PDF preview, saved labels and native printing."""

from functools import lru_cache

from PySide6.QtCore import QBuffer, QIODevice, QMarginsF, QPointF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (
    QFont, QImage, QPageLayout, QPageSize, QPagedPaintDevice, QPainter, QPdfWriter, QTextLayout, QTextOption,
)
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter
import qrcode

from makerhub.domain.catalog import CatalogError
from makerhub.domain.labels import Label

MM = 100  # painter units per mm, independent of the screen and printer resolution


@lru_cache(maxsize=16)
def _matrix(code: str) -> tuple[tuple[bool, ...], ...]:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4, box_size=1)
    qr.add_data(code, optimize=0)
    qr.make()
    return tuple(tuple(row) for row in qr.get_matrix())


def _qr(painter: QPainter, code: str, x: float, y: float, side: float) -> None:
    matrix = _matrix(code)
    cell = side / len(matrix)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
    for row, bits in enumerate(matrix):
        start = 0
        for col, black in enumerate(bits):
            if not black:
                if col > start:
                    painter.fillRect(QRectF(x + start*cell, y + row*cell, (col-start)*cell, cell),
                                     Qt.GlobalColor.black)
                start = col + 1


def _text(value: str, width: float, points: float, bold: bool, center: bool) -> tuple[QTextLayout, float]:
    font = QFont("Segoe UI")
    font.setPixelSize(round(points * MM * 25.4 / 72))
    font.setBold(bold)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
    option.setAlignment(Qt.AlignmentFlag.AlignHCenter if center else Qt.AlignmentFlag.AlignLeft)
    layout = QTextLayout(value, font)
    layout.setTextOption(option)
    layout.beginLayout()
    height = 0.0
    while (line := layout.createLine()).isValid():
        line.setLineWidth(width)
        line.setPosition(QPointF(0, height))
        height += line.height()
    layout.endLayout()
    return layout, height


def _design(p: QPainter, label: Label) -> None:
    w, h = label.width * MM, label.height * MM
    margin = 1.5 * MM
    gap = 0.65 * MM
    stacked = w < h or w < 30*MM
    if stacked:
        side = min(w - 2*MM, max(16*MM, h * 0.49), 36*MM)
        qr_x, qr_y = (w-side)/2, MM
        left, top, width, height = margin, side+MM, w-2*margin, h-side-MM-margin
    else:
        side = min(h - 2*MM, max(16*MM, w * 0.435), 40*MM)
        qr_x, qr_y = MM, (h-side)/2
        left, top, width, height = side+margin, margin, w-side-2*margin, h-2*margin
    # Keep the whole name legible. Never silently truncate a product or wrap a price.
    for size in range(14, 5, -1):
        title = _text(label.name, width, size, True, stacked)
        ident = _text(label.display_id, width, max(6, size*0.72), False, stacked)
        lines = [title, ident]
        if label.price:
            lines.append(_text(label.price, width, max(6, size*0.84), True, stacked))
        used = sum(line[1] for line in lines) + gap * (len(lines)-1)
        if used <= height and all(t.lineCount() == 1 for t, _ in lines[1:]):
            break
    else:
        raise CatalogError("The text does not fit at a readable size. Increase the label dimensions.")
    _qr(p, label.code, qr_x, qr_y, side)
    p.setPen(Qt.GlobalColor.black)
    y = top + (height-used)/2
    for layout, advance in lines:
        layout.draw(p, QPointF(left, y))
        y += advance + gap


def page(label: Label) -> QPageSize:
    return QPageSize(QSizeF(label.width, label.height), QPageSize.Unit.Millimeter, "MakerHub label",
                     QPageSize.SizeMatchPolicy.ExactMatch)


def draw(device: QPagedPaintDevice, label: Label) -> None:
    width = device.logicalDpiX() * label.width / 25.4
    height = device.logicalDpiY() * label.height / 25.4
    # PDF page sizes use whole points. Allow only the corresponding rounding tolerance.
    if width-device.width() > device.logicalDpiX()/144+1 or height-device.height() > device.logicalDpiY()/144+1:
        raise CatalogError("The label exceeds the printable area. Choose larger paper or a smaller label.")
    painter = QPainter()
    if not painter.begin(device):
        raise CatalogError("Could not start the selected printer or PDF writer.")
    try:
        painter.translate((device.width()-width)/2, (device.height()-height)/2)
        painter.scale(width/(MM*label.width), height/(MM*label.height))
        _design(painter, label)
    finally:
        ended = painter.end()
    if not ended or (isinstance(device, QPrinter) and device.printerState() in
                     (QPrinter.PrinterState.Error, QPrinter.PrinterState.Aborted)):
        raise CatalogError("The print operation did not finish. Check the printer before retrying.")


def label_pdf(label: Label) -> bytes:
    stream = QBuffer()
    stream.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(stream)
    writer.setCreator("MakerHub")
    writer.setTitle(label.display_id)
    writer.setResolution(600)
    if not writer.setPageLayout(QPageLayout(page(label), QPageLayout.Orientation.Portrait, QMarginsF(),
                                            QPageLayout.Unit.Millimeter)):
        raise CatalogError("These page dimensions are unavailable.")
    draw(writer, label)
    stream.close()
    return bytes(stream.data())


def render(pdf: bytes, longest: int = 1500) -> QImage:
    stream = QBuffer()
    stream.setData(pdf)
    stream.open(QIODevice.OpenModeFlag.ReadOnly)
    doc = QPdfDocument(None)
    doc.load(stream)
    if doc.pageCount() != 1:
        raise CatalogError("Could not open the generated PDF preview.")
    size = doc.pagePointSize(0).toSize().scaled(QSize(longest, longest), Qt.AspectRatioMode.KeepAspectRatio)
    image = doc.render(0, size)
    doc.close()
    if image.isNull():
        raise CatalogError("Could not render the generated PDF preview.")
    white = QImage(size, QImage.Format.Format_RGB32)
    white.fill(Qt.GlobalColor.white)
    painter = QPainter(white)
    painter.drawImage(0, 0, image)
    painter.end()
    return white
