"""Select an automatic image without changing the product's photo selection."""

from collections.abc import Callable
from time import monotonic
from typing import Protocol

from makerhub.domain.assets import Asset, Cancelled, Meter, Update
from makerhub.domain.catalog import CatalogError
from makerhub.domain.models import LibraryError
from makerhub.domain.previews import MESHES, SUPPORTED, Rendered, byte_limit


AUTO_SECONDS = 20.0


class PreviewStore(Protocol):
    def read(self, asset: Asset, meter: Meter) -> bytes: ...
    def cached(self, asset: Asset) -> bytes | None: ...
    def save(self, asset: Asset, image: bytes) -> None: ...


class Previews:
    def __init__(self, store: PreviewStore, render: Callable[[bytes, str, bool, Meter], Rendered]) -> None:
        self.store, self.render = store, render

    def load(self, asset: Asset, update: Update | None = None, *, interactive: bool = True) -> Rendered:
        if asset.archived or asset.kind not in SUPPORTED:
            raise CatalogError("No preview for this file. Choose an active STL, OBJ, 3MF or SVG.")
        limit = byte_limit(asset.kind)
        if not 0 < asset.size <= limit:
            raise CatalogError(f"Preview needs a nonempty file up to {limit // 1024**2} MiB.")
        meter = Meter(update, 1, asset.size)
        meter.tick()
        try:
            # Even cache hits must match the current bytes, including external links.
            raw = self.store.read(asset, meter)
            view = interactive and asset.kind in MESHES
            if not view and (image := self.store.cached(asset)):
                return Rendered(image)
            result = self.render(raw, asset.kind, view, meter)
            meter.tick()
            self.store.save(asset, result.image)
            return result
        except (OSError, ValueError, LibraryError) as exc:
            raise CatalogError("File or preview worker unavailable. Check the file and try again.") from exc

    def automatic(self, assets: tuple[Asset, ...], update: Update | None) -> bytes | None:
        deadline = monotonic() + AUTO_SECONDS

        def available(done: int, count: int, processed: int, size: int) -> bool:
            return monotonic() < deadline and (update is None or update(done, count, processed, size))

        active = [a for a in assets if not a.archived and a.kind in SUPPORTED]
        for asset in sorted(active, key=lambda a: (a.kind != "3MF", a.kind == "SVG")):
            try:
                return self.load(asset, available, interactive=False).image
            except Cancelled:
                if monotonic() >= deadline:
                    return None
                raise
            except CatalogError:
                continue
        return None
