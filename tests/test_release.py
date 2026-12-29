"""Release boundaries. The full executable and ZIP checks run separately on Windows."""

from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import shutil
import sys
import tomllib
from zipfile import ZipFile

import pytest

from makerhub.app import installation
from makerhub.domain.backup import VERSION
from makerhub.domain.catalog import CatalogError
from makerhub.integrations.preview_process import worker_command
from makerhub.storage.database import MIGRATIONS
from release import qt_sources
from release.build import archive, candidate_name
from release.inventory import INVENTORY, MODULES, ROOT, manifest, validate
from release.privacy import inspect_bytes, markers
from release.smoke import child_environment


def test_source_and_packaged_license_agree() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["license"] == "GPL-3.0-only"
    assert "LICENSE" in project["license-files"]
    bundled = ROOT / "release" / "licenses" / "gpl-3.0.txt"
    assert bundled.read_text(encoding="utf-8") == (ROOT / "LICENSE").read_text(encoding="utf-8")
    for filename in ("RIGHTS.txt", "MakerHub.spec"):
        assert project["license"] in (ROOT / "release" / filename).read_text(encoding="utf-8")


def test_source_download_pin_and_retry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    class Response(BytesIO):
        def geturl(self) -> str:
            return "https://example.invalid/fixture"

    calls = []

    def download(url: str, timeout: int) -> Response:
        calls.append(url)
        return Response(b"bad" if len(calls) == 1 else b"ok")

    monkeypatch.setattr(qt_sources, "urlopen", download)
    monkeypatch.setattr(qt_sources, "SOURCES", {"test/file.tar.xz": sha256(b"ok").hexdigest()})
    target = tmp_path / "file.tar.xz"
    with pytest.raises(ValueError, match="digest mismatch"):
        qt_sources.collect(tmp_path)
    assert not list(tmp_path.iterdir())
    qt_sources.collect(tmp_path)
    qt_sources.collect(tmp_path)
    assert target.read_bytes() == b"ok"
    target.write_bytes(b"other")
    with pytest.raises(ValueError, match="Preserved"):
        qt_sources.collect(tmp_path)
    assert target.read_bytes() == b"other" and len(calls) == 2


def test_release_version_and_source_worker() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert VERSION == project["project"]["version"]
    assert candidate_name() == f"MakerHub-{VERSION}-beta.1-win-x64.zip"
    assert worker_command("OBJ", True) == [
        sys.executable, "-I", "-m", "makerhub.integrations.preview_worker", "OBJ", "view",
    ]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16-le"])
def test_release_privacy_markers(encoding: str) -> None:
    patterns = markers(Path(r"C:\Users\Tester"), Path(r"D:\Workshop\App"))
    inspect_bytes(b"makerhub/ui/window.py", patterns, "sample")
    for text in (r"c:\USERS\tester\file", "D:/Workshop/App", r"C:\\Users\\Tester", "MakerHub_TestData"):
        with pytest.raises(ValueError, match="Local build marker found in sample") as error:
            inspect_bytes(text.encode(encoding), patterns, "sample")
        assert text not in str(error.value)


def test_frozen_install_and_worker_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    folder = tmp_path / "Private dílna"
    folder.mkdir()
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(folder / "MakerHub.exe"))
    assert installation() == folder
    worker = folder / "MakerHubPreview.exe"
    # A same-name file in the working directory is never a fallback.
    monkeypatch.chdir(tmp_path)
    (tmp_path / worker.name).touch()
    with pytest.raises(CatalogError, match="complete MakerHub folder"):
        worker_command("STL", True)
    worker.touch()
    assert worker_command("STL", True) == [str(worker), "STL", "view"]
    assert worker_command("3MF", False) == [str(worker), "3MF", "image"]
    os.link(worker, tmp_path / "other.exe")
    with pytest.raises(CatalogError, match="complete MakerHub folder"):
        worker_command("OBJ", True)


def test_native_launch_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONPATH", str(ROOT))
    monkeypatch.setenv("QT_PLUGIN_PATH", str(ROOT))
    child = child_environment(tmp_path, "2")
    assert "PYTHONPATH" not in child and "QT_PLUGIN_PATH" not in child
    assert str(ROOT) not in child["PATH"]
    assert Path(child["LOCALAPPDATA"]).parent == tmp_path
    assert child["QT_SCALE_FACTOR"] == "2"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    bundle = tmp_path / "Example"
    internal = bundle / "_internal"
    qt = internal / "PySide6"
    for path in ["MakerHub.exe", "MakerHubPreview.exe", "START-HERE.txt", "RIGHTS.txt",
                 "THIRD-PARTY.txt", "BUILD-INPUTS.txt", "licenses/lgpl-3.0.txt", "licenses/gpl-3.0.txt",
                 "licenses/Python.txt", "_internal/python314.dll", "_internal/MakerHub.ico",
                 "_internal/sqlite3.dll", "_internal/PySide6/plugins/platforms/qwindows.dll",
                 "_internal/PySide6/plugins/imageformats/qico.dll", "_internal/PySide6/plugins/imageformats/qjpeg.dll"]:
        (bundle / path).parent.mkdir(parents=True, exist_ok=True)
        (bundle / path).write_bytes(b"fixture")
    for module in MODULES:
        (qt / f"Qt6{module}.dll").touch()
    shutil.copytree(MIGRATIONS, internal / "makerhub/storage/migrations",
                    ignore=shutil.ignore_patterns("__init__.py", "__pycache__"))
    validate(bundle)
    return bundle


@pytest.mark.parametrize("extra", [
    "MakerHubCheck.exe", "_internal/test.mhbackup", "_internal/library.sqlite3",
    "_internal/settings.json", "_internal/automatic-example.json", "_internal/local.log",
    "_internal/PySide6/Qt6VirtualKeyboard.dll", "_internal/other.py",
])
def test_unexpected_content_prevents_packaging(tree: Path, extra: str) -> None:
    (tree / extra).touch()
    with pytest.raises(ValueError):
        validate(tree)


def test_migration_and_plugin_required(tree: Path) -> None:
    env = tree / "_internal/makerhub/storage/migrations/env.py"
    env.write_bytes(b"changed")
    with pytest.raises(ValueError, match="Migration changed"):
        validate(tree)
    shutil.copyfile(MIGRATIONS / "env.py", env)
    (tree / "_internal/PySide6/plugins/platforms/qwindows.dll").unlink()
    with pytest.raises(ValueError, match="Missing release component"):
        validate(tree)


def test_zip_has_one_root_and_no_replace(tree: Path, tmp_path: Path) -> None:
    output = tmp_path / "example-private.zip"
    archive(tree, output)
    data = output.read_bytes()
    with pytest.raises(FileExistsError):
        archive(tree, output)
    assert output.read_bytes() == data
    with ZipFile(output) as zipped:
        assert all(name.startswith(output.stem + "/") for name in zipped.namelist())
        assert zipped.read(f"{output.stem}/{INVENTORY}").decode() == manifest(tree)
