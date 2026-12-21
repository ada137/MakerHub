"""Portable backup contract. No absolute managed paths or executable settings."""

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from makerhub.domain.models import Library, Theme

VERSION = "0.4.0"
HEAD = "0004_mvp"
MANIFEST_LIMIT = 64 * 1024**2
ENTRY_LIMIT = 250_000
PAYLOAD_LIMIT = 1024**4
RESERVE = 8 * 1024**2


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


@dataclass(frozen=True)
class Restored:
    library: Library
    safety: Path | None
    theme: Theme
