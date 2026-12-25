"""Immutable values shared across catalog commands, queries and Qt workers."""

import unicodedata
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import UUID

STATUSES = ("draft", "active", "retired")
GROUPS = {"technology": "technologies", "collection": "collections", "tag": "tags", "material": "materials"}
FACETS = ("category", *GROUPS, "status", "stock")
SORTS = ("name", "number", "status", "updated_at", "stock", "cost")
PAGE_SIZE = 60
type Choices = tuple[tuple[str, tuple[str, ...]], ...]
type Cursor = tuple[int | str, str]


class CatalogError(Exception):
    """Only messages suitable for direct presentation to the user."""


def key(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip().casefold()


def clean_name(value: str, field: str = "Name") -> str:
    name = value.strip()
    if not key(name) or len(name) > 200 or any(ord(char) < 32 for char in name):
        raise CatalogError(f"{field} must have 1–200 characters on a single line.")
    return name


def unique_names(values: tuple[str, ...]) -> tuple[str, ...]:
    names: dict[str, str] = {}
    for value in values:
        name = clean_name(value, "Each label")
        names.setdefault(key(name), name)
    return tuple(names.values())


@dataclass(frozen=True)
class Metadata:
    name: str
    description: str = ""
    category: str = ""
    technologies: tuple[str, ...] = ()
    collections: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    materials: tuple[str, ...] = ()
    status: str = "draft"
    favorite: bool = False
    source_url: str = ""
    author: str = ""
    license: str = ""
    notes: str = ""

    def validated(self) -> Metadata:
        name = clean_name(self.name)
        if self.status not in STATUSES:
            raise CatalogError("Choose Draft, Active or Retired.")
        if any("\x00" in s for s in (self.description, self.source_url, self.author, self.license, self.notes)):
            raise CatalogError("Remove unsupported null characters.")
        return replace(
            self, name=name, category=clean_name(self.category, "Category") if self.category.strip() else "",
            technologies=unique_names(self.technologies), collections=unique_names(self.collections),
            tags=unique_names(self.tags), materials=unique_names(self.materials),
        )

    def duplicate(self) -> Metadata:
        return replace(self, status="draft", favorite=False)


@dataclass(frozen=True)
class Photo:
    id: str
    product_id: str
    name: str
    size: int
    digest: bytes
    cover: bool = False

    @property
    def relative_path(self) -> str:
        return f"images/{self.product_id}/{self.id}/original"


@dataclass(frozen=True)
class Candidate:
    source: Path
    photo: Photo
    signature: tuple[int, int, int, int]
    duplicate: bool


@dataclass(frozen=True)
class Preview:
    accepted: tuple[Candidate, ...]
    rejected: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Product:
    id: str
    number: int
    metadata: Metadata
    created_at: int
    updated_at: int
    archived_at: int | None
    cover: Photo | None
    stock: int = 0
    threshold: int | None = None
    cost: int | None = None
    currency: str = "CZK"
    digits: int = 2
    has_files: bool = False

    @property
    def low_stock(self) -> bool:
        return self.threshold is not None and self.stock <= self.threshold

    @property
    def display_id(self) -> str:
        return f"MH-{self.number:06d}"

    @property
    def uuid(self) -> str:
        return str(UUID(hex=self.id))


@dataclass(frozen=True)
class View:
    mode: str = "grid"
    sort: str = "name"
    descending: bool = False
    widths: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True)
class Query:
    search: str = ""
    filters: Choices = ()
    favorites: bool = False
    archive: str = "live"


@dataclass(frozen=True)
class Page:
    rows: tuple[Product, ...]
    count: int
    next_cursor: Cursor | None
