"""Immutable file metadata. Paths are values, never opened in this layer."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from makerhub.domain.catalog import CatalogError

ROLES = {"source": "Source", "production_ready": "Production-ready",
         "documentation": "Documentation", "other": "Other"}
MODES = {"managed": "Managed copy", "link": "External link"}
MAX_BYTES = 20 * 1024**3
MAX_COUNT = 10_000
MAX_DEPTH = 32
FORMATS = {
    ".stl": "STL", ".obj": "OBJ", ".3mf": "3MF", ".step": "STEP", ".stp": "STEP",
    ".svg": "SVG", ".dxf": "DXF", ".gcode": "G-code", ".gco": "G-code", ".nc": "NC",
    ".pdf": "PDF", ".zip": "ZIP", ".txt": "Text", ".jpg": "JPEG", ".jpeg": "JPEG",
    ".chitubox": "CHITUBOX", ".ctb": "CTB", ".lbrn2": "LightBurn",
    ".ai": "Illustrator", ".cdr": "CorelDRAW",
    ".png": "PNG", ".webp": "WebP", ".tif": "TIFF", ".tiff": "TIFF", ".gif": "GIF", ".bmp": "BMP",
}
OPEN_TYPES = frozenset({".txt", ".pdf", ".jpg", ".jpeg", ".png", ".webp"})
type Update = Callable[[int, int, int, int], bool]
type Signature = tuple[int, int, int, int]


class Cancelled(CatalogError):
    """The user cancelled at a safe boundary."""


@dataclass
class Meter:
    update: Update | None = None
    count: int = 0
    size: int = 0
    done: int = 0
    copied: int = 0

    def tick(self, amount: int = 0) -> None:
        self.copied += amount
        if self.update and not self.update(self.done, self.count, self.copied, self.size):
            raise Cancelled("Cancelled before completion.")


def identity(value: str) -> str:
    if not isinstance(value, str) or UUID(hex=value).hex != value:
        raise ValueError("Invalid file identity")
    return value


def managed_path(pid: str, aid: str, rid: str) -> str:
    return f"assets/{identity(pid)}/{identity(aid)}/{identity(rid)}/original"


@dataclass(frozen=True)
class Source:
    path: Path
    group: str
    signature: Signature
    digest: bytes
    duplicate: bool = False

    @property
    def size(self) -> int:
        return self.signature[2]


@dataclass(frozen=True)
class Review:
    accepted: tuple[Source, ...]
    rejected: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Payload:
    asset: str
    revision: str | None
    size: int
    digest: bytes


@dataclass(frozen=True)
class Batch:
    operation: str
    product: str
    items: tuple[Payload, ...]


@dataclass(frozen=True)
class Revision:
    id: str
    number: int
    name: str
    size: int
    digest: bytes
    note: str
    created: int


@dataclass(frozen=True)
class Asset:
    id: str
    product: str
    role: str
    group: str
    path: Path | None
    name: str
    size: int
    digest: bytes
    current: Revision | None
    archived: bool
    snapshot_of: str | None

    @property
    def kind(self) -> str:
        return FORMATS.get(Path(self.name).suffix.lower(), "Other")

    @property
    def can_open(self) -> bool:
        return Path(self.name).suffix.lower() in OPEN_TYPES


@dataclass(frozen=True)
class Destination:
    folder: Path
    identity: tuple[int, int]
    subfolder: str = ""


@dataclass(frozen=True)
class CopyItem:
    asset: Asset
    relative: str
    state: str
    suggestion: str = ""
    previous: Source | None = None


@dataclass(frozen=True)
class CopyPlan:
    product: str
    destination: Destination
    items: tuple[CopyItem, ...]
    production: bool


@dataclass(frozen=True)
class CopyResult:
    name: str
    state: str
    detail: str = ""
