"""Build and check a local Windows candidate. Never sign, install or publish."""

import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
import tomllib
from zipfile import ZIP_DEFLATED, ZipFile

from release.inventory import HERE, INVENTORY, ROOT, digest, locked_packages, manifest, notices, validate
from release.smoke import exercise
from release.privacy import check_package


def candidate_name() -> str:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = config["project"]["version"]
    beta = config["tool"]["makerhub"]["beta"]
    if type(beta) is not int or not 1 <= beta <= 65535:
        raise ValueError("Invalid Windows beta number")
    return f"MakerHub-{version}-beta.{beta}-win-x64.zip"


def archive(bundle: Path, target: Path) -> None:
    validate(bundle)
    (bundle / INVENTORY).write_text(manifest(bundle), encoding="utf-8", newline="\n")
    with ZipFile(target, "x", ZIP_DEFLATED, compresslevel=6) as output:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                output.write(path, Path(target.stem) / path.relative_to(bundle))


def verify(candidate: Path, checker: Path) -> None:
    # Only open our own just-created archive, in a new disposable directory.
    with tempfile.TemporaryDirectory(prefix="MakerHub ZIP Ž ") as directory:
        base = Path(directory)
        with ZipFile(candidate) as zipped:
            zipped.extractall(base)
        bundle = base / candidate.stem
        validate(bundle)
        files = (bundle / INVENTORY).read_text(encoding="utf-8")
        if manifest(bundle) != files:
            raise RuntimeError("Extracted files differ from the build")
        exercise(bundle, base, checker)
        if manifest(bundle) != files:
            raise RuntimeError("The app changed the installation directory")
        size = sum(p.stat().st_size for p in bundle.rglob("*") if p.is_file())
        print(f"Extracted {size:,} bytes in {len(files.splitlines()) + 1} files")


def build() -> None:
    if (sys.platform != "win32" or platform.machine() != "AMD64" or sys.maxsize < 2**32
            or sys.version_info[:2] != (3, 14) or sys.prefix == sys.base_prefix or not __debug__):
        raise SystemExit("Use the isolated Windows x64 CPython 3.14 release environment.")
    pins = locked_packages()
    destination = ROOT / "dist" / candidate_name()
    checksum = destination.with_suffix(".zip.sha256")
    if destination.exists() or checksum.exists():
        raise FileExistsError("Preserve the previous package elsewhere before rebuilding this version.")
    work = ROOT / "build"
    work.mkdir(exist_ok=True)
    stage = Path(tempfile.mkdtemp(dir=work, prefix="beta-"))
    print(f"Local build evidence in {stage}", flush=True)
    subprocess.run([sys.executable, "-m", "PyInstaller", "--log-level", "WARN",
                    "--workpath", stage, "--distpath", stage / "output", HERE / "MakerHub.spec"],
                   cwd=ROOT, check=True, env={**os.environ, "PYINSTALLER_CONFIG_DIR": str(stage / "cache")})
    bundle = stage / "output" / "MakerHub"
    notices(bundle, pins)
    check_package(bundle)
    candidate = stage / destination.name
    archive(bundle, candidate)
    verify(candidate, stage / "MakerHub" / "MakerHubCheck.exe")
    expected = digest(candidate)
    destination.parent.mkdir(exist_ok=True)
    # Windows rename is no-replace. Both directories live on the project volume.
    candidate.rename(destination)
    with checksum.open("x", encoding="ascii") as output:
        output.write(f"{expected}  {destination.name}\n")
    print(f"Verified local candidate {destination} ({destination.stat().st_size:,} bytes)")
    print(f"SHA-256 {expected}")


if __name__ == "__main__":
    build()
