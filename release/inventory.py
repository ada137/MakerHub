"""Collect the declared notices and check the exact private distribution tree."""

from hashlib import file_digest
from importlib.metadata import distribution
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
INVENTORY = "FILES.sha256"
MODULES = {"Core", "Gui", "Widgets", "Svg", "Pdf", "PrintSupport", "OpenGL",
           "OpenGLWidgets", "Network"}
MIGRATIONS = Path("makerhub/storage/migrations")


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def locked_packages() -> dict[str, str]:
    pins = {}
    for lock in ("runtime", "release"):
        lines = (ROOT / "requirements" / f"{lock}.txt").read_text(encoding="utf-8").splitlines()
        for line in lines:
            if "==" in line:
                name, version = line.split()[0].split("==")
                if distribution(name).version != version:
                    raise RuntimeError(f"Wrong build dependency version for {name}")
                pins[name] = version
    return pins


def notices(bundle: Path, pins: dict[str, str]) -> None:
    target = bundle / "licenses"
    target.mkdir()
    for name in ("gpl-3.0.txt", "lgpl-3.0.txt"):
        shutil.copyfile(HERE / "licenses" / name, target / name)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    lines = ["Build inputs, including dependencies used only during packaging",
             f"CPython {sys.version.split()[0]} on Windows x64", ""]
    for name, version in sorted(pins.items()):
        package = distribution(name)
        files = [p for p in (package.files or []) if ".dist-info" in p.parts[0]]
        for entry in package.metadata.get_all("License-File", []):
            relative = Path(entry)
            if relative.anchor or ".." in relative.parts:
                raise ValueError(f"Unexpected license path in {name}")
            match, = [f for f in files if Path(*f.parts[1:]) in (relative, Path("licenses") / relative)]
            output = target / name / relative
            output.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(package.locate_file(match), output)
        terms = package.metadata.get("License-Expression") or package.metadata.get("License") or ""
        if name == "pyinstaller":
            terms = "See licenses/pyinstaller/COPYING.txt for the bootloader exception"
        elif not terms or len(terms) > 100:
            terms = f"See licenses/{name}/" if (target / name).exists() else "See package terms"
        lines.append(f"{name} {version}  {terms.strip()}")
    (bundle / "BUILD-INPUTS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    shutil.copyfile(HERE / "RIGHTS.txt", bundle / "RIGHTS.txt")
    shutil.copyfile(HERE / "NOTICES.txt", bundle / "THIRD-PARTY.txt")
    shutil.copyfile(ROOT / "docs" / "USER-GUIDE.md", bundle / "START-HERE.txt")


def validate(bundle: Path) -> None:
    """Check packaging boundaries before creating a ZIP from this new build directory."""
    runtime = bundle / "_internal"
    qt = runtime / "PySide6"
    active = {p.stem[3:] for p in qt.glob("Qt6*.dll")}
    if active != MODULES:
        raise ValueError(f"Recheck Qt module terms and dependencies for {active ^ MODULES}")
    required = [
        bundle / "MakerHub.exe", bundle / "MakerHubPreview.exe", runtime / "MakerHub.ico",
        runtime / "python314.dll", runtime / "sqlite3.dll", runtime / MIGRATIONS / "env.py",
        qt / "plugins/platforms/qwindows.dll", qt / "plugins/imageformats/qico.dll",
        qt / "plugins/imageformats/qjpeg.dll", bundle / "START-HERE.txt", bundle / "RIGHTS.txt",
        bundle / "BUILD-INPUTS.txt", bundle / "THIRD-PARTY.txt", bundle / "licenses/lgpl-3.0.txt",
        bundle / "licenses/gpl-3.0.txt", bundle / "licenses/Python.txt",
    ]
    for file in required:
        if not file.is_file() or file.stat().st_size == 0:
            raise ValueError(f"Missing release component {file.name}")
    scripts = {Path("env.py"), *(Path("versions") / p.name for p in
                                (ROOT / "src" / MIGRATIONS / "versions").glob("[0-9]*.py"))}
    if {p.relative_to(runtime / MIGRATIONS) for p in (runtime / MIGRATIONS).rglob("*.py")} != scripts:
        raise ValueError("Missing or unexpected migrations")
    for item in scripts:
        if digest(runtime / MIGRATIONS / item) != digest(ROOT / "src" / MIGRATIONS / item):
            raise ValueError(f"Migration changed during packaging {item}")
    top = {p.name for p in required if p.parent == bundle} | {"licenses", "_internal", INVENTORY}
    for path in bundle.rglob("*"):
        rel = path.relative_to(bundle)
        if path.is_symlink() or path.is_junction() or rel.parts[0] not in top:
            raise ValueError(f"Unexpected package entry {rel}")
        if (path.name.casefold() in {"settings.json", "makerhub.log", ".env", ".git", "runtime-data",
                                     "automatic.json", "restore.pending", "tests", "__pycache__"}
                or (path.suffix.lower() == ".json" and not path.is_relative_to(runtime / "trimesh/resources"))
                or path.suffix.casefold() in {".db", ".mhbackup", ".log", ".sqlite", ".sqlite3", ".pyc"}
                or (path.suffix.lower() == ".exe" and path not in required)
                or ("webengine" in path.name.casefold() and rel.parts[0] != "licenses")
                or (path.suffix == ".py" and not path.is_relative_to(runtime / MIGRATIONS))):
            raise ValueError(f"Unexpected package content {rel}")


def manifest(bundle: Path) -> str:
    return "".join(f"{digest(p)}  {p.relative_to(bundle).as_posix()}\n"
                   for p in sorted(bundle.rglob("*")) if p.is_file() and p != bundle / INVENTORY)
