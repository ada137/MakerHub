from pathlib import Path

from PySide6.QtCore import QAbstractItemModel, QEvent, QModelIndex, QRect, Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QPainter, QPaintEvent, QPen, QResizeEvent
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QPushButton, QSizePolicy, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QVBoxLayout, QWidget,
)

from makerhub.domain.models import Theme
from makerhub.ui.graphics import Icon


class ChoiceBox(QComboBox):
    def paintEvent(self, event: QPaintEvent) -> None:
        super().paintEvent(event)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(self.palette().text().color(), 1.5))
            x, y = self.width() - 15, self.height() // 2
            painter.drawLine(x - 4, y - 2, x, y + 2)
            painter.drawLine(x, y + 2, x + 4, y - 2)


class _CheckRow(QStyledItemDelegate):
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        state = index.data(Qt.ItemDataRole.CheckStateRole)
        if state is None:
            super().paint(painter, option, index)
            return
        area = option.rect
        palette = option.palette
        painter.save()
        if option.state & (QStyle.StateFlag.State_Selected | QStyle.StateFlag.State_HasFocus):
            painter.fillRect(area, palette.alternateBase())
        box = QRect(area.left() + 10, area.center().y() - 7, 15, 15)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(palette.accent().color(), 1.3))
        painter.drawRoundedRect(box, 3, 3)
        if state == Qt.CheckState.Checked.value:
            painter.setPen(QPen(palette.accent().color(), 2))
            x, y = box.topLeft().toTuple()
            painter.drawLine(x+3, y+7, x+6, y+10)
            painter.drawLine(x+6, y+10, x+12, y+4)
        painter.setPen(palette.text().color())
        text = option.fontMetrics.elidedText(index.data(), Qt.TextElideMode.ElideMiddle, area.width()-43)
        painter.drawText(area.adjusted(34, 0, -6, 0), Qt.AlignmentFlag.AlignVCenter, text)
        painter.restore()

    def editorEvent(self, event: QEvent, model: QAbstractItemModel,
                    option: QStyleOptionViewItem, index: QModelIndex) -> bool:
        if (isinstance(event, QMouseEvent) and event.type() == QEvent.Type.MouseButtonRelease
                and event.button() == Qt.MouseButton.LeftButton
                or isinstance(event, QKeyEvent) and event.type() == QEvent.Type.KeyPress
                and event.key() == Qt.Key.Key_Space):
            role = Qt.ItemDataRole.CheckStateRole
            if index.data(role) is not None:
                checked = index.data(role) == Qt.CheckState.Checked.value
                return model.setData(index, Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked, role)
        return False


class CheckList(QListWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setItemDelegate(_CheckRow(self))


class ElidedLabel(QLabel):
    """Keep long filenames from widening the layout. Expose all text to assistive tools."""

    def __init__(self, style: str) -> None:
        super().__init__()
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setObjectName(style)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.full_text = ""

    def display(self, text: str) -> None:
        self.full_text = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        self.setText(self.fontMetrics().elidedText(text, Qt.TextElideMode.ElideMiddle, self.width()))

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self.display(self.full_text)


def label(text: str, style: str = "", *, wrap: bool = False) -> QLabel:
    widget = QLabel()
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setText(text)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def button(text: str, name: str = "") -> QPushButton:
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.setAutoDefault(False)
    return widget


def rule() -> QFrame:
    line = QFrame()
    line.setObjectName("rule")
    line.setFixedHeight(1)
    return line


def nav_button(text: str, icon: str) -> QPushButton:
    nav = button(text, "nav")
    nav.setFixedHeight(40)
    nav.setCheckable(True)
    Icon(icon, 20, nav).move(14, 10)
    return nav


def tile(title: str, subtitle: str, icon: str) -> QPushButton:
    tile = button("", "tile")
    tile.setAccessibleName(title)
    tile.setAccessibleDescription(subtitle)
    tile.setMinimumHeight(174)
    tile.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
    layout = QVBoxLayout(tile)
    layout.setContentsMargins(22, 21, 22, 19)
    layout.setSpacing(6)
    row = QHBoxLayout()
    badge = QWidget()
    badge.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    badge.setObjectName("iconTile")
    badge.setFixedSize(44, 44)
    Icon(icon, 26, badge).move(9, 9)
    row.addWidget(badge)
    row.addStretch()
    row.addWidget(Icon("arrow"))
    layout.addLayout(row)
    layout.addSpacing(7)
    layout.addWidget(label(title, "section"))
    layout.addWidget(label(subtitle, "muted", wrap=True), 1, Qt.AlignmentFlag.AlignTop)
    for child in tile.findChildren(QWidget):
        child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    return tile


class Themes(QFrame):
    selected = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("segments")
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.group = QButtonGroup(self)
        self.options: dict[Theme, QPushButton] = {}
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(1)
        for theme in Theme:
            option = button(theme.value.title(), "option")
            option.setAccessibleName(f"{theme.value.title()} theme")
            option.setCheckable(True)
            option.clicked.connect(lambda checked=False, t=theme: self.selected.emit(t))
            self.group.addButton(option)
            self.options[theme] = option
            row.addWidget(option)

    def show_choice(self, theme: Theme) -> None:
        self.options[theme].setChecked(True)


def choose_folder(parent: QWidget, title: str) -> str:
    return QFileDialog.getExistingDirectory(
        parent, title, "", QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
    )


class CreateDialog(QDialog):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create library")
        self.setMinimumWidth(490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(10)
        layout.addWidget(label("Create a library", "section"))
        layout.addWidget(label("Choose a local parent folder and a new folder name.", "muted", wrap=True))
        layout.addSpacing(8)
        self.name = QLineEdit()
        self.name.setPlaceholderText("Workshop")
        self.name.setMaxLength(100)
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("Choose a folder on this PC")
        for text, field in (("&Library name", self.name), ("&Parent folder", self.folder)):
            caption = QLabel(text)
            caption.setBuddy(field)
            layout.addWidget(caption)
            row = QHBoxLayout()
            row.addWidget(field)
            if field is self.folder:
                browse = button("Browse…")
                browse.clicked.connect(self._browse)
                row.addWidget(browse)
            field.textChanged.connect(self._preview)
            layout.addLayout(row)
        self.preview = ElidedLabel("fine")
        layout.addWidget(self.preview)
        layout.addWidget(label("Use an unsynced folder on a fixed NTFS drive.", "muted", wrap=True))
        layout.addSpacing(12)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = button("Cancel")
        cancel.clicked.connect(self.reject)
        self.submit = button("Create library", "primary")
        self.submit.setDefault(True)
        self.submit.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(self.submit)
        layout.addLayout(buttons)
        self._preview()

    def _browse(self) -> None:
        if path := choose_folder(self, "Choose parent folder"):
            self.folder.setText(path)

    def _preview(self) -> None:
        folder, name = self.folder.text().strip(), self.name.text()
        valid = Path(folder).is_absolute() and bool(name.strip()) and not any(
            c in name for c in ("/", "\\", ":")
        ) and name not in {".", ".."}
        self.submit.setEnabled(valid)
        self.preview.display(f"New folder  {Path(folder) / name}" if valid else "")
