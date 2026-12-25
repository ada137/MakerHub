"""One request per Windows process. Apply a hard commit limit before any content is read."""

import ctypes as ct
import sys
from ctypes import wintypes

from makerhub.domain.previews import MAX_IMAGE, SUPPORTED, byte_limit


class _BasicLimits(ct.Structure):
    _fields_ = [
        ("process_time", ct.c_int64), ("job_time", ct.c_int64), ("flags", wintypes.DWORD),
        ("minimum", ct.c_size_t), ("maximum", ct.c_size_t), ("active", wintypes.DWORD),
        ("affinity", ct.c_size_t), ("priority", wintypes.DWORD), ("scheduling", wintypes.DWORD),
    ]


class _ExtendedLimits(ct.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io", ct.c_uint64 * 6), ("process_memory", ct.c_size_t),
        ("job_memory", ct.c_size_t), ("peak_process", ct.c_size_t), ("peak_job", ct.c_size_t),
    ]


def _limit() -> None:
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    job = wintypes.HANDLE(kernel.CreateJobObjectW(None, None))
    limits = _ExtendedLimits()
    limits.basic.flags = 0x100 | 0x8  # PROCESS_MEMORY and ACTIVE_PROCESS
    limits.basic.active = 1
    limits.process_memory = 1024**3
    if (not job or not kernel.SetInformationJobObject(job, 9, ct.byref(limits), ct.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(-1))):
        raise ct.WinError(ct.get_last_error())
    # The kernel owns the handle until this one-shot process exits.


def main(kind: str, mode: str) -> int:
    try:
        _limit()
    except OSError:
        return 2
    if kind not in SUPPORTED or mode not in ("image", "view"):
        return 3
    raw = sys.stdin.buffer.read(byte_limit(kind) + 1)
    if not 0 < len(raw) <= byte_limit(kind):
        return 4
    vertices = b""
    if kind == "3MF":
        from makerhub.integrations.plate_image import embedded

        image = embedded(raw)
    elif kind == "SVG":
        from makerhub.integrations.svg import render_svg

        image = render_svg(raw)
    else:
        from makerhub.integrations.mesh import TooComplex, decode, interleaved
        from makerhub.integrations.raster import render

        try:
            points, normals = decode(raw, kind)
            image = render(points, normals)
            if mode == "view":
                vertices = interleaved(points, normals)
        except TooComplex:
            return 4
    if not 0 < len(image) <= MAX_IMAGE:
        return 3
    sys.stdout.buffer.write(len(image).to_bytes(4, "little"))
    sys.stdout.buffer.write(image)
    sys.stdout.buffer.write(vertices)
    return 0


if __name__ == "__main__":
    try:
        status = main(*sys.argv[1:])
    except ImportError:
        status = 2
    except MemoryError:
        status = 4
    except Exception:
        # Never pass parser exceptions, model text or local paths across the boundary.
        status = 3
    sys.exit(status)
