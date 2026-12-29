"""Exercise Windows setup without reaching a package host or the desktop."""

from hashlib import file_digest
import os
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

import pytest

from release import install, setup_archive
from release.inventory import ROOT


@pytest.mark.skipif(not (ROOT / ".git").exists(), reason="Packaging requires a Git checkout")
def test_setup_archive_contains_source_only(tmp_path: Path) -> None:
    package = setup_archive.build(tmp_path)
    with ZipFile(package) as archive:
        files = archive.namelist()
        assert len(files) == len(set(files))
        assert all(path.startswith(package.stem + "/") for path in files)
        assert all(Path(path).suffix in {"", ".cmd", ".md", ".py", ".toml", ".txt"} for path in files)
        assert f"{package.stem}/release/install.py" in files
        assert f"{package.stem}/src/makerhub/storage/migrations/versions/0006_sales.py" in files
        assert f"{package.stem}/requirements/development.txt" not in files
        assert archive.read(f"{package.stem}/LICENSE") == (ROOT / "LICENSE").read_bytes()
    with package.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    assert package.with_suffix(".zip.sha256").read_text().split() == [digest, package.name]
    with pytest.raises(FileExistsError):
        setup_archive.build(tmp_path)


def test_locked_build_dependencies() -> None:
    setup = (ROOT / "requirements/install.txt").read_text().splitlines()
    development = (ROOT / "requirements/development.txt").read_text().splitlines()
    assert "-r runtime.txt" in setup
    for name in ("setuptools", "packaging", "wheel"):
        line, = [line for line in setup if line.startswith(name + "==")]
        assert line in development and re.search(r"--hash=sha256:[0-9a-f]{64}$", line)


def test_install_reuses_verified_version(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    version, label = install.identity(ROOT)
    folder = tmp_path / label
    folder.mkdir()
    receipt = folder / "installed.txt"
    receipt.write_text("env-1234abcd")
    calls = []
    monkeypatch.setattr(install, "verify", lambda path, number: calls.append((path, number)))
    assert install.install(ROOT, tmp_path) == folder / "env-1234abcd"
    assert calls == [(folder / "env-1234abcd", version)]
    receipt.write_text("../outside")
    with pytest.raises(ValueError, match="Invalid installation record"):
        install.install(ROOT, tmp_path)
    assert len(calls) == 1


def test_failed_install_keeps_prior_attempt_and_no_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / install.identity(ROOT)[1]
    prior = folder / "env-1234abcd"
    prior.mkdir(parents=True)
    (prior / "keep").write_text("unchanged")

    def fail(*args: object, **kwargs: object) -> None:
        raise subprocess.CalledProcessError(1, ["venv"])

    monkeypatch.setattr(install, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        install.install(ROOT, tmp_path)
    assert (prior / "keep").read_text() == "unchanged"
    assert not (folder / "installed.txt").exists()
    assert not list(folder.glob("work-*"))


def test_setup_refuses_bad_cached_tool(tmp_path: Path) -> None:
    destination = tmp_path / "Programs/MakerHub"
    destination.mkdir(parents=True)
    uv = destination / "uv-0.14.0.exe"
    uv.write_bytes(b"fixture")
    env = dict(os.environ, LOCALAPPDATA=str(tmp_path))
    result = subprocess.run(["cmd.exe", "/d", "/c", "Install MakerHub.cmd"],
                            input=b"Y", capture_output=True, timeout=30, cwd=ROOT, env=env)
    assert result.returncode != 0 and b"Unexpected uv executable" in result.stderr
    assert uv.read_bytes() == b"fixture" and not (destination / "runtime").exists()
