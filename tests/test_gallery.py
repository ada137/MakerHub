import _winapi
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image, features
from sqlalchemy.exc import IntegrityError

from makerhub.domain.catalog import CatalogError, Metadata, Photo
from makerhub.domain.models import LibraryError, Problem
from makerhub.integrations import windows
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.image_files import ImageFiles
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.photos import PhotoRecords


def sample(path: Path, color: str = "teal", kind: str = "PNG") -> Path:
    Image.new("RGB", (800, 600), color).save(path, format=kind)
    return path


def test_removable_source_policy_does_not_change_library_policy(
    tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = catalog.create(Metadata("Item")).id
    path = sample(tmp_path / "photo.jpg", kind="JPEG")
    original = path.read_bytes()
    monkeypatch.setattr(windows, "_drive_type", lambda root: 2)
    with pytest.raises(LibraryError), windows.LocalFolders(()).guard(tmp_path):
        pytest.fail("A removable library root was allowed")
    items = catalog.gallery.inspect(pid, [path]).accepted
    photo, = catalog.gallery.import_photos(pid, items)
    assert (tmp_path / "Catalog" / photo.relative_path).read_bytes() == original == path.read_bytes()
    monkeypatch.setattr(windows, "_drive_type", lambda root: 4)
    assert not catalog.gallery.inspect(pid, [path]).accepted


def test_photo_types_validation_and_orientation(tmp_path: Path, catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Item")).id
    assert features.check("webp")
    files = [sample(tmp_path / f"photo-{fmt}.bin", kind=fmt) for fmt in ("PNG", "WEBP")]
    jpeg = tmp_path / "turned.jpg"
    exif = Image.Exif()
    exif[274] = 6
    Image.new("RGB", (800, 600), "navy").save(jpeg, exif=exif)
    invalid = tmp_path / "broken.jpg"
    invalid.write_bytes(b"not an image")
    truncated = tmp_path / "truncated.png"
    truncated.write_bytes(files[0].read_bytes()[:42])
    large = tmp_path / "oversize.png"
    with large.open("wb") as stream:
        stream.truncate(50 * 1024 * 1024 + 1)
    animated = tmp_path / "animated.png"
    Image.new("RGB", (10, 10), "red").save(
        animated, save_all=True, append_images=[Image.new("RGB", (10, 10), "white")]
    )
    preview = catalog.gallery.inspect(pid, [jpeg, *files, invalid, truncated, large, animated])
    assert len(preview.accepted) == 3 and len(preview.rejected) == 4
    photos = catalog.gallery.import_photos(pid, preview.accepted)
    thumb = catalog.gallery.preview(photos[0])
    assert thumb
    with Image.open(BytesIO(thumb)) as image:
        assert image.size == (384, 512)
    assert len(list((tmp_path / "Catalog" / "cache" / "photos").glob("*.png"))) == 1


def test_pixel_limit(tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch) -> None:
    from makerhub.integrations import images

    assert images.MAX_PIXELS == 40_000_000
    monkeypatch.setattr(images, "MAX_PIXELS", 100)
    pid = catalog.create(Metadata("Small")).id
    preview = catalog.gallery.inspect(pid, [sample(tmp_path / "too-big.png")])
    assert not preview.accepted and "megapixels" in preview.rejected[0][1]


def test_cover_reorder_remove_and_duplicate(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Gallery")
    root = session.library.location.root
    try:
        catalog = session.catalog
        pid = catalog.create(Metadata("Original")).id
        gallery = catalog.gallery
        paths = [sample(tmp_path / f"{c}.png", c) for c in ("red", "green", "blue")]
        before = [p.read_bytes() for p in paths]
        preview = gallery.inspect(pid, [*paths, paths[0]])
        assert preview.accepted[-1].duplicate
        a, b, c = gallery.import_photos(pid, preview.accepted[:3])
        assert gallery.inspect(pid, paths).accepted[0].duplicate
        assert catalog.get(pid).cover == a
        gallery.change(pid, c.id, "cover")
        assert [p.id for p in gallery.change(pid, a.id, "later")] == [b.id, a.id, c.id]
        assert catalog.browse().rows[0].cover.id == c.id
        assert catalog.duplicate(pid).cover is None
        with transaction(root / DATABASE, write=True) as db, pytest.raises(IntegrityError):
            db.exec_driver_sql("UPDATE product_image SET is_cover=1 WHERE id=?", (a.id,))
        gallery.change(pid, c.id, "remove")
        assert catalog.get(pid).cover == b
        assert [p.read_bytes() for p in paths] == before
        assert [(root / p.relative_path).read_bytes() for p in (a, b, c)] == before
        assert gallery.preview(b)
        for cache_file in (root / "cache" / "photos").glob("*.png"):
            cache_file.unlink()
        assert gallery.preview(b)
        with pytest.raises(CatalogError):
            gallery.change(catalog.duplicate(pid).id, a.id, "remove")
    finally:
        session.close()
    session = store.acquire(root)
    assert session.catalog.gallery.photos(pid) == (b, a)
    session.close()


def test_changed_source_and_cancelled_import(tmp_path: Path, catalog: Catalog) -> None:
    gallery = catalog.gallery
    pid = catalog.create(Metadata("Batch")).id
    files = [sample(tmp_path / f"{i}.png") for i in range(2)]
    preview = gallery.inspect(pid, files)
    sample(files[1], "yellow")
    with pytest.raises(CatalogError, match="source changed"):
        gallery.import_photos(pid, preview.accepted)
    assert not gallery.photos(pid)
    preview = gallery.inspect(pid, files)
    with pytest.raises(CatalogError, match="cancelled"):
        gallery.import_photos(pid, preview.accepted, lambda done, total: done < total - 1)
    assert not gallery.photos(pid)
    assert not list((tmp_path / "Catalog" / "images").rglob("original"))
    assert not (tmp_path / "Catalog" / "image-import.pending").exists()
    assert not list((tmp_path / "Catalog" / "staging").iterdir())


@pytest.mark.parametrize("committed", [True, False])
def test_interrupted_import(tmp_path: Path, store: LibraryStore, committed: bool,
                            monkeypatch: pytest.MonkeyPatch) -> None:
    class Crash(BaseException):
        pass

    original = PhotoRecords.commit

    def stop(self: PhotoRecords, op: str, pid: str, photos: tuple[Photo, ...]) -> None:
        if committed:
            original(self, op, pid, photos)
        raise Crash

    session = store.acquire(tmp_path, name="Workshop")
    root = session.library.location.root
    source = sample(tmp_path / "sample.png")
    pid = session.catalog.create(Metadata("test")).id
    preview = session.catalog.gallery.inspect(pid, [source])
    with monkeypatch.context() as patch:
        patch.setattr(PhotoRecords, "commit", stop)
        with pytest.raises(Crash):
            session.catalog.gallery.import_photos(pid, preview.accepted)
    session.close()
    assert (root / "image-import.pending").is_file()
    session = store.acquire(root)
    try:
        assert not (root / "image-import.pending").exists()
        assert bool(session.catalog.gallery.photos(pid)) == committed
        assert (root / preview.accepted[0].photo.relative_path).exists() == committed
        retained = list((root / "staging").glob("*/*"))
        if committed:
            assert not retained
        else:
            assert len(retained) == 1 and retained[0].read_bytes() == source.read_bytes()
        assert source.exists()
    finally:
        session.close()


def test_invalid_recovery_record_preserves_evidence(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Interrupted")
    root = session.library.location.root
    session.close()
    marker = root / "image-import.pending"
    marker.write_text('{"operation":"../other","version":1}')
    with pytest.raises(LibraryError) as error:
        store.acquire(root)
    assert error.value.problem == Problem.RECOVERY and marker.is_file()


def test_cache_junction_is_never_followed(tmp_path: Path, catalog: Catalog) -> None:
    pid = catalog.create(Metadata("test")).id
    gallery = catalog.gallery
    source = sample(tmp_path / "photo.png")
    photo, = gallery.import_photos(pid, gallery.inspect(pid, [source]).accepted)
    target = tmp_path / "outside"
    target.mkdir()
    cache = tmp_path / "Catalog" / "cache"
    _winapi.CreateJunction(str(target), str(cache))
    try:
        assert gallery.preview(photo) is None
        assert not list(target.iterdir())
    finally:
        cache.rmdir()
    assert gallery.preview(photo)


def test_missing_original_or_invalid_cache(tmp_path: Path, catalog: Catalog) -> None:
    pid = catalog.create(Metadata("test")).id
    gallery = catalog.gallery
    source = sample(tmp_path / "source.png")
    photo, = gallery.import_photos(pid, gallery.inspect(pid, [source]).accepted)
    thumb = gallery.preview(photo)
    assert thumb
    root = tmp_path / "Catalog"
    cache, = (root / "cache" / "photos").glob("*.png")
    cache.write_bytes(b"bad")
    assert gallery.preview(photo) == thumb
    (root / photo.relative_path).rename(tmp_path / "missing")
    assert gallery.preview(photo) is None and source.exists()


def test_cache_budget_and_repeated_confirmation(tmp_path: Path, catalog: Catalog,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("makerhub.storage.image_files._CACHE_LIMIT", 1)
    pid = catalog.create(Metadata("Item")).id
    gallery = catalog.gallery
    picked = gallery.inspect(pid, [sample(tmp_path / "source.png")]).accepted
    catalog.archive(pid, True)
    with pytest.raises(CatalogError, match="current product"):
        gallery.import_photos(pid, picked)
    catalog.archive(pid, False)
    photo, = gallery.import_photos(pid, picked)
    assert gallery.preview(photo)
    root = tmp_path / "Catalog"
    assert not list((root / "cache" / "photos").iterdir())
    with pytest.raises(CatalogError, match="already been imported"):
        gallery.import_photos(pid, picked)
    assert gallery.photos(pid) == (photo,)
    assert not (root / "image-import.pending").exists()


def test_committed_import_with_lost_acknowledgement(tmp_path: Path, store: LibraryStore,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    session = store.acquire(tmp_path, name="Interrupted")
    root = session.library.location.root
    gallery = session.catalog.gallery
    pid = session.catalog.create(Metadata("test")).id
    source = sample(tmp_path / "test.png")
    original = PhotoRecords.commit

    def lost_ack(self: PhotoRecords, op: str, pid: str, photos: tuple[Photo, ...]) -> None:
        original(self, op, pid, photos)
        raise OSError("Acknowledgement lost")

    def cannot_clear(self: ImageFiles, op: str) -> None:
        raise PermissionError

    try:
        with monkeypatch.context() as patch:
            patch.setattr(PhotoRecords, "commit", lost_ack)
            first, = gallery.import_photos(pid, gallery.inspect(pid, [source]).accepted)
            assert not (root / "image-import.pending").exists()
        with monkeypatch.context() as patch:
            patch.setattr(ImageFiles, "finish", cannot_clear)
            added = gallery.import_photos(pid, gallery.inspect(pid, [source]).accepted)
            assert len(added) == 2 and added[0] == first
            assert (root / "image-import.pending").exists()
    finally:
        session.close()
    with pytest.raises(CatalogError, match="closed"):
        gallery.change(pid, first.id, "remove")
    session = store.acquire(root)
    try:
        assert session.catalog.gallery.photos(pid) == added
        assert not (root / "image-import.pending").exists()
    finally:
        session.close()
