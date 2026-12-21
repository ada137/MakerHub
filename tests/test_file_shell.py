"""Exercise native marshaling without looking up a user folder or invoking an application."""

import ctypes
from pathlib import Path
from uuid import UUID

import pytest

from makerhub.domain.catalog import CatalogError
from makerhub.integrations import shell


@pytest.mark.parametrize("found", [True, False])
def test_known_folder_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, found: bool) -> None:
    desktop = tmp_path / "OneDrive" / "Plocha – dílna"
    buffer = ctypes.create_unicode_buffer(str(desktop))
    calls = []
    released = []
    native = ctypes.WINFUNCTYPE(shell._known.restype, *shell._known.argtypes)

    def known(folder_id: int, flags: int, token: int | None, output: ctypes.c_void_p) -> int:
        calls.append((UUID(bytes_le=ctypes.string_at(folder_id, 16)), flags, token))
        output[0] = ctypes.addressof(buffer)
        return 0 if found else -1

    monkeypatch.setattr(shell, "_known", native(known))
    monkeypatch.setattr(shell._ole, "CoTaskMemFree", lambda p: released.append(p.value))
    if found:
        assert shell.WindowsShell().desktop() == desktop
    else:
        with pytest.raises(CatalogError, match="Desktop is unavailable"):
            shell.WindowsShell().desktop()
    assert calls == [(UUID("b4bfcc3a-db2c-424c-b029-7fe99a87c641"), 0x4000, None)]
    assert released == [ctypes.addressof(buffer)]
    assert not desktop.exists()


def test_explorer_selects_the_file_without_launching_it(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Let the real Windows parser create a PIDL for our temporary file, but intercept Explorer.
    path = tmp_path / "Clamp & spacer (new).txt"
    path.write_text("Test", encoding="utf-8")
    calls = []

    def select(pidl: ctypes.c_void_p, count: int, children: None, flags: int) -> int:
        calls.append((bool(pidl.value), count, children, flags))
        return 0

    monkeypatch.setattr(shell, "_select", select)
    shell.WindowsShell().reveal(path)
    assert calls == [(True, 0, None, 0)]


def test_association_uses_open_verb_only_for_allowed_suffixes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = []
    monkeypatch.setattr(shell.os, "startfile", lambda path, verb: opened.append((path, verb)))
    adapter = shell.WindowsShell()
    allowed = [tmp_path / f"copy.{ext}" for ext in ("txt", "PDF", "jpg", "jpeg", "png", "webp")]
    for path in allowed:
        adapter.open_copy(path)
    for suffix in ("gcode", "nc", "stl", "svg", "zip", "3mf", "bat", "exe", "lnk", "ps1", "unknown"):
        with pytest.raises(CatalogError):
            adapter.open_copy(tmp_path / f"copy.txt.{suffix}")
    assert opened == [(path, "open") for path in allowed]
