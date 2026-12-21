import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from uuid import UUID, uuid4
from dataclasses import replace

from makerhub.domain.models import LibraryError, Location, Preferences, Theme
from makerhub.integrations.windows import regular_file
from makerhub.storage.files import read_record, write_record


def _last(value: object) -> Location | None:
    if isinstance(value, dict):
        root, identity = value.get("root"), value.get("id")
        if isinstance(root, str) and isinstance(identity, str):
            try:
                return Location(Path(root), UUID(hex=identity))
            except ValueError:
                pass
    return None


def _preferences(data: dict[str, object]) -> Preferences:
    choice = data.get("theme")
    theme = Theme(choice) if isinstance(choice, str) and choice in Theme else Theme.SYSTEM
    rect = data.get("bounds")
    bounds = None
    if (isinstance(rect, list) and len(rect) == 4
            and all(type(n) is int and abs(n) <= 100_000 for n in rect)
            and min(rect[2:]) > 0):
        bounds = (rect[0], rect[1], rect[2], rect[3])
    return Preferences(theme, _last(data.get("last")), bounds, data.get("maximized") is True)


class Profile:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "settings.json"
        self.warning = ""
        self.pending = folder / "restore.pending"
        self._interrupted = False
        self._blocked = False
        self._corrupt = False

    def load(self) -> Preferences:
        try:
            self._interrupted = regular_file(self.pending)
            if self._interrupted:
                self.warning = "A restore switch was interrupted. Verify the library paths before opening either copy."
            data = read_record(self.path)
            if data.get("version") != 1:
                self._blocked = True
                self.warning = "Unsupported settings version. Changes apply to this session only."
            else:
                prefs = _preferences(data)
                return replace(prefs, last=None) if self._interrupted else prefs
        except FileNotFoundError:
            pass
        except (ValueError, RecursionError):
            self._corrupt = True
            self.warning = "Settings were unreadable. The original will be kept when saving."
        except (OSError, LibraryError):
            self._blocked = True
            self.warning = "Settings are inaccessible. Changes apply to this session only."
        return Preferences()

    def switch(self, previous: Location | None, prefs: Preferences, signature: tuple[int, int]) -> None:
        """Both roots stay locked until the new session and its startup preference are verified."""
        selected = prefs.last
        if not selected or self._blocked:
            raise LibraryError(Problem.ACCESS)
        info = selected.root.lstat()
        if (info.st_dev, info.st_ino) != signature:
            raise LibraryError(Problem.IDENTITY)
        if self._interrupted:
            self._keep_interrupted()
        write_record(self.pending, {
            "version": 1, "old_root": str(previous.root) if previous else None,
            "old_id": previous.library_id.hex if previous else None,
            "new_root": str(selected.root), "new_id": selected.library_id.hex,
            "new_identity": list(signature),
        })
        try:
            if not self.save(prefs) or _preferences(read_record(self.path)) != prefs:
                raise LibraryError(Problem.ACCESS)
            self.pending.unlink()
        except Exception:
            self._interrupted = True
            raise

    def _keep_interrupted(self) -> None:
        self.pending.rename(self.pending.with_name(f"restore-{uuid4().hex}.interrupted"))
        self._interrupted = False

    def save(self, prefs: Preferences) -> bool:
        if self._blocked:
            return False
        last = prefs.last
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self._corrupt:
                self.path.rename(self.path.with_name(f"settings-{uuid4().hex}.invalid"))
                self._corrupt = False
            write_record(self.path, {
                "version": 1,
                "theme": prefs.theme.value,
                "last": {"root": str(last.root), "id": last.library_id.hex} if last else None,
                "bounds": prefs.bounds,
                "maximized": prefs.maximized,
            }, replace=True)
            if self._interrupted:
                self._keep_interrupted()
        except (OSError, LibraryError, ValueError):
            self.warning = "Settings could not be saved. Check permissions and disk space."
            return False
        self.warning = ""
        return True


class Events:
    """An allowlisted event format avoids exception strings and user-controlled fields."""

    def __init__(self, folder: Path) -> None:
        self._logger = logging.Logger("makerhub")
        self._logger.propagate = False
        self.available = False
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "makerhub.log"
            regular_file(path)
            handler = RotatingFileHandler(path, maxBytes=256 * 1024, backupCount=3, encoding="utf-8")
            handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
            self._logger.addHandler(handler)
            self.available = True
        except (OSError, LibraryError):
            self._logger.addHandler(logging.NullHandler())

    def record(self, action: str, outcome: str, elapsed_ms: int = 0) -> None:
        self._logger.info("operation=%s action=%s result=%s ms=%d",
                          uuid4().hex, action, outcome, elapsed_ms)

    def close(self) -> None:
        for handler in self._logger.handlers[:]:
            handler.close()
            self._logger.removeHandler(handler)
