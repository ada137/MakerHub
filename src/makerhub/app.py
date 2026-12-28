"""Composition root. Resolve the profile before constructing application services."""

import argparse
from pathlib import Path
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from makerhub.domain.backup import VERSION
from makerhub.domain.models import LibraryError
from makerhub.integrations.windows import LocalFolders, known_sync_roots, profile_directory
from makerhub.services.automatic import AutomaticBackups
from makerhub.services.backups import Recovery
from makerhub.storage.automatic import AutomaticFiles
from makerhub.storage.backups import Backups
from makerhub.services.library import LibraryManager
from makerhub.storage.database import Schema
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Events, Profile
from makerhub.ui.window import MainWindow


def installation() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    package = Path(__file__).resolve().parent
    return package.parent.parent if package.parent.name == "src" else package


def build_window(app: QApplication, profile: Path, events: Events) -> MainWindow:
    folders = LocalFolders((installation(), Path(sys.prefix), profile, *known_sync_roots()))
    manager = LibraryManager(LibraryStore(folders, Schema(), profile=profile), events)
    settings = Profile(profile)
    packages = Backups(folders, profile)
    recovery = Recovery(manager, packages, settings)
    automatic = AutomaticBackups(recovery, AutomaticFiles(packages))
    return MainWindow(app, manager, settings, app.palette().accent().color(), recovery, automatic,
                      logging_available=events.available)


def main() -> int:
    parser = argparse.ArgumentParser(description="Open MakerHub")
    parser.add_argument("--profile", type=Path, help="Absolute local folder for isolated app settings")
    args = parser.parse_args()
    app = QApplication([sys.argv[0]])
    app.setApplicationName("MakerHub")
    app.setApplicationVersion(VERSION)
    if getattr(sys, "frozen", False):
        app.setWindowIcon(QIcon(str(Path(sys.prefix) / "MakerHub.ico")))
    try:
        folder = args.profile or profile_directory()
        if not folder.is_absolute() or len(folder.drive) != 2 or ".." in folder.parts:
            parser.error("Choose an absolute local profile folder.")
    except LibraryError as exc:
        QMessageBox.critical(None, "MakerHub", exc.problem.value)
        return 1
    events = Events(folder)
    try:
        window = build_window(app, folder, events)
        events.record("startup", "ready")
        window.show()
        app.aboutToQuit.connect(window.shutdown)
        return app.exec()
    except Exception:
        events.record("startup", "failed")
        QMessageBox.critical(None, "MakerHub", "Startup failed. Check the installation and local log.")
        return 1
    finally:
        events.close()
