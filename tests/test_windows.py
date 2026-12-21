import _winapi
from pathlib import Path
import subprocess
import sys

import pytest

from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations.windows import LocalFolders, exclusive_lock, validate_name


@pytest.mark.parametrize("name", ["", "..", ".", "NUL", "con.txt", "a:b", "a/b", "b\\a", "trailing ", "end."])
def test_name(name: str) -> None:
    with pytest.raises(LibraryError, match="folder name"):
        validate_name(name)


@pytest.mark.parametrize("path", [r"\\example\shared\file", r"\\?\C:\file", r"C:relative",
                                  r"C:\folder\..\file", r"C:\OneDrive\Local", r"\\.\Device"])
def test_unsafe_locations(path: str) -> None:
    with pytest.raises(LibraryError) as error, LocalFolders(()).guard(Path(path)):
        pytest.fail("Unsafe location")
    assert error.value.problem is Problem.UNSAFE


def test_reject_junction_and_exclusions(tmp_path: Path) -> None:
    original = tmp_path / "original"
    original.mkdir()
    with pytest.raises(LibraryError), LocalFolders((original,)).guard(original):
        pytest.fail("Excluded path")
    junction = tmp_path / "redirect"
    _winapi.CreateJunction(str(original), str(junction))
    try:
        with pytest.raises(LibraryError), LocalFolders(()).guard(junction):
            pytest.fail("Junction allowed")
    finally:
        junction.rmdir()
    assert not list(original.iterdir())


def test_exclusive_handle_and_crash(tmp_path: Path) -> None:
    with exclusive_lock(tmp_path, creating=True):
        pass
    code = """
import os, sys
from pathlib import Path
from makerhub.integrations.windows import exclusive_lock
with exclusive_lock(Path(sys.argv[1])):
    print("locked", flush=True)
    sys.stdin.readline()
    os._exit(0)
"""
    with subprocess.Popen([sys.executable, "-c", code, str(tmp_path)], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        assert child.stdout and child.stdout.readline().strip() == "locked"
        try:
            with pytest.raises(LibraryError) as error, exclusive_lock(tmp_path):
                pytest.fail("Contended library was opened")
            assert error.value.problem is Problem.BUSY
        finally:
            child.communicate("exit\n", timeout=10)
    assert child.returncode == 0
    with exclusive_lock(tmp_path):
        pass
