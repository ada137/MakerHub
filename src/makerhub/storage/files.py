import json
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from makerhub.integrations.windows import hold_directory, regular_file, validate_name


@contextmanager
def inside(root: Path, *parts: str, create: bool = False) -> Iterator[Path]:
    with ExitStack() as held:
        current = root
        for part in parts:
            validate_name(part)
            current /= part
            if create:
                try:
                    current.mkdir()
                except FileExistsError:
                    # Check an existing entry by handle without following it first.
                    pass
            held.enter_context(hold_directory(current))
        yield current


def read_record(path: Path, *, limit: int = 65536) -> dict[str, object]:
    if not regular_file(path):
        raise FileNotFoundError
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Record too large")
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected object")
    return data


def write_record(path: Path, data: dict[str, object], *, replace: bool = False, limit: int = 65536) -> None:
    """Stage next to the destination. On Windows rename refuses any collision."""
    payload = (json.dumps(data, indent=2) + "\n").encode("utf-8")
    if len(payload) > limit:
        raise ValueError("Record too large")
    tmp = NamedTemporaryFile(dir=path.parent, prefix=".makerhub-", delete=False)
    staged = Path(tmp.name)
    try:
        with tmp:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
        if replace and regular_file(path):
            staged.replace(path)
        else:
            staged.rename(path)
    finally:
        staged.unlink(missing_ok=True)
