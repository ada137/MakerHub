"""Supervise all model parsing outside Qt. Only PNG and packed vertex bytes return."""

from concurrent.futures import ThreadPoolExecutor, wait
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError
from makerhub.domain.previews import MAX_FACES, MAX_IMAGE, MESHES, STRIDE, Rendered
from makerhub.integrations.images import valid_cache
from makerhub.integrations.windows import regular_file

TIMEOUT = 15.0


def _result(raw: bytes, mesh: bool) -> Rendered:
    size = int.from_bytes(raw[:4], "little")
    count = len(raw) - size - 4
    if (not 0 < size <= MAX_IMAGE or count < 0 or count % (3 * STRIDE)
            or count > MAX_FACES * 3 * STRIDE or bool(count) != mesh):
        raise CatalogError("Invalid preview response.")
    image = raw[4:4 + size]
    if not valid_cache(image):
        raise CatalogError("Invalid preview image.")
    return Rendered(image, raw[4 + size:])


def worker_command(kind: str, interactive: bool) -> list[str]:
    args = [kind, "view" if interactive else "image"]
    if getattr(sys, "frozen", False):
        worker = Path(sys.executable).with_name("MakerHubPreview.exe")
        try:
            if not regular_file(worker):
                raise FileNotFoundError(worker)
        except (LibraryError, OSError) as exc:
            raise CatalogError("Preview worker unavailable. Extract the complete MakerHub folder.") from exc
        return [str(worker), *args]
    return [sys.executable, "-I", "-m", "makerhub.integrations.preview_worker", *args]


def process(data: bytes, kind: str, interactive: bool, meter: Meter) -> Rendered:
    meter.tick()
    command = worker_command(kind, interactive)
    deadline = monotonic() + TIMEOUT
    with (subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                           env={**os.environ, "OPENBLAS_NUM_THREADS": "1"}) as child,
          ThreadPoolExecutor(1) as pipes):
        # Windows pipe writes can block even with communicate(timeout=...).
        task = pipes.submit(child.communicate, data)
        try:
            while not wait([task], timeout=0.05).done:
                meter.tick()
                if monotonic() >= deadline:
                    raise CatalogError("Preview timed out. Try a simpler model.")
            output, _ = task.result()
        finally:
            if child.poll() is None:
                child.kill()
        meter.tick()
        if child.returncode == 2:
            raise CatalogError("Preview worker unavailable. Check the installation and process permissions.")
        if child.returncode and kind == "SVG":
            raise CatalogError("No preview. This SVG is invalid, too complex or uses unsupported content.")
        if child.returncode == 4:
            if kind == "3MF":
                raise CatalogError("Preview limit exceeded. Use a smaller 3MF package.")
            raise CatalogError(f"Preview limit exceeded. Try a simpler model (up to {MAX_FACES:,} triangles).")
        if child.returncode:
            if kind == "3MF":
                raise CatalogError("No readable embedded preview in this 3MF file.")
            raise CatalogError("No preview. The model is damaged or contains no supported surfaces.")
        return _result(output, interactive and kind in MESHES)
