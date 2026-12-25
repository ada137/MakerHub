"""Explicit Windows timing check using an entirely synthetic binary STL."""

from pathlib import Path
from time import perf_counter

from makerhub.domain.catalog import Metadata
from makerhub.services.catalog import Catalog


def test_large_preview(catalog: Catalog, tmp_path: Path) -> None:
    from trimesh.creation import icosphere

    raw = icosphere(subdivisions=7).export(file_type="stl")
    source = tmp_path / "sphere.stl"
    source.write_bytes(raw)
    pid = catalog.create(Metadata("Sample sphere")).id
    asset, = catalog.files.import_files(pid, catalog.files.review([source]).accepted)
    product = catalog.get(pid)
    start = perf_counter()
    first = catalog.cover(product)
    cold = perf_counter()
    second = catalog.cover(product)
    cached = perf_counter()
    view = catalog.files.preview(pid, asset.id)
    end = perf_counter()
    assert first and first == second == view.image
    assert view.faces == 327_680 and source.read_bytes() == raw
    print(f"{view.faces:,} faces. Initial {(cold-start)*1000:.0f} ms, "
          f"cached {(cached-cold)*1000:.0f} ms, interactive data {(end-cached)*1000:.0f} ms.")
