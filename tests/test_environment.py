import sqlite3

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot


def test_qt_event_loop(qapp: QApplication, qtbot: QtBot) -> None:
    assert qapp.platformName() in {"windows", "offscreen"}
    result: list[str] = []
    QTimer.singleShot(0, lambda: result.append("ready"))
    qtbot.waitUntil(lambda: result == ["ready"])


def test_sqlite_support() -> None:
    assert sqlite3.sqlite_version_info >= (3, 37, 0)
    connection = sqlite3.connect(":memory:")
    try:
        connection.execute("CREATE TABLE probe (id INTEGER PRIMARY KEY) STRICT")
    finally:
        connection.close()
