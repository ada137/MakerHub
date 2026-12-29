"""Package the Windows source installer without any downloaded or compiled code."""

from hashlib import file_digest
from pathlib import Path
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from release.install import SOURCE, identity

FILES = (
    "Install MakerHub.cmd", "LICENSE", "pyproject.toml", "requirements/runtime.txt",
    "requirements/install.txt", "release/artwork.py", "release/install.py",
    "docs/SETUP.md", "docs/USER-GUIDE.md",
)


def payload() -> list[str]:
    tracked = subprocess.check_output(
        ["git", "ls-files", "-z", "--", "src/makerhub"], cwd=SOURCE
    ).decode("utf-8").split("\0")
    code = [name for name in tracked if name.endswith(".py")]
    if "src/makerhub/__main__.py" not in code:
        raise ValueError("Missing tracked MakerHub source")
    return sorted([*FILES, *code])


def build(destination: Path) -> Path:
    version = identity(SOURCE)[1]
    name = f"MakerHub-{version}-setup-win-x64"
    destination.mkdir(parents=True, exist_ok=True)
    package = destination / f"{name}.zip"
    checksum = destination / f"{name}.zip.sha256"
    if checksum.exists():
        raise FileExistsError(checksum)
    paths = payload()
    with ZipFile(package, "x", ZIP_DEFLATED, compresslevel=9) as output:
        for relative in paths:
            path = SOURCE / relative
            if path.resolve() != path or not path.is_file():
                raise ValueError(f"Unexpected setup input {relative}")
            data = path.read_bytes()
            data.decode("utf-8")
            if relative.endswith(".cmd"):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            output.writestr(f"{name}/{relative}", data)
    with ZipFile(package) as check:
        if check.namelist() != [f"{name}/{p}" for p in paths] or check.testzip():
            raise ValueError("Invalid source installer")
    with package.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    with checksum.open("x", encoding="ascii") as output:
        output.write(f"{digest}  {package.name}\n")
    return package


if __name__ == "__main__":
    print(build(SOURCE / "dist"))
