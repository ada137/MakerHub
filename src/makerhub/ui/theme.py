from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from makerhub.domain.models import Theme


def luminance(color: QColor) -> float:
    def channel(x: float) -> float:
        return x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4

    return sum(channel(x) * w for x, w in zip(color.getRgbF()[:3], (0.2126, 0.7152, 0.0722)))


def contrast(a: QColor, b: QColor) -> float:
    low, high = sorted([luminance(a), luminance(b)])
    return (high + 0.05) / (low + 0.05)


def apply_theme(app: QApplication, choice: Theme, system_accent: QColor) -> None:
    dark = choice == Theme.DARK or (
        choice == Theme.SYSTEM and app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    )
    canvas, surface, ink, muted, line, hover, error, success = (
        ("#16191f", "#20252d", "#f0f3f9", "#adb8cb", "#39404c", "#2a303b", "#ffb5a9", "#60d6ad")
        if dark else
        ("#f6f8fb", "#ffffff", "#172238", "#54637a", "#dce2eb", "#edf1f7", "#a23721", "#087957")
    )
    accent = system_accent
    if not accent.isValid() or min(contrast(accent, QColor(c)) for c in (canvas, surface)) < 5.2:
        accent = QColor("#90baff" if dark else "#2459bf")
    a = accent.name()
    on_accent = "#101722" if dark else "#ffffff"
    tint = QColor.fromRgbF(*[x * 0.10 + y * 0.90 for x, y in zip(
        accent.getRgbF()[:3], QColor(surface).getRgbF()[:3]
    )]).name()

    palette = QPalette()
    role = QPalette.ColorRole
    for key, value in (
        (role.Window, canvas), (role.Base, surface), (role.AlternateBase, hover),
        (role.WindowText, ink), (role.Text, ink), (role.Button, surface),
        (role.ButtonText, ink), (role.PlaceholderText, muted), (role.Highlight, a),
        (role.HighlightedText, on_accent), (role.Accent, a), (role.Link, a),
        (role.ToolTipBase, surface), (role.ToolTipText, ink), (role.Mid, line),
    ):
        palette.setColor(key, QColor(value))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QWidget {{ font-family: "Segoe UI"; font-size: 14px; color: {ink}; }}
        QMainWindow, QScrollArea, QWidget#canvas {{ background: {canvas}; border: 0; }}
        QDialog, QWidget#sidebar, QFrame#panel {{ background: {surface}; }}
        QWidget#sidebar {{ border-right: 1px solid {line}; }}
        QLabel {{ background: transparent; }}
        QLabel#brand {{ font-size: 21px; font-weight: 700; }}
        QLabel#metric {{ color: {a}; font-size: 19px; font-weight: 700; }}
        QDateEdit#reportDate {{ background: {surface}; border: 1px solid {line};
                                 border-radius: 6px; min-height: 23px; padding: 5px 9px; }}
        QDateEdit#reportDate:focus {{ border-color: {a}; }}
        QLabel#title {{ font-size: 30px; font-weight: 700; }}
        QLabel#section {{ font-size: 17px; font-weight: 600; }}
        QLabel#lead {{ color: {muted}; font-size: 15px; }}
        QLabel#muted {{ color: {muted}; }}
        QLabel#fine {{ color: {muted}; font-size: 13px; }}
        QLabel#notice {{ color: {error}; font-weight: 500; }}
        QLabel#ready {{ color: {success}; font-weight: 600; }}
        QFrame#panel {{ border: 1px solid {line}; border-radius: 12px; }}
        QFrame#rule {{ background: {line}; border: none; }}
        QPushButton, QLineEdit {{
            background: {surface}; border: 1px solid {line}; border-radius: 7px;
            padding: 8px 14px; min-height: 21px; font-weight: 600;
        }}
        QLineEdit {{ font-weight: 400; padding: 8px 10px; selection-background-color: {a};
                     selection-color: {on_accent}; }}
        QLineEdit#path {{ padding: 1px; border: 1px solid transparent; }}
        QLineEdit#path:focus {{ border-color: {a}; }}
        QPushButton:hover {{ background: {hover}; }}
        QPushButton:pressed {{ background: {tint}; }}
        QPushButton#primary {{ background: {a}; color: {on_accent}; border-color: {a}; }}
        QPushButton#primary:hover {{ background: {accent.darker(110).name() if not dark else accent.lighter(110).name()}; }}
        QPushButton#primary:disabled, QPushButton:disabled {{ color: {muted}; background: {hover}; border-color: {line}; }}
        QPushButton#nav {{ text-align: left; background: transparent; padding-left: 46px; border: 1px solid transparent; }}
        QPushButton#nav:hover {{ background: {hover}; }}
        QPushButton#nav:checked {{ color: {a}; background: {tint}; }}
        QPushButton#tile {{ padding: 0; border-radius: 12px; text-align: left; }}
        QPushButton#tile:hover {{ border-color: {a}; background: {surface}; }}
        QPushButton#tile:pressed {{ background: {tint}; }}
        QWidget#iconTile {{ border-radius: 10px; background: {tint}; }}
        QFrame#segments {{ background: {hover}; border-radius: 9px; }}
        QPushButton#option {{ border: 1px solid transparent; background: transparent; color: {muted};
                              padding: 5px 13px; min-height: 20px; }}
        QPushButton#option:checked {{ background: {surface}; border-color: {line}; color: {a}; }}
        QPushButton#option:hover {{ color: {ink}; }}
        QLineEdit:focus, QPushButton:focus, QPushButton#nav:focus,
        QPushButton#option:focus, QPushButton#tile:focus {{ border: 2px solid {a}; }}
        QPushButton#primary:focus {{ border: 2px solid {ink}; }}
        QProgressBar {{ border: none; background: {line}; max-height: 4px; }}
        QProgressBar::chunk {{ background: {a}; }}
        QPlainTextEdit, QComboBox, QListWidget, QTableView, QTabWidget::pane {{
            border: 1px solid {line}; border-radius: 7px; background: {surface};
            selection-background-color: {a}; selection-color: {on_accent};
        }}
        QComboBox {{ min-height: 23px; padding: 6px 12px; }}
        QComboBox:editable {{ padding: 1px; }}
        QComboBox QLineEdit {{ border: 0; }}
        QComboBox::drop-down {{ border: none; width: 23px; }}
        QPlainTextEdit {{ padding: 7px; }}
        QPlainTextEdit:read-only {{ background: {surface}; }}
        QTabBar::tab {{ padding: 10px 15px; color: {muted}; border-bottom: 2px solid transparent; }}
        QTabBar::tab:selected {{ border-color: {a}; color: {a}; font-weight: 600; }}
        QPlainTextEdit:focus, QComboBox:focus, QListWidget:focus, QTableView:focus {{ border-color: {a}; }}
        QTableView {{ gridline-color: {line}; alternate-background-color: {canvas}; }}
        QTableView::item:selected, QListWidget::item:selected {{
            background: {tint}; color: {ink}; border-bottom: 1px solid {a};
        }}
        QHeaderView::section {{ background: {surface}; padding: 9px; font-weight: 600;
                                border: none; border-bottom: 1px solid {line}; }}
        QListView#grid {{ background: transparent; border: 0; }}
        QListWidget::item {{ min-height: 27px; padding: 4px; }}
        QLabel#picture {{ background: {hover}; color: {muted}; border-radius: 9px; }}
        QMenu {{ background: {surface}; color: {ink}; padding: 4px; border: 1px solid {line}; }}
        QMenu::item {{ padding: 7px 22px; }}
        QMenu::item:selected {{ background: {tint}; color: {a}; }}
        QToolTip {{ background: {surface}; color: {ink}; border: 1px solid {line}; padding: 4px; }}
    """)
