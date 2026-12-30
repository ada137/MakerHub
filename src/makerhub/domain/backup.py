"""Portable backup contract. No absolute managed paths or executable settings."""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import Library, Theme
from makerhub.domain.schedules import Copy

VERSION = "0.10.0"
MVP = "0004_mvp"
PRODUCTION = "0005_production"
SALES = "0006_sales"
HEAD = "0007_job_progress"
SUPPORTED = (MVP, PRODUCTION, SALES, HEAD)
MANIFEST_LIMIT = 64 * 1024**2
ENTRY_LIMIT = 250_000
PAYLOAD_LIMIT = 1024**4
RESERVE = 8 * 1024**2


class InsufficientSpace(CatalogError):
    """The preflight space check failed before publication."""


@dataclass(frozen=True, order=True)
class Member:
    name: str
    size: int
    digest: str


@dataclass(frozen=True)
class Contents:
    counts: tuple[tuple[str, int], ...]
    files: tuple[Member, ...]
    links: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Summary:
    library: Library
    contents: Contents
    required: int


@dataclass(frozen=True)
class Package:
    library_id: UUID
    backup_id: str
    kind: str
    created: str
    theme: Theme
    contents: Contents
    required: int
    fingerprint: str
    database: Member
    marker: Member
    revision: str = HEAD

    @property
    def restore_space(self) -> int:
        """Reserve room for migration working tables and journal on the target volume."""
        return self.required + (3 * self.database.size if self.revision != HEAD else 0)


@dataclass(frozen=True)
class RestorePlan:
    path: Path
    package: Package
    current: Summary | None
    target: Path
    safety: Path | None
    parent_identity: tuple[int, int]
    safety_identity: tuple[int, int] | None


@dataclass(frozen=True)
class Receipt:
    path: Path
    created: str
    recorded: bool
    automatic: Copy | None = None


@dataclass(frozen=True)
class Restored:
    library: Library
    safety: Path | None
    theme: Theme
