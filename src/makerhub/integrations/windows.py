"""Small Win32 boundary for local path validation and process-lifetime locks."""

import ctypes
import os
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from ctypes import wintypes
from pathlib import Path

from makerhub.domain.models import LibraryError, Problem

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_create = _kernel.CreateFileW
_create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_create.restype = wintypes.HANDLE
_close = _kernel.CloseHandle
_close.argtypes = [wintypes.HANDLE]
_close.restype = wintypes.BOOL
_drive_type = _kernel.GetDriveTypeW
_drive_type.argtypes = [wintypes.LPCWSTR]
_drive_type.restype = wintypes.UINT
_volume = _kernel.GetVolumeInformationW
_volume.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, wintypes.LPDWORD,
                    wintypes.LPDWORD, wintypes.LPDWORD, wintypes.LPWSTR, wintypes.DWORD]
_volume.restype = wintypes.BOOL

_OPEN_REPARSE_POINT = 0x00200000
_BACKUP_SEMANTICS = 0x02000000
_OPEN_EXISTING = 3
_CREATE_NEW = 1
_INVALID_HANDLE = ctypes.c_void_p(-1).value


def regular_file(path: Path) -> bool:
    """Refuse redirects and additional hard links, including dangling links."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise LibraryError(Problem.UNSAFE)
    return True


def profile_directory() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if not local or not Path(local).is_absolute():
        raise LibraryError(Problem.ACCESS)
    return Path(local) / "MakerHub"


def fixed_ntfs(anchor: str) -> bool:
    if _drive_type(anchor) != 3:  # DRIVE_FIXED
        return False
    name = ctypes.create_unicode_buffer(32)
    if not _volume(anchor, None, 0, None, None, None, name, len(name)):
        raise ctypes.WinError(ctypes.get_last_error())
    return name.value == "NTFS"


@contextmanager
def _handle(path: Path, access: int, share: int, disposition: int, flags: int) -> Iterator[None]:
    handle = _create(str(path), access, share, None, disposition, flags | _OPEN_REPARSE_POINT, None)
    if handle == _INVALID_HANDLE:
        error = ctypes.get_last_error()
        if error in (32, 33):
            raise LibraryError(Problem.BUSY)
        raise ctypes.WinError(error)
    try:
        yield
    finally:
        _close(handle)


@contextmanager
def hold_directory(path: Path) -> Iterator[None]:
    with _handle(path, 0x80, 3, _OPEN_EXISTING, _BACKUP_SEMANTICS):
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise LibraryError(Problem.UNSAFE)
        yield


@contextmanager
def hold_input(path: Path) -> Iterator[os.stat_result]:
    """Keep the original read-only and deny replacement while copying or decoding."""
    with _handle(path, 0x80000000, 1, _OPEN_EXISTING, 0):
        if not regular_file(path):
            raise LibraryError(Problem.MISSING)
        yield path.lstat()


@contextmanager
def exclusive_lock(root: Path, *, creating: bool = False) -> Iterator[None]:
    lock = root / "library.lock"
    # The handle, not the filename or a PID, is the lock. Never delete a stale file.
    mode = _CREATE_NEW if creating else _OPEN_EXISTING
    try:
        with _handle(lock, 0xC0000000, 0, mode, 0):  # GENERIC_READ | GENERIC_WRITE
            if not regular_file(lock) or lock.stat().st_size != 0:
                raise LibraryError(Problem.UNRECOGNIZED)
            yield
    except FileNotFoundError as exc:
        if not creating and exc.filename is None:
            raise LibraryError(Problem.UNRECOGNIZED) from exc
        raise


def validate_name(name: str) -> None:
    if (not name or name != name.strip() or name in {".", ".."} or os.path.isreserved(name)
            or any(c in name for c in ":/\\") or len(name.encode("utf-16-le")) > 510):
        raise LibraryError(Problem.NAME)


def known_sync_roots() -> tuple[Path, ...]:
    return tuple(Path(value) for key, value in os.environ.items()
                 if key.casefold() in {"onedrive", "onedrivecommercial", "onedriveconsumer"}
                 and value)


class LocalFolders:
    def __init__(self, excluded: tuple[Path, ...]) -> None:
        self.excluded = excluded

    def check_destination(self, path: Path, *, allow_sync: bool = False) -> None:
        if any(path.is_relative_to(folder) for folder in self.excluded):
            raise LibraryError(Problem.UNSAFE)
        if not allow_sync and any(component.casefold() in {"onedrive", "dropbox", "google drive", "iclouddrive"}
               or component.casefold().startswith("onedrive - ") for component in path.parts):
            raise LibraryError(Problem.UNSAFE)

    @contextmanager
    def guard(self, path: Path, *, parent: bool = False) -> Iterator[Path]:
        with self._directory(path, parent=parent, transfer=False) as directory:
            yield directory

    @contextmanager
    def photo_source(self, path: Path) -> Iterator[Path]:
        """Only explicit reads may use local removable media or non-NTFS volumes."""
        with self._directory(path, parent=True, transfer=True) as directory:
            yield directory

    @contextmanager
    def transfer(self, path: Path) -> Iterator[Path]:
        """Explicit file transfers can use a redirected local Desktop."""
        with self._directory(path, parent=True, transfer=True, allow_sync=True) as directory:
            yield directory

    @contextmanager
    def _directory(self, path: Path, *, parent: bool, transfer: bool,
                   allow_sync: bool = False) -> Iterator[Path]:
        """Validate before probing. Pin each directory against renames during use."""
        if (not path.is_absolute() or len(path.drive) != 2 or not path.drive[0].isalpha()
                or any(c == ".." or ":" in c or os.path.isreserved(c) for c in path.parts[1:])):
            raise LibraryError(Problem.UNSAFE)
        for component in path.parts[1:]:
            validate_name(component)
        self.check_destination(path, allow_sync=allow_sync)
        if transfer:
            if _drive_type(path.anchor) not in (2, 3, 5):  # removable, fixed, optical
                raise LibraryError(Problem.UNSAFE)
        elif not fixed_ntfs(path.anchor) or (not parent and not path.name):
            raise LibraryError(Problem.UNSAFE)
        with ExitStack() as held:
            current = Path(path.anchor)
            for part in path.parts[1:]:
                current /= part
                # Allow reads/writes, deny delete sharing. Never follow a junction.
                held.enter_context(hold_directory(current))
                if parent or current != path:
                    if regular_file(current / "makerhub.json") or regular_file(current / "creation.pending"):
                        raise LibraryError(Problem.UNSAFE)
            canonical = path.resolve(strict=True)
            self.check_destination(canonical, allow_sync=allow_sync)
            if canonical.drive.casefold() != path.drive.casefold():
                raise LibraryError(Problem.UNSAFE)
            yield canonical
