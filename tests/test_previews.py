from dataclasses import replace
from io import BytesIO
from pathlib import Path
import struct
import subprocess
import sys
from zipfile import ZIP_DEFLATED, ZipFile
from time import monotonic

import pytest
from PIL import Image

from makerhub.domain.assets import Asset, Cancelled, Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.previews import MAX_FACES, byte_limit
from makerhub.integrations import preview_process
from makerhub.services.catalog import Catalog
from makerhub.services import previews
from makerhub.storage.libraries import LibraryStore

OBJ = b"mtllib http://invalid.invalid/material.mtl\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
ASCII = (b"solid demo\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\n"
         b"vertex 0 1 0\nendloop\nendfacet\nendsolid demo\n")
BINARY = struct.pack("<80sI12fH", b"triangle", 1, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0)
_REL = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/thumbnail"


def _png(color: str, fmt: str = "PNG") -> bytes:
    stream = BytesIO()
    Image.new("RGB", (50, 42), color).save(stream, fmt)
    return stream.getvalue()


def _package(parts: dict[str, bytes], target: str = "") -> bytes:
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as package:
        if target:
            package.writestr("_rels/.rels",
                             f'<Relationships><Relationship Target="{target}" Type="{_REL}"/></Relationships>')
        for name, value in parts.items():
            package.writestr(name, value)
    return stream.getvalue()


def _add(catalog: Catalog, pid: str, path: Path, raw: bytes, mode: str = "managed") -> Asset:
    path.write_bytes(raw)
    sources = catalog.files.review([path]).accepted
    return catalog.files.import_files(pid, sources, mode=mode)[0]


def _color(data: bytes | None) -> tuple[int, ...]:
    assert data
    with Image.open(BytesIO(data)) as img:
        return img.convert("RGB").getpixel((2, 2))


@pytest.mark.parametrize(("kind", "raw"), [("OBJ", OBJ), ("STL", BINARY), ("STL", ASCII)])
def test_formats_depth_image_and_geometry(kind: str, raw: bytes) -> None:
    result = preview_process.process(raw, kind, True, Meter())
    assert result.faces == 1
    assert max(map(abs, struct.unpack("<18f", result.vertices))) <= 1
    with Image.open(BytesIO(result.image)) as img:
        assert img.size == (512, 512)
        assert img.getchannel("A").getextrema() == (0, 255)
        assert img.getbbox()[2] - img.getbbox()[0] > 100


def test_mesh_cache_revisions_and_changed_link(tmp_path: Path, catalog: Catalog,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    pid = catalog.create(Metadata("Link")).id
    source = tmp_path / "linked.obj"
    link = _add(catalog, pid, source, OBJ, "link")
    row = catalog.browse().rows[0]
    image = catalog.cover(row)
    assert image and not row.cover
    folder = tmp_path / "Catalog" / "cache" / "models"
    cached, = folder.glob(f"{link.digest.hex()}-obj-v*-512.png")
    assert cached.read_bytes() == image
    with monkeypatch.context() as patch:
        patch.setattr(catalog.files.previews, "render", lambda *a: pytest.fail("Cache not used"))
        assert catalog.cover(row) == image
        source.write_bytes(OBJ.replace(b"1", b"2"))
        assert catalog.cover(row) is None
        with pytest.raises(CatalogError, match="changed"):
            catalog.files.preview(pid, link.id)
        source.unlink()
        assert catalog.cover(row) is None

    managed = _add(catalog, pid, tmp_path / "original.obj", OBJ)
    cached.write_bytes(b"bad")
    assert catalog.cover(row) == image
    assert cached.read_bytes() == b"bad"
    new = tmp_path / "new.stl"
    new.write_bytes(BINARY.replace(struct.pack("<f", 1.0), struct.pack("<f", 2.0), 2))
    catalog.files.import_files(pid, catalog.files.review([new]).accepted, revision_of=managed.id)
    assert catalog.cover(row) != image
    catalog.files.select(pid, managed.id, managed.current.id)
    assert catalog.cover(row) == image and new.is_file()
    catalog.files.classify(pid, managed.id, managed.role, archived=True)
    assert catalog.cover(catalog.get(pid)) is None


def test_photo_then_embedded_then_mesh(tmp_path: Path, catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Plate")).id
    mesh = _add(catalog, pid, tmp_path / "model.stl", ASCII)
    data = _package({"Metadata/plate_1.png": _png("red"), "Metadata/plate_3.png": _png("blue")},
                    "/Metadata/plate_3.png")
    asset = _add(catalog, pid, tmp_path / "Bambu.3MF", data)
    assert _color(catalog.cover(catalog.get(pid))) == (0, 0, 255)
    assert not catalog.files.preview(pid, asset.id).vertices
    pictures = [tmp_path / "1.png", tmp_path / "2.png"]
    for path, color in zip(pictures, ["yellow", "lime"], strict=True):
        path.write_bytes(_png(color))
    gallery = catalog.gallery
    a, b = gallery.import_photos(pid, gallery.inspect(pid, pictures).accepted)
    gallery.change(pid, b.id, "cover")
    assert _color(catalog.cover(catalog.get(pid))) == (0, 255, 0)
    gallery.change(pid, b.id, "remove")
    assert _color(catalog.cover(catalog.get(pid))) == (255, 255, 0)
    gallery.change(pid, a.id, "remove")
    assert _color(catalog.cover(catalog.get(pid))) == (0, 0, 255)
    catalog.files.classify(pid, asset.id, asset.role, archived=True)
    assert catalog.cover(catalog.get(pid)) == catalog.files.preview(pid, mesh.id).image
    assert (tmp_path / "Bambu.3MF").read_bytes() == data


def test_first_valid_plate_and_jpeg_relationship() -> None:
    data = _package({"Metadata/plate_10.png": _png("red"), "Metadata/plate_2.png": _png("blue"),
                     "Metadata/plate_1.png": b"invalid"}, "https://example.invalid/a.png")
    assert _color(preview_process.process(data, "3MF", False, Meter()).image) == (0, 0, 255)
    data = _package({"Other/cover art.jpg": _png("red", "JPEG")}, "/Other/cover%20art.jpg")
    assert _color(preview_process.process(data, "3MF", False, Meter()).image)[0] >= 250


@pytest.mark.parametrize("data", [
    b"bad", _package({"../out": b"", "Metadata/plate_1.png": _png("red")}),
    _package({"Metadata/plate_1.png": b"0" * (8 * 1024**2 + 1)}),
    _package({"Metadata/plate_1.png": _png("red"), "metadata/PLATE_1.png": _png("blue")}),
    _package({"_rels/.rels": b'<!DOCTYPE x><x/>', "Metadata/plate_1.png": _png("red")}),
    _package({"3D/3dmodel.model": b"no image"}),
])
def test_bad_packages_have_no_preview(data: bytes) -> None:
    with pytest.raises(CatalogError, match="embedded"):
        preview_process.process(data, "3MF", False, Meter())


@pytest.mark.parametrize(("kind", "data"), [
    ("STL", BINARY[:-1]), ("OBJ", OBJ.replace(b"1 0 0", b"nan 0 0")),
    ("OBJ", OBJ.replace(b"1 2 3", b"1 2 8")), ("OBJ", b"invalid"),
    ("OBJ", OBJ.replace(b"1 2 3", b"1 1 1")),
])
def test_invalid_mesh(kind: str, data: bytes) -> None:
    with pytest.raises(CatalogError):
        preview_process.process(data, kind, True, Meter())


def test_limits_unsupported_and_cancel(tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch) -> None:
    pid = catalog.create(Metadata("Large")).id
    asset = _add(catalog, pid, tmp_path / "test.step", b"unsupported")
    assert not catalog.cover(catalog.get(pid))
    with pytest.raises(CatalogError, match="No preview"):
        catalog.files.preview(pid, asset.id)
    with pytest.raises(CatalogError, match="64 MiB"):
        catalog.files.previews.load(replace(asset, name="x.obj", size=byte_limit("OBJ") + 1))
    with pytest.raises(Cancelled):
        preview_process.process(OBJ, "OBJ", True, Meter(lambda *_: False))
    with pytest.raises(CatalogError, match="response"):
        preview_process._result(b"\0" * 10, True)
    too_many = struct.pack("<80sI", b"test", MAX_FACES + 1) + bytes(50 * (MAX_FACES + 1))
    with pytest.raises(CatalogError, match="500,000"):
        preview_process.process(too_many, "STL", True, Meter())
    monkeypatch.setattr(preview_process, "TIMEOUT", 0.001)
    with pytest.raises(CatalogError, match="timed out"):
        preview_process.process(OBJ, "OBJ", True, Meter())


def test_cancel_live_worker_and_automatic_deadline(
    tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pid = catalog.create(Metadata("Interruptible")).id
    asset = _add(catalog, pid, tmp_path / "test.obj", OBJ)
    ticks = []

    def cancel(*args: int) -> bool:
        ticks.append(monotonic())
        return len(ticks) < 2

    with pytest.raises(Cancelled):
        preview_process.process(OBJ, "OBJ", True, Meter(cancel))
    assert len(ticks) == 2
    monkeypatch.setattr(previews, "AUTO_SECONDS", 0.0)
    assert catalog.cover(catalog.get(pid)) is None
    assert catalog.files.preview(pid, asset.id).faces == 1


def test_reopen_after_cache_loss(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Models")
    root = session.library.location.root
    try:
        catalog = session.catalog
        pid = catalog.create(Metadata("Rebuild")).id
        _add(catalog, pid, tmp_path / "gear.stl", BINARY)
        first = catalog.cover(catalog.get(pid))
        assert first
    finally:
        session.close()
    with pytest.raises(CatalogError, match="closed"):
        catalog.files.preview(pid, "missing")
    cache, = (root / "cache" / "models").glob("*.png")
    cache.unlink()
    reopened = store.acquire(root)
    try:
        row = reopened.catalog.get(pid)
        assert not row.cover and reopened.catalog.cover(row) == first
        assert cache.read_bytes() == first
    finally:
        reopened.close()


def test_bambu_cover_relationship_and_missing_designated_plate() -> None:
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>'
           f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
           f'<!-- Project image --><Relationship Target="/Auxiliaries/.thumbnails/cover.png" '
           f'Id="rel-2" Type="{_REL}"/></Relationships>')
    parts = {"_rels/.rels": xml.encode(), "Metadata/plate_1.png": _png("red"),
             "Auxiliaries/.thumbnails/cover.png": _png("blue")}
    assert _color(preview_process.process(_package(parts), "3MF", False, Meter()).image) == (0, 0, 255)
    del parts["Auxiliaries/.thumbnails/cover.png"]
    assert _color(preview_process.process(_package(parts), "3MF", False, Meter()).image) == (255, 0, 0)


def test_no_viewer_startup_imports() -> None:
    script = ("import sys, makerhub.app; "
              "assert not {'numpy','trimesh','PySide6.QtOpenGLWidgets'} & set(sys.modules)")
    subprocess.run([sys.executable, "-I", "-c", script], check=True, timeout=15)
