"""Read only a small, local, embedded 3MF image in the preview process."""

from io import BytesIO
import re
import stat
from urllib.parse import unquote
from xml.etree import ElementTree
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image

from makerhub.domain.catalog import CatalogError
from makerhub.integrations.images import thumbnail

_RELATION = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"
_PLATE = re.compile(r"metadata/plate_([1-9][0-9]{0,5})(_small)?\.png")
_MAX_PART = 8 * 1024**2
_MAX_TOTAL = 16 * 1024**2


def _safe(name: str) -> bool:
    return ("\\" not in name and ":" not in name and "\0" not in name
            and all(part not in ("", ".", "..") for part in name.split("/")))


def _members(package: ZipFile) -> dict[str, ZipInfo]:
    entries = package.infolist()
    if len(entries) > 4096:
        raise ValueError("Too many parts")
    result: dict[str, ZipInfo] = {}
    for entry in entries:
        name = entry.filename.casefold()
        if (entry.orig_filename != entry.filename or not _safe(name.removesuffix("/"))
                or name in result or stat.S_ISLNK(entry.external_attr >> 16)):
            raise ValueError("Ambiguous part")
        result[name] = entry
    return result


def _read(package: ZipFile, entry: ZipInfo, limit: int) -> bytes:
    if (entry.flag_bits & 1 or entry.compress_type not in (ZIP_STORED, ZIP_DEFLATED)
            or not 0 < entry.file_size <= limit or entry.compress_size > limit + 65536):
        raise ValueError("Invalid part size or compression")
    with package.open(entry) as stream:
        raw = stream.read(limit + 1)
    if len(raw) != entry.file_size:
        raise ValueError("Incomplete part")
    return raw


def _designated(package: ZipFile, members: dict[str, ZipInfo]) -> str:
    if "_rels/.rels" not in members:
        return ""
    xml = _read(package, members["_rels/.rels"], 65536).decode("utf-8-sig")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml or "\0" in xml:
        raise ValueError("Invalid relationship document")
    for link in ElementTree.fromstring(xml):
        if (link.tag.split("}")[-1] == "Relationship" and link.get("Type") == _RELATION
                and link.get("TargetMode", "Internal") == "Internal"):
            name = unquote(link.get("Target", "")).removeprefix("/").casefold()
            if _safe(name) and name.endswith((".png", ".jpg", ".jpeg")):
                return name
    return ""


def embedded(raw: bytes) -> bytes:
    with ZipFile(BytesIO(raw)) as package:
        members = _members(package)
        selected = _designated(package, members)
        plates = sorted((int(m[1]), bool(m[2]), name) for name in members
                        if (m := _PLATE.fullmatch(name)))
        candidates = [selected, "metadata/thumbnail.png", "metadata/thumbnail.jpg",
                      "metadata/thumbnail.jpeg", *(name for _, _, name in plates)]
        remaining = _MAX_TOTAL
        for name in dict.fromkeys(candidates):
            entry = members.get(name)
            if not entry or entry.file_size > min(_MAX_PART, remaining):
                continue
            remaining -= entry.file_size
            try:
                data = _read(package, entry, _MAX_PART)
                with Image.open(BytesIO(data), formats=("PNG", "JPEG")) as img:
                    if img.width * img.height > 16_000_000:
                        continue
                return thumbnail(data)
            except (BadZipFile, ValueError, OSError, CatalogError, Image.DecompressionBombError):
                continue
    raise ValueError("No embedded image")
