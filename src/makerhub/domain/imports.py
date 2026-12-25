"""Pure, immutable proposals shared by the wizard and the serialized import service."""

from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
import re
from uuid import uuid4

from makerhub.domain.assets import MODES, ROLES, Review, Source
from makerhub.domain.catalog import CatalogError, Metadata, Product, key

GROUPING = {"files": "One product per file", "folder": "One product per folder",
            "children": "One product per immediate subfolder", "existing": "Add to an existing product"}
PHOTOS = {".jpg", ".jpeg", ".png", ".webp"}
_SOURCE = {".stl", ".obj", ".3mf", ".step", ".stp", ".chitubox", ".lbrn2", ".svg", ".ai", ".cdr", ".dxf"}
_MACHINE = {".ctb", ".gcode", ".gco", ".nc"}
_DOC = {".pdf", ".txt", ".md"}
RESERVE = 1024**2


@dataclass(frozen=True)
class Cleanup:
    separators: bool = True
    numbers: bool = True
    camel: bool = False
    capitalize: bool = False

    def apply(self, original: str, *, file: bool) -> str:
        value = Path(original).stem if file else original
        if self.numbers:
            # Numbered lists. Keep dimension prefixes such as 3_mm and 4x6.
            value = re.sub(r"^\d+[_ ]+(?![_ ]|(?:mm|cm|inch|in|x)(?:$|[\W_]))(?=\S)", "", value, count=1, flags=re.I)
        if self.camel:
            value = "".join(
                (" " if i and c.isupper() and (value[i-1].islower() or
                 (value[i-1].isupper() and value[i+1:i+2].islower())) else "") + c
                for i, c in enumerate(value)
            )
        if self.separators:
            value = re.sub(r"[_+]+", " ", value)
        value = " ".join(value.split()) or original
        if self.capitalize:
            value = value[:1].upper() + value[1:]
        return value


def role(path: Path) -> str:
    ext = path.suffix.casefold()
    if ext in _SOURCE:
        return "source"
    if ext in _MACHINE:
        return "production_ready"
    return "documentation" if ext in _DOC else "other"


def suggest(paths: tuple[Path, ...]) -> tuple[str, tuple[str, ...]]:
    """Suggest broad technologies and editable categories. File types are only clues."""
    extensions = {p.suffix.casefold() for p in paths}
    clues = set(re.findall(r"[a-z0-9]+", " ".join(" ".join((*p.parts[-4:-1], p.stem))
                                                 for p in paths).casefold()))
    resin = bool(extensions & {".ctb", ".chitubox"} or clues & {"sla", "resin", "msla"})
    filament = bool(clues & {"fdm", "fff", "bambu", "bambulab"})
    if ".3mf" in extensions and not resin:
        filament = True
    categories, tech = [], []
    if resin or filament or extensions & {".stl", ".obj", ".3mf", ".gcode", ".gco"}:
        tech.append("3D printing")
        categories.append("3D print · SLA" if resin and not filament else
                          "3D print · FDM" if filament and not resin else "3D printing")
    if extensions & {".lbrn2", ".svg", ".dxf", ".cdr", ".ai"} or "laser" in clues:
        categories.append("Laser")
        tech.append("Laser engraving" if clues & {"engrave", "engraving"} else "Laser cutting")
    if ".nc" in extensions or "cnc" in clues:
        categories.append("CNC")
        tech.append("CNC")
    return (categories[0] if len(categories) == 1 else ""), tuple(tech)


@dataclass(frozen=True)
class Target:
    id: str
    label: str

    @classmethod
    def from_product(cls, product: Product) -> "Target":
        if product.archived_at is not None:
            raise CatalogError("Choose an active product.")
        return cls(product.id, f"{product.display_id}  ·  {product.metadata.name}")


@dataclass(frozen=True)
class Entry:
    source: Source
    role: str
    photo: bool = False
    action: str = "add"  # add, skip or explicitly approved duplicate
    match: str = ""
    problem: str = ""

    @property
    def relative(self) -> str:
        return "/".join(filter(None, (self.source.group, self.source.path.name)))

    @property
    def image(self) -> bool:
        return self.source.path.suffix.casefold() in PHOTOS


@dataclass(frozen=True)
class Proposal:
    original: str
    metadata: Metadata
    items: tuple[Entry, ...]
    target: Target | None = None
    mode: str = "managed"
    token: str = field(default_factory=lambda: uuid4().hex)
    same_name: str = ""

    @property
    def active(self) -> tuple[Entry, ...]:
        return tuple(i for i in self.items if i.action != "skip")

    @property
    def name(self) -> str:
        return self.target.label if self.target else self.metadata.name

    @property
    def required(self) -> int:
        return sum(i.source.size * (int(self.mode == "managed") + int(i.photo)) for i in self.active)

    def validate(self) -> None:
        if not self.target:
            self.metadata.validated()
        if self.mode not in MODES or any(
            i.role not in ROLES or i.action not in ("add", "skip", "allow") or (i.photo and not i.image)
            for i in self.items
        ):
            raise CatalogError("Check file roles, gallery choices and storage mode.")


@dataclass(frozen=True)
class Plan:
    groups: tuple[Proposal, ...]
    skipped: tuple[tuple[str, str], ...] = ()
    keep_names: bool = False

    @property
    def active(self) -> tuple[Proposal, ...]:
        return tuple(p for p in self.groups if p.active)

    @property
    def required(self) -> int:
        return sum(g.required for g in self.groups) + (RESERVE if self.active else 0)

    @property
    def unresolved(self) -> int:
        return sum(i.action == "add" and bool(i.match) for p in self.groups for i in p.items)

    def validate(self) -> None:
        if not self.active:
            raise CatalogError("Include at least one file.")
        ids = [g.target.id for g in self.active if g.target]
        if len(set(ids)) != len(ids):
            raise CatalogError("Combine attachments for each existing product.")
        for group in self.active:
            group.validate()
        if self.unresolved:
            raise CatalogError("Choose what to do with matching files before importing.")
        if not self.keep_names and any(g.same_name for g in self.active):
            raise CatalogError("Rename matching products or confirm separate IDs.")


def propose(review: Review, mode: str, cleanup: Cleanup, target: Target | None = None) -> Plan:
    if mode not in GROUPING or (mode == "existing") != bool(target):
        raise CatalogError("Choose a grouping mode and an eligible target.")
    skipped = list(review.rejected)
    batches: dict[Path | None, list[Entry]] = {}
    seen: set[Path] = set()
    for source in review.accepted:
        path = source.path
        if path in seen:
            skipped.append((str(path), "Repeated selection"))
            continue
        seen.add(path)
        depth = len(Path(source.group).parts)
        group: Path | None
        if mode == "files":
            group = path
        elif mode == "existing":
            group = None
        else:
            level = 1 if mode == "folder" else 2
            if depth < level:
                skipped.append((str(path), "Root file outside child folders" if depth else "Choose a folder"))
                continue
            group = path.parents[depth - level]
        batches.setdefault(group, []).append(Entry(source, role(path)))
    proposals = []
    for group, items in batches.items():
        name = cleanup.apply(group.name, file=mode == "files") if group else target.label
        category, tech = suggest(tuple(i.source.path for i in items))
        proposals.append(Proposal(str(group or target.label), Metadata(name, category=category, technologies=tech),
                                  tuple(items), target))
    return Plan(tuple(proposals), tuple(skipped))


def annotate(plan: Plan, names: dict[str, str], hashes: dict[bytes, str]) -> Plan:
    counts = Counter(key(g.metadata.name) for g in plan.active if not g.target)
    previous: dict[bytes, str] = {}
    groups = []
    for g in plan.groups:
        items = []
        for item in g.items:
            digest = item.source.digest
            flags = [hashes.get(digest, ""), f"Batch · {previous[digest]}" if digest in previous else ""]
            items.append(replace(item, match=" · ".join(filter(None, flags))))
            if item.action != "skip":
                previous.setdefault(digest, item.relative)
        k = key(g.metadata.name)
        collisions = [names.get(k, ""), "In this batch" if counts[k] > 1 else ""]
        message = "" if g.target or not g.active else " · ".join(filter(None, collisions))
        groups.append(replace(g, items=tuple(items), same_name=message))
    return replace(plan, groups=tuple(groups))


def combine(groups: tuple[Proposal, ...]) -> Proposal:
    if not groups or any(g.target for g in groups):
        raise CatalogError("Only proposed new products can be merged.")
    if len({g.mode for g in groups}) > 1:
        raise CatalogError("Choose the same storage mode before merging.")
    first = groups[0]
    return replace(first, items=tuple(i for g in groups for i in g.items), token=uuid4().hex)


@dataclass(frozen=True)
class Outcome:
    group: Proposal
    state: str
    message: str
    product: Product | None = None
    failed_file: Path | None = None


@dataclass(frozen=True)
class Report:
    results: tuple[Outcome, ...]

    @property
    def unfinished(self) -> tuple[Proposal, ...]:
        return tuple(r.group for r in self.results if r.state in ("Failed", "Cancelled", "Pending"))


def attach(plan: Plan, index: int, selected: set[int], target: Target) -> Plan:
    """Route just the selected files. Do not copy metadata between catalog records."""
    source = plan.groups[index]
    moved = tuple(replace(i, action="allow" if i.match else "add")
                  for n, i in enumerate(source.items) if n in selected)
    remaining = tuple(i for n, i in enumerate(source.items) if n not in selected)
    if not moved:
        raise CatalogError("Select files to attach.")
    groups = []
    found = False
    for g in plan.groups:
        if g.target and g.target.id == target.id:
            if g.mode != source.mode:
                raise CatalogError("Choose the same storage mode for this target.")
            groups.append(replace(g, items=(remaining if g is source else g.items) + moved))
            found = True
        elif g is not source or remaining:
            groups.append(replace(g, items=remaining) if g is source else g)
    if not found:
        groups.append(Proposal(target.label, Metadata(target.label), moved, target, source.mode))
    return replace(plan, groups=tuple(groups))
