"""Explicit requests only. No path is interpolated into a command line."""

import ctypes
import os
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from uuid import UUID

from makerhub.domain.assets import OPEN_TYPES
from makerhub.domain.catalog import CatalogError

_DESKTOP = UUID("b4bfcc3a-db2c-424c-b029-7fe99a87c641")
_shell = ctypes.WinDLL("shell32")
_ole = ctypes.WinDLL("ole32")
_known = _shell.SHGetKnownFolderPath
_known.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.HANDLE, ctypes.POINTER(ctypes.c_void_p)]
_known.restype = ctypes.c_long
_parse = _shell.SHParseDisplayName
_parse.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
                   wintypes.DWORD, ctypes.c_void_p]
_parse.restype = ctypes.c_long
_select = _shell.SHOpenFolderAndSelectItems
_select.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, wintypes.DWORD]
_select.restype = ctypes.c_long
_ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
_ole.CoTaskMemFree.restype = None
_ole.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
_ole.CoInitializeEx.restype = ctypes.c_long
_ole.CoUninitialize.restype = None


@contextmanager
def _shell_result() -> Iterator[ctypes.c_void_p]:
    status = _ole.CoInitializeEx(None, 2)
    if status < 0 and status != -2147417850:  # RPC_E_CHANGED_MODE means COM is already initialized.
        raise CatalogError("The Windows shell is unavailable.")
    result = ctypes.c_void_p()
    try:
        yield result
    finally:
        _ole.CoTaskMemFree(result)
        if status >= 0:
            _ole.CoUninitialize()


class WindowsShell:
    def desktop(self) -> Path:
        with _shell_result() as result:
            # KF_FLAG_DONT_VERIFY avoids a network probe for a redirected Desktop.
            if _known(_DESKTOP.bytes_le, 0x4000, None, ctypes.byref(result)) < 0 or not result.value:
                raise CatalogError("Desktop is unavailable. Choose a destination folder.")
            return Path(ctypes.wstring_at(result.value))

    def reveal(self, path: Path) -> None:
        with _shell_result() as result:
            if (_parse(str(path), None, ctypes.byref(result), 0, None) < 0 or not result.value
                    or _select(result, 0, None, 0) < 0):
                raise CatalogError("Explorer could not reveal this file.")

    def open_copy(self, path: Path) -> None:
        if path.suffix.lower() not in OPEN_TYPES:
            raise CatalogError("This file is available for copy or reveal only.")
        try:
            os.startfile(path, "open")
        except OSError as exc:
            raise CatalogError("Windows could not open the working copy. Check the file association.") from exc
