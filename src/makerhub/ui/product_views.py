"""One model for a page of products. Qt objects stay on the GUI thread."""

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QResizeEvent
from PySide6.QtWidgets import QListView, QStyle, QStyledItemDelegate, QStyleOptionViewItem, QWidget

from makerhub.domain.catalog import Product
from makerhub.domain.costing import Currency
from makerhub.ui.detail import local_date

HEADERS = ("Product", "ID", "Status", "Updated", "Stock", "Unit cost")


class ProductsModel(QAbstractTableModel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.rows: tuple[Product, ...] = ()
        self.photos: dict[str, QPixmap] = {}

    def replace(self, rows: tuple[Product, ...]) -> None:
        self.beginResetModel()
        self.rows = rows
        self.photos.clear()
        self.endResetModel()

    def set_photo(self, row: int, data: bytes) -> None:
        image = QPixmap()
        if image.loadFromData(data, "PNG"):
            self.photos[self.rows[row].id] = image
            index = self.index(row, 0)
            self.dataChanged.emit(index, index, [Qt.ItemDataRole.DecorationRole])

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(HEADERS)

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = 0) -> str | None:
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = 0) -> object:
        if not index.isValid() or index.row() >= len(self.rows):
            return None
        row = self.rows[index.row()]
        data = row.metadata
        stock = f"{row.stock:,}" + (" · Low" if row.low_stock else "")
        cost = Currency(row.currency, row.digits).display(row.cost)
        status = "Archived" if row.archived_at is not None else data.status.title()
        name = ("★  " if data.favorite else "") + data.name
        if role == Qt.ItemDataRole.DisplayRole:
            technologies = ", ".join(data.technologies)
            title = name + ("\n" + technologies if technologies else "")
            return (title, row.display_id, status, local_date(row.updated_at), stock, cost)[index.column()]
        if role == Qt.ItemDataRole.DecorationRole and index.column() == 0 and row.id in self.photos:
            return QIcon(self.photos[row.id])
        if role in (Qt.ItemDataRole.AccessibleTextRole, Qt.ItemDataRole.ToolTipRole):
            return f"{name} · {row.display_id} · {status} · {stock} on hand · {cost} · {', '.join(data.technologies)}"
        return None


class Grid(QListView):
    def __init__(self, model: ProductsModel) -> None:
        super().__init__()
        self.setAccessibleName("Product grid")
        self.setObjectName("grid")
        self.setModel(model)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setItemDelegate(Card(self))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        width = max(self.viewport().width() - 2, 1)
        columns = max(1, width // 212)
        size = QSize(width // columns, 267)
        if self.gridSize() != size:
            self.setGridSize(size)


class Card(QStyledItemDelegate):
    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        return self.parent().gridSize()

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        model: ProductsModel = index.model()
        product = model.rows[index.row()]
        meta = product.metadata
        palette = option.palette
        accent = palette.accent().color()
        muted = palette.placeholderText().color()
        muted.setAlpha(255)
        area = option.rect.adjusted(5, 5, -6, -6)
        focus = bool(option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus))
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(accent if focus or hovered else palette.mid().color(), 2 if focus else 1))
        painter.setBrush(palette.base())
        painter.drawRoundedRect(area, 12, 12)

        photo = QRect(area.left() + 8, area.top() + 8, area.width() - 16, 125)
        path = QPainterPath()
        path.addRoundedRect(QRectF(photo), 7, 7)
        painter.save()
        painter.setClipPath(path)
        painter.fillRect(photo, palette.alternateBase())
        if product.id in model.photos:
            pixmap = model.photos[product.id].scaled(
                photo.size(), (Qt.AspectRatioMode.KeepAspectRatioByExpanding if product.cover
                               else Qt.AspectRatioMode.KeepAspectRatio), Qt.TransformationMode.SmoothTransformation
            )
            painter.drawPixmap(photo.center().x() - pixmap.width() // 2, photo.center().y() - pixmap.height() // 2, pixmap)
        else:
            painter.setPen(muted)
            painter.drawText(photo, Qt.AlignmentFlag.AlignCenter, "No preview" if product.cover or product.has_files else "No photo")
        painter.restore()
        font = QFont(option.font)
        font.setPixelSize(16)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(palette.text().color())
        rect = QRect(area.left() + 15, area.top() + 143, area.width() - 30, 23)
        align = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        title = ("★  " if meta.favorite else "") + meta.name
        painter.drawText(rect, align, painter.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, rect.width()))
        font.setWeight(QFont.Weight.Normal)
        font.setPixelSize(13)
        painter.setFont(font)
        painter.setPen(muted)
        tech = " · ".join(meta.technologies) or "No technology"
        painter.drawText(rect.translated(0, 24), align,
                         painter.fontMetrics().elidedText(tech, Qt.TextElideMode.ElideRight, rect.width()))
        stock = f"{product.stock:,} on hand" + (" · Low" if product.low_stock else "")
        cost = Currency(product.currency, product.digits).display(product.cost)
        painter.setPen(palette.text().color())
        painter.drawText(rect.translated(0, 47), align,
                         painter.fontMetrics().elidedText(f"{stock}   ·   {cost}", Qt.TextElideMode.ElideRight, rect.width()))
        painter.setPen(muted)
        line = rect.translated(0, 73)
        painter.drawText(line, align, product.display_id)
        painter.setPen(accent)
        status = "Archived" if product.archived_at is not None else meta.status.title()
        painter.drawText(line, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, status)
        painter.restore()
