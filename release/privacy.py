"""Inspect our own freshly built files, including compressed Python modules."""

from pathlib import Path
from zipfile import ZipFile

from release.inventory import ROOT


def markers(home: Path, project: Path) -> tuple[bytes, ...]:
    values = {str(home), str(project), "MakerHub_TestData"}
    return tuple(
        text.lower().encode(encoding)
        for value in values
        for text in (value, value.replace("\\", "/"), value.replace("\\", "\\\\"))
        for encoding in ("utf-8", "utf-16-le")
    )


def inspect_bytes(data: bytes, patterns: tuple[bytes, ...], source: str) -> None:
    lowered = data.lower()
    if any(pattern in lowered for pattern in patterns):
        raise ValueError(f"Local build marker found in {source}")


def check_package(bundle: Path) -> None:
    # The release venv contains PyInstaller. The app and test venv do not need it.
    from PyInstaller.archive.readers import CArchiveReader

    patterns = markers(Path.home(), ROOT)
    entries = 0
    for path in sorted(bundle.rglob("*")):
        name = path.relative_to(bundle).as_posix()
        inspect_bytes(name.encode(), patterns, "package path")
        if not path.is_file():
            continue
        inspect_bytes(path.read_bytes(), patterns, name)
        entries += 1
        if path.suffix.lower() == ".zip":
            with ZipFile(path) as archive:
                for item in archive.infolist():
                    inspect_bytes(archive.read(item), patterns, name)
                    entries += 1
        if path.suffix.lower() == ".exe":
            reader = CArchiveReader(str(path))
            for key, entry in reader.toc.items():
                if entry[-1] == "z":
                    modules = reader.open_embedded_archive(key)
                    for module in modules.toc:
                        data = modules.extract(module, raw=True)
                        if data is not None:
                            inspect_bytes(data, patterns, f"{name} embedded module {module}")
                            entries += 1
                else:
                    inspect_bytes(reader.extract(key), patterns, name)
                    entries += 1
    print(f"Checked {entries} files and embedded entries for local build markers", flush=True)
