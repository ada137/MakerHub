"""Limits for disposable previews. Attachment and export limits are independent."""

from dataclasses import dataclass

MESHES = ("STL", "OBJ")
SUPPORTED = ("3MF", *MESHES, "SVG")
EDGE = 512
MAX_IMAGE = 2 * 1024**2
MAX_FACES = 500_000
STRIDE = 6 * 4  # Three floats for position and three for the face normal.
CACHE_VERSION = "v1"
YAW = -32.0
PITCH = -54.0


def byte_limit(kind: str) -> int:
    return {"3MF": 128, "SVG": 4}.get(kind, 64) * 1024**2


@dataclass(frozen=True)
class Rendered:
    image: bytes
    vertices: bytes = b""

    @property
    def faces(self) -> int:
        return len(self.vertices) // (3 * STRIDE)
