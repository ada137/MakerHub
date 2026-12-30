from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from makerhub.domain.models import Library
from makerhub.ui.graphics import Icon
from makerhub.ui.widgets import ElidedLabel, Themes, button, label, rule, tile


class Chooser(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        self.title = label("Choose a library", "title")
        layout.addWidget(self.title)
        layout.addWidget(label("A library keeps your catalog, photos and managed files together.",
                               "lead", wrap=True))
        layout.addSpacing(10)
        actions = QHBoxLayout()
        actions.setSpacing(16)
        self.create = tile("Create library", "Start fresh in a new folder on this PC.", "new")
        self.open = tile("Open library", "Select an existing MakerHub library folder.", "open")
        actions.addWidget(self.create, 1)
        actions.addWidget(self.open, 1)
        layout.addLayout(actions)
        layout.addSpacing(2)
        hint = QHBoxLayout()
        hint.setSpacing(8)
        hint.addWidget(Icon("info", 17))
        hint.addWidget(label("Use a local NTFS drive, outside OneDrive and other synced folders.",
                             "fine", wrap=True), 1)
        layout.addLayout(hint)
        self.last = ElidedLabel("muted")
        layout.addWidget(self.last)
        self.last.hide()
        self.cancel = button("Cancel switch")
        layout.addWidget(self.cancel, 0, Qt.AlignmentFlag.AlignRight)
        self.cancel.hide()
        layout.addSpacing(8)
        layout.addWidget(rule())
        layout.addSpacing(3)
        theme = QHBoxLayout()
        theme.addWidget(label("Theme"))
        theme.addStretch()
        self.themes = Themes()
        theme.addWidget(self.themes)
        layout.addLayout(theme)


class Details(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        self.title = ElidedLabel("title")
        layout.addWidget(self.title)
        layout.addWidget(label("Library is open", "ready"))
        layout.addSpacing(10)
        panel = QFrame()
        panel.setObjectName("panel")
        fields = QVBoxLayout(panel)
        fields.setContentsMargins(22, 20, 22, 20)
        fields.setSpacing(12)
        fields.addWidget(label("Library folder", "fine"))
        self.path = QLineEdit()
        self.path.setReadOnly(True)
        self.path.setAccessibleName("Library folder")
        self.path.setObjectName("path")
        fields.addWidget(self.path)
        fields.addWidget(rule())
        self.identity = self._field(fields, "Library ID")
        fields.addWidget(rule())
        self.revision = self._field(fields, "Database schema")
        layout.addWidget(panel)
        layout.addSpacing(6)
        self.switch = button("Switch library…", "primary")
        layout.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignLeft)

    @staticmethod
    def _field(layout: QVBoxLayout, caption: str) -> QLabel:
        layout.addWidget(label(caption, "fine"))
        value = label("", wrap=True)
        value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse
                                      | Qt.TextInteractionFlag.TextSelectableByKeyboard)
        value.setAccessibleName(caption)
        layout.addWidget(value)
        return value

    def display(self, library: Library) -> None:
        self.title.display(library.location.root.name)
        self.path.setText(str(library.location.root))
        self.path.setToolTip(self.path.text())
        self.identity.setText(str(library.location.library_id))
        self.revision.setText(library.revision)


class Settings(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(label("Settings", "title"))
        layout.addWidget(label("Appearance, library settings and local recovery.", "lead", wrap=True))
        layout.addSpacing(14)
        panel = QFrame()
        panel.setObjectName("panel")
        options = QVBoxLayout(panel)
        options.setContentsMargins(22, 22, 22, 22)
        options.setSpacing(10)
        options.addWidget(label("Appearance", "section"))
        options.addWidget(label("Choose Light or Dark, or use System to follow Windows.", "muted", wrap=True))
        self.themes = Themes()
        options.addWidget(self.themes)
        layout.addWidget(panel)
        layout.addSpacing(10)
        self.currency = button("Library currency…")
        self.currency.hide()
        layout.addWidget(self.currency)
        self.production = button("Production…")
        self.production.hide()
        layout.addWidget(self.production)
        layout.addWidget(label("On startup", "section"))
        layout.addWidget(label(
            "MakerHub reopens the last library if its location and identity still match. "
            "Otherwise, you can choose a library.", "muted", wrap=True))
