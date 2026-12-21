from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from uuid import UUID


class Theme(StrEnum):
    SYSTEM = "system"
    LIGHT = "light"
    DARK = "dark"


@dataclass(frozen=True)
class Location:
    root: Path
    library_id: UUID


@dataclass(frozen=True)
class Library:
    location: Location
    revision: str
    created_at: int


@dataclass(frozen=True)
class Preferences:
    theme: Theme = Theme.SYSTEM
    last: Location | None = None
    bounds: tuple[int, int, int, int] | None = None
    maximized: bool = False


class Problem(StrEnum):
    UNSAFE = "Choose a separate, local NTFS folder outside synced folders and other libraries."
    NAME = "Enter a valid Windows folder name without a path or trailing spaces."
    EXISTS = "That folder already exists. Use Open library or choose a new name."
    MISSING = "The library could not be found. Locate the folder or choose another library."
    UNRECOGNIZED = "This folder is missing a MakerHub marker, lock file or database."
    INCOMPLETE = "Creation was interrupted. Keep this folder for inspection and choose a new location."
    BUSY = "This library is in use. Close the other session and retry."
    ACCESS = "This folder is not writable. Check the permissions and available space."
    VERSION = "This library uses an unsupported version. Check the MakerHub version before opening."
    IDENTITY = "The library identity does not match. Check the selected folder."
    DAMAGED = "The database failed validation. Keep the folder intact for recovery."
    RECOVERY = "An interrupted operation needs review. Preserve all copies before trying again."
    SPACE = "There is not enough space for a safe database upgrade."
    IO = "The operation could not finish. Check the drive, free space and permissions."
    FAILED = "An unexpected error occurred. Check the local log for the operation code."


class LibraryError(Exception):
    """A safe, user-visible failure. Never include a raw OS error or path."""

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem.value)
        self.problem = problem


class UpgradeRequired(Exception):
    def __init__(self, library: Library, target: str) -> None:
        super().__init__("Upgrade requires confirmation")
        self.library = library
        self.target = target
