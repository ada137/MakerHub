"""Install a local MakerHub source release into a private Windows environment."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

SOURCE = Path(__file__).resolve().parents[1]
_ENV_NAME = re.compile(r"env-[a-z0-9_]{8}")
_VERIFY = """
import sys
from pathlib import Path
from importlib.metadata import version
from makerhub import app
from makerhub.integrations import preview_worker
from makerhub.storage.database import MIGRATIONS
if version('makerhub') != sys.argv[1] or not Path(app.__file__).is_relative_to(sys.prefix):
    raise SystemExit('Incorrect MakerHub installation.')
if not (MIGRATIONS / 'env.py').is_file() or not list((MIGRATIONS / 'versions').glob('0007_*.py')):
    raise SystemExit('Missing database migrations.')
"""
_SHORTCUT = """
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($env:MH_LINK)
$link.TargetPath = $env:MH_TARGET
$link.WorkingDirectory = $env:MH_FOLDER
$link.IconLocation = $env:MH_ICON + ',0'
$link.Description = 'Open MakerHub'
$link.Save()
$local = [IO.Path]::Combine($env:MH_FOLDER, [IO.Path]::GetFileName($env:MH_LINK))
if (-not [IO.File]::Exists($local)) { [IO.File]::Copy($env:MH_LINK, $local, $false) }
if ($env:MH_DESKTOP -eq 'yes') {
    $desktop = [Environment]::GetFolderPath('DesktopDirectory')
    if (-not $desktop) { throw 'No desktop folder was found.' }
    $dest = [IO.Path]::Combine($desktop, [IO.Path]::GetFileName($env:MH_LINK))
    if ([IO.File]::Exists($dest)) {
        Write-Host 'An existing desktop shortcut was preserved.'
    } else {
        [IO.File]::Copy($env:MH_LINK, $dest, $false)
    }
}
"""


def identity(source: Path) -> tuple[str, str]:
    config = tomllib.loads((source / "pyproject.toml").read_text(encoding="utf-8"))
    version = config["project"]["version"]
    beta = config["tool"]["makerhub"]["beta"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version) or type(beta) is not int or beta < 1:
        raise ValueError("Invalid MakerHub release metadata")
    return version, f"{version}-beta.{beta}"


def run(python: Path, *args: str, folder: Path) -> None:
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PIP_", "PYTHON"))}
    env.update(PIP_CONFIG_FILE=os.devnull, TMPDIR=str(folder), TMP=str(folder), TEMP=str(folder))
    subprocess.run([python, "-I", *args], cwd=folder, env=env, check=True)


def verify(env: Path, version: str) -> None:
    python = env / "Scripts/python.exe"
    if env.is_junction() or env.is_symlink() or not (env / "Scripts/makerhub.exe").is_file():
        raise ValueError("Missing MakerHub launcher. Install into a fresh folder.")
    run(python, "-m", "pip", "--disable-pip-version-check", "check", folder=env)
    run(python, "-c", _VERIFY, version, folder=env)


def install(source: Path, home: Path, *, wheels: Path | None = None) -> Path:
    version, release = identity(source)
    folder = home / release
    folder.mkdir(parents=True, exist_ok=True)
    receipt = folder / "installed.txt"
    if receipt.exists():
        name = receipt.read_text(encoding="ascii").strip()
        if not _ENV_NAME.fullmatch(name):
            raise ValueError("Invalid installation record. No files replaced.")
        env = folder / name
        verify(env, version)
        return env
    # Never move a venv or resume an interrupted one. Publish only after verification.
    env = Path(tempfile.mkdtemp(prefix="env-", dir=folder))
    print(f"Installing in {env}", flush=True)
    print("[3/4] Installing MakerHub and its dependencies...", flush=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix="work-") as tmp:
        work = Path(tmp)
        run(Path(sys.executable), "-m", "venv", str(env), folder=work)
        python = env / "Scripts/python.exe"
        pip = ("-m", "pip", "--disable-pip-version-check", "install", "--no-cache-dir",
               "--no-input", "--quiet")
        index = ("--index-url", "https://pypi.org/simple") if wheels is None else (
            "--no-index", "--find-links", str(wheels))
        run(python, *pip, *index, "--only-binary=:all:", "--require-hashes",
            "-r", str(source / "requirements/install.txt"), folder=work)
        project = work / "package"
        # Build from the project sources only. Leave the download folder untouched.
        shutil.copytree(source / "src/makerhub", project / "src/makerhub",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for name in ("pyproject.toml", "LICENSE"):
            shutil.copyfile(source / name, project / name)
        run(python, *pip, "--no-index", "--no-deps", "--no-build-isolation", str(project), folder=work)
        run(python, "-c", "import runpy,sys,pathlib; "
            "runpy.run_path(sys.argv[1])['draw_icon'](pathlib.Path(sys.argv[2]))",
            str(source / "release/artwork.py"), str(env / "MakerHub.ico"), folder=work)
    print("[4/4] Checking the installation...", flush=True)
    verify(env, version)
    with receipt.open("x", encoding="ascii") as output:
        output.write(env.name + "\n")
    return env


def shortcut(env: Path, desktop: bool) -> None:
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    with tempfile.TemporaryDirectory(dir=env) as work:
        link = Path(work) / f"MakerHub {env.parent.name}.lnk"
        settings = dict(os.environ, MH_LINK=str(link), MH_FOLDER=str(env),
                        MH_TARGET=str(env / "Scripts/makerhub.exe"), MH_ICON=str(env / "MakerHub.ico"),
                        MH_DESKTOP="yes" if desktop else "no")
        subprocess.run([powershell, "-NoProfile", "-NonInteractive", "-Command", _SHORTCUT],
                       env=settings, cwd=env, check=True)


def confirm(question: str) -> bool:
    try:
        return input(question + " [y/N] ").strip().lower() in {"y", "yes"}
    except EOFError:
        return False


def main() -> None:
    if sys.platform != "win32" or sys.version_info[:2] != (3, 14) or sys.maxsize < 2**32:
        raise SystemExit("Use Install MakerHub.cmd on Windows 11 x64.")
    home = Path(os.environ["LOCALAPPDATA"]) / "Programs/MakerHub"
    try:
        env = install(SOURCE, home)
        launcher = env / "Scripts/makerhub.exe"
        print(f"MakerHub is ready. Launcher: {launcher}")
        try:
            shortcut(env, confirm("Create a desktop shortcut?"))
        except (OSError, subprocess.CalledProcessError):
            print("Could not create the shortcut. You can still use the launcher above.")
        if confirm("Open MakerHub now?"):
            subprocess.Popen([launcher], cwd=env)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Setup could not finish. {error}") from error


if __name__ == "__main__":
    main()
