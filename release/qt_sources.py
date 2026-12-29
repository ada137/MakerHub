"""Stage pinned upstream source candidates for review. Never extract or publish."""

from hashlib import sha256
from pathlib import Path
import sys
import tempfile
from urllib.request import urlopen

from release.inventory import ROOT, digest

BASE = "https://download.qt.io/official_releases/"
QT = "qt/6.12/6.12.1/submodules/"
SOURCES = {
    QT + "qtbase-everywhere-src-6.12.1.tar.xz":
        "cd837bb9fd631e20439a04eaa0c2f252f19ad92fdf5adf10229d0fbc2fab2d53",
    QT + "qtimageformats-everywhere-src-6.12.1.tar.xz":
        "20a40732228cf0734c5b2335d4a816c1cab97dcdcc6d13073c0b1065e1c6c608",
    QT + "qtsvg-everywhere-src-6.12.1.tar.xz":
        "6a7157a9a0556a129ae6582c7fbe57a0d6c0b83083cfcbd38d5d4a93b30c46e1",
    "QtForPython/pyside6/PySide6-6.12.1-src/pyside-setup-everywhere-src-6.12.1.tar.xz":
        "0aa1cc6fccad1a3d326c01a793597d2c7cc9c81a9da2c2dd37e5d0bab04f2300",
    "qtwebengine/6.140/6.140.0/src/qtwebengine-everywhere-src-6.140.0.tar.xz":
        "82352854a1d01dfe6abeefaf023554e4722c1d7df48ba3ce0078f6c0a9c7e1a3",
}


def collect(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for source, expected in SOURCES.items():
        target = folder / Path(source).name
        if target.is_symlink() or (target.exists() and digest(target) != expected):
            raise ValueError(f"Existing file differs. Preserved {target.name}")
        if not target.exists():
            print(f"Downloading {target.name}", flush=True)
            with tempfile.TemporaryDirectory(dir=folder) as temp:
                staged = Path(temp) / "download"
                checksum = sha256()
                with urlopen(BASE + source, timeout=60) as response, staged.open("xb") as output:
                    if not response.geturl().startswith("https://"):
                        raise ValueError("Insecure Qt mirror")
                    while chunk := response.read(1024**2):
                        if output.tell() + len(chunk) > 700 * 1024**2:
                            raise ValueError("Source archive exceeds size limit")
                        checksum.update(chunk)
                        output.write(chunk)
                if checksum.hexdigest() != expected:
                    raise ValueError(f"Source digest mismatch for {target.name}")
                # The Windows release host refuses to rename onto an existing file.
                staged.rename(target)
        print(f"Verified {target.name}", flush=True)


if __name__ == "__main__":
    if sys.platform != "win32":
        raise SystemExit("Use the Windows release host.")
    try:
        collect(ROOT / "build" / "qt-sources")
    except (OSError, ValueError) as error:
        raise SystemExit(f"Source collection incomplete. {error}") from error
