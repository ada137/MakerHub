"""Read verified current attachments and keep a disposable, never-overwritten image cache."""

import hashlib
from io import BytesIO
import os
from pathlib import Path

from makerhub.domain.assets import Asset, Meter
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError
from makerhub.domain.previews import CACHE_VERSION, EDGE, MAX_IMAGE, byte_limit
from makerhub.integrations.images import valid_cache
from makerhub.integrations.windows import hold_input, regular_file
from makerhub.storage.asset_files import AssetFiles
from makerhub.storage.files import inside
from makerhub.storage.transfers import CHUNK, signature

_CACHE_BYTES = 256 * 1024**2


def _key(asset: Asset) -> str:
    version = "v2" if asset.kind == "SVG" else CACHE_VERSION
    return f"{asset.digest.hex()}-{asset.kind.lower()}-{version}-{EDGE}.png"


class PreviewFiles:
    def __init__(self, depot: AssetFiles) -> None:
        self.depot = depot
        self.remaining: int | None = None

    def read(self, asset: Asset, meter: Meter) -> bytes:
        if not 0 < asset.size <= byte_limit(asset.kind):
            raise CatalogError("Empty file or preview size limit exceeded.")
        with self.depot.location(asset) as path, hold_input(path) as info:
            if info.st_size != asset.size:
                raise CatalogError("File size changed. Check the file before previewing it.")
            with path.open("rb") as source, BytesIO() as data:
                digest = hashlib.sha256()
                while data.tell() < asset.size:
                    block = source.read(min(CHUNK, asset.size - data.tell()))
                    if not block:
                        raise CatalogError("Incomplete file.")
                    data.write(block)
                    digest.update(block)
                    meter.tick(len(block))
                if (source.read(1) or signature(path.lstat()) != signature(info)
                        or digest.digest() != asset.digest):
                    raise CatalogError("File changed. Check the file before previewing it.")
                return data.getvalue()

    def cached(self, asset: Asset) -> bytes | None:
        try:
            with inside(self.depot.root, "cache", "models") as folder:
                path = folder / _key(asset)
                if regular_file(path):
                    with hold_input(path) as info:
                        if 0 < info.st_size <= MAX_IMAGE:
                            image = path.read_bytes()
                            if valid_cache(image):
                                return image
        except (LibraryError, OSError, ValueError):
            pass
        return None

    def _budget(self, folder: Path) -> int:
        if self.remaining is None:
            available = _CACHE_BYTES
            with os.scandir(folder) as entries:
                for entry in entries:
                    available -= entry.stat(follow_symlinks=False).st_size
                    if available <= 0:
                        break
            self.remaining = available
        return self.remaining

    def save(self, asset: Asset, image: bytes) -> None:
        try:
            with inside(self.depot.root, "cache", "models", create=True) as folder:
                remaining = self._budget(folder)
                if len(image) <= remaining:
                    with (folder / _key(asset)).open("xb") as target:
                        self.remaining = remaining - len(image)
                        target.write(image)
        except (LibraryError, OSError, ValueError):
            # A full, invalid or read-only cache must not prevent an in-memory preview.
            pass
