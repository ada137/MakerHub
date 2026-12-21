"""Publish sibling files by handle, with no replace-by-name operation."""

import ctypes
import msvcrt
import os
from collections.abc import Iterator
from contextlib import contextmanager
from ctypes import wintypes
from pathlib import Path
from typing import BinaryIO

from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations.windows import (
    _CREATE_NEW, _INVALID_HANDLE, _OPEN_EXISTING, _OPEN_REPARSE_POINT, _close, _create, _kernel, regular_file,
)

_info = _kernel.SetFileInformationByHandle
_info.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
_info.restype = wintypes.BOOL


class _Rename(ctypes.Structure):
    _fields_ = [("flags", wintypes.DWORD), ("root", wintypes.HANDLE),
                ("length", wintypes.DWORD), ("name", wintypes.WCHAR * 1)]


@contextmanager
def locked_file(path: Path, *, create: bool = False) -> Iterator[BinaryIO]:
    """Deny writes and replacement. The descriptor owns the Win32 handle."""
    access = 0x80000000 | 0x10000  # GENERIC_READ | DELETE
    handle = _create(str(path), access | (0x40000000 if create else 0), 1, None,
                     _CREATE_NEW if create else _OPEN_EXISTING, _OPEN_REPARSE_POINT, None)
    if handle == _INVALID_HANDLE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        descriptor = msvcrt.open_osfhandle(handle, os.O_BINARY | (os.O_RDWR if create else os.O_RDONLY))
    except OSError:
        _close(handle)
        raise
    with os.fdopen(descriptor, "r+b" if create else "rb") as stream:
        if not regular_file(path):
            raise LibraryError(Problem.UNSAFE)
        yield stream


def rename(handle: BinaryIO, path: Path) -> None:
    encoded = str(path).encode("utf-16-le")
    payload = ctypes.create_string_buffer(ctypes.sizeof(_Rename) + len(encoded))
    info = _Rename.from_buffer(payload)
    info.length = len(encoded)
    ctypes.memmove(ctypes.addressof(payload) + _Rename.name.offset, encoded, len(encoded))
    # FileRenameInfo with ReplaceIfExists false. No intervening file can be clobbered.
    if not _info(msvcrt.get_osfhandle(handle.fileno()), 3, payload, len(payload)):
        raise ctypes.WinError(ctypes.get_last_error())


def discard(handle: BinaryIO) -> None:
    disposition = wintypes.BOOL(True)
    if not _info(msvcrt.get_osfhandle(handle.fileno()), 4,
                 ctypes.byref(disposition), ctypes.sizeof(disposition)):
        raise ctypes.WinError(ctypes.get_last_error())
