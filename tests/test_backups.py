"""Only disposable libraries, packages and profiles are touched here."""

import hashlib
import json
from pathlib import Path
import sqlite3
import stat
import _winapi
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image
import pytest

from makerhub.domain.assets import Batch, Cancelled, Meter, Source
from makerhub.domain.backup import Package
from makerhub.domain.catalog import CatalogError, Metadata, View
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.inventory import Movement
from makerhub.domain.models import LibraryError, Location, Preferences, Theme
from makerhub.services.backups import Recovery
from makerhub.services.library import LibraryManager, Request
from makerhub.storage import archive, backups
from makerhub.storage.assets import AssetRecords
from makerhub.storage.backups import Backups
from makerhub.storage.database import DATABASE
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Profile


@pytest.fixture
def recovery(manager: LibraryManager, store: LibraryStore, tmp_path: Path) -> Recovery:
    manager.activate(Request(tmp_path, "Catalog"))
    manager.catalog.create(Metadata("Part"))
    profile = Profile(tmp_path / "profile")
    assert profile.save(Preferences(Theme.LIGHT, manager.current.location))
    return Recovery(manager, Backups(store.folders, profile.path.parent), profile)


@pytest.fixture
def saved(recovery: Recovery, tmp_path: Path) -> Path:
    return recovery.backup(recovery.review(), tmp_path, Theme.DARK).path


def test_history_links_safety_and_independent_copies(recovery: Recovery, tmp_path: Path) -> None:
    manager = recovery.manager
    original = manager.current
    catalog = manager.catalog
    pid = catalog.browse().rows[0].id
    view = View("table", "stock", True, (("stock", 123),))
    catalog.remember(view)
    shop = catalog.workshop
    shop.post(Movement(pid, shop.stock(pid).default, "opening", 5))
    shop.save_costs(pid, Costs(Currency(), manual=0, sale=2200))
    photo = tmp_path / "test.png"
    Image.new("RGB", (18, 19), "red").save(photo)
    gallery = catalog.gallery
    image, = gallery.import_photos(pid, gallery.inspect(pid, [photo]).accepted)
    gallery.change(pid, image.id, "remove")
    files = catalog.files
    item = tmp_path / "job.gcode"
    item.write_bytes(b"first")
    first, = files.import_files(pid, files.review([item]).accepted)
    item.write_bytes(b"next")
    files.import_files(pid, files.review([item]).accepted, revision_of=first.id)
    files.select(pid, first.id, first.current.id)
    files.classify(pid, first.id, first.role, archived=True)
    item.write_bytes(b"sensitive external bytes")
    link, = files.import_files(pid, files.review([item]).accepted, mode="link")
    item.rename(tmp_path / "unavailable")
    summary = recovery.review()
    assert summary.contents.links == ((link.id, item.name),)
    receipt = recovery.backup(summary, tmp_path, Theme.DARK)
    assert receipt.recorded and recovery.latest()
    package = recovery.inspect(receipt.path)
    assert package.kind == "manual" and package.contents == summary.contents
    with ZipFile(receipt.path) as archive_file:
        assert len(archive_file.namelist()) == 7
        assert {f.name for f in package.contents.files} <= set(archive_file.namelist())
        assert all(b"sensitive external bytes" not in archive_file.read(n) for n in archive_file.namelist())
        assert not any(n.startswith(("cache", "staging", "recovery")) for n in archive_file.namelist())
    shop.post(Movement(pid, shop.stock(pid).default, "use", -2))
    plan = recovery.plan(receipt.path, package, tmp_path, "Restored dílna", tmp_path)
    result = recovery.restore(plan, Preferences(Theme.LIGHT, original.location))
    assert manager.current.location.library_id == original.location.library_id
    assert manager.current.location.root == plan.target and result.theme == Theme.LIGHT
    assert recovery.latest() == "" and recovery.inspect(result.safety).kind == "safety"
    assert manager.catalog.workshop.stock(pid).total == 5
    assert manager.catalog.get(pid).cost == 0 and manager.catalog.preferences() == view
    assert manager.catalog.files.states(pid) == {first.id: "Archived", link.id: "Missing"}
    for m in package.contents.files:
        assert hashlib.sha256((plan.target / m.name).read_bytes()).hexdigest() == m.digest
    assert Profile(tmp_path / "profile").load().last == manager.current.location
    manager.activate(Request(original.location.root))
    assert manager.catalog.workshop.stock(pid).total == 3 and recovery.latest()
    manager.close()
    no_active = recovery.plan(result.safety, recovery.inspect(result.safety), tmp_path, "From safety")
    restored = recovery.restore(no_active, Preferences(Theme.SYSTEM), apply_theme=True)
    assert restored.safety is None and restored.theme == Theme.LIGHT
    assert manager.catalog.workshop.stock(pid).total == 3


@pytest.mark.parametrize("committed", [True, False])
def test_pending_import_at_backup(recovery: Recovery, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                  committed: bool) -> None:
    class Crash(BaseException):
        pass

    original = AssetRecords.commit

    def stop(self: AssetRecords, batch: Batch, sources: tuple[Source, ...], role: str, note: str,
             revision_of: str | None, snapshot_of: str | None) -> None:
        if committed:
            original(self, batch, sources, role, note, revision_of, snapshot_of)
        raise Crash

    catalog = recovery.manager.catalog
    pid = catalog.browse().rows[0].id
    source = tmp_path / "test.step"
    source.write_bytes(b"job")
    with monkeypatch.context() as patch:
        patch.setattr(AssetRecords, "commit", stop)
        with pytest.raises(Crash):
            catalog.files.import_files(pid, catalog.files.review([source]).accepted)
    pending = tmp_path / "Catalog" / "file-import.pending"
    assert pending.exists()
    backup = recovery.backup(recovery.review(), tmp_path, Theme.SYSTEM)
    assert not pending.exists()
    assert len(recovery.inspect(backup.path).contents.files) == int(committed)


def test_failed_backup_never_publishes_or_updates_receipt(
    recovery: Recovery, tmp_path: Path, saved: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    receipt = next((tmp_path / "profile").glob("manual-*.json"))
    original = receipt.read_bytes()
    catalog = recovery.manager.catalog
    pid = catalog.browse().rows[0].id
    source = tmp_path / "job.obj"
    source.write_bytes(b"input")
    file, = catalog.files.import_files(pid, catalog.files.review([source]).accepted)
    review = recovery.review()
    with pytest.raises(Cancelled):
        recovery.backup(review, tmp_path, Theme.SYSTEM, lambda n, total, processed, size: not processed)
    with monkeypatch.context() as patch:
        patch.setattr(backups.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
        with pytest.raises(CatalogError, match="space"):
            recovery.backup(review, tmp_path, Theme.SYSTEM)
    payload = tmp_path / "Catalog" / "assets" / pid / file.id / file.current.id / "original"
    payload.write_bytes(b"wrong")
    with pytest.raises(CatalogError):
        recovery.backup(review, tmp_path, Theme.SYSTEM)
    assert list(tmp_path.glob("*.mhbackup")) == [saved] and not list(tmp_path.glob("*.partial"))
    assert receipt.read_bytes() == original and recovery.inspect(saved).kind == "manual"


@pytest.mark.parametrize("mode", ["escape", "duplicate", "deflate", "symlink", "corrupt", "extra", "metadata",
                                  "wrong_head", "foreign", "negative", "trigger", "mismatch", "counts"])
def test_tampered_package_rejected_even_with_new_digest(
    recovery: Recovery, saved: Path, tmp_path: Path, mode: str,
) -> None:
    with ZipFile(saved) as z:
        entries = {name: z.read(name) for name in z.namelist()}
    manifest = json.loads(entries[archive.MANIFEST])
    if mode in {"wrong_head", "foreign", "negative", "trigger"}:
        file = tmp_path / "changed.sqlite"
        file.write_bytes(entries[DATABASE])
        db = sqlite3.connect(file)
        with db:
            if mode == "wrong_head":
                db.execute("UPDATE alembic_version SET version_num='0003_files'")
            elif mode == "foreign":
                db.execute("UPDATE product SET category_id='missing'")
            elif mode == "negative":
                db.execute("INSERT INTO posting VALUES (?, 'manual', '2026-12-01', 1, NULL, NULL, NULL)", ("a"*32,))
                db.execute("""INSERT INTO stock_movement SELECT ?,?,1,product.id,location.id,-1,'use',NULL
                              FROM product,location""", ("b"*32, "a"*32))
                manifest["counts"].update(posting=1, stock_movement=1)
            else:
                db.execute("DROP TRIGGER currency_lock")
                db.execute("CREATE TRIGGER currency_lock AFTER UPDATE ON library_currency BEGIN SELECT 1; END")
        db.close()
        entries[DATABASE] = file.read_bytes()
        meta = next(row for row in manifest["payloads"] if row["name"] == DATABASE)
        meta.update(bytes=len(entries[DATABASE]), sha256=hashlib.sha256(entries[DATABASE]).hexdigest())
    if mode == "counts":
        manifest["counts"]["product"] = 0
    if mode == "mismatch":
        manifest["library_uuid"] = "0"*32
    entries[archive.MANIFEST] = archive.encoded(manifest)
    if mode == "metadata":
        entries[archive.MANIFEST] = b'{"version":1,' + entries[archive.MANIFEST][1:]
    if mode == "corrupt":
        entries[DATABASE] = b"invalid"
    broken = tmp_path / "tampered.mhbackup"
    with ZipFile(broken, "w") as z:
        for name, data in entries.items():
            info = ZipInfo(name)
            if mode == "symlink" and name == DATABASE:
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            if mode == "deflate":
                info.compress_type = ZIP_DEFLATED
            z.writestr(info, data)
        if mode == "duplicate":
            with pytest.warns(UserWarning):
                z.writestr(DATABASE, entries[DATABASE])
        if mode in {"escape", "extra"}:
            z.writestr("../escaped" if mode == "escape" else "unexpected", b"no")
    with pytest.raises(LibraryError if mode == "foreign" else CatalogError):
        recovery.inspect(broken)
    assert not (tmp_path / "escaped").exists() and recovery.manager.current.location.root == tmp_path / "Catalog"


def test_safety_failure_changed_package_and_cancelled_staging(
    recovery: Recovery, saved: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    active = recovery.manager.current
    prefs = Preferences(Theme.LIGHT, active.location)
    package = recovery.inspect(saved)
    with pytest.raises(CatalogError, match="safety"):
        recovery.plan(saved, package, tmp_path, "New")
    plan = recovery.plan(saved, package, tmp_path, "New", tmp_path)

    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("permission lost")

    with monkeypatch.context() as patch:
        patch.setattr(archive, "write", fail)
        with pytest.raises(CatalogError, match="Safety backup"):
            recovery.restore(plan, prefs)
    assert not plan.target.exists() and recovery.manager.current == active
    assert list(tmp_path.glob("*.mhbackup")) == [saved]
    another = recovery.backup(recovery.review(), tmp_path, Theme.DARK)
    saved.write_bytes(another.path.read_bytes())
    with pytest.raises(CatalogError, match="changed"):
        recovery.restore(plan, prefs)
    assert not plan.target.exists() and recovery.manager.current == active
    recovery.manager.close()
    plan = recovery.plan(saved, recovery.inspect(saved), tmp_path, "New")
    with pytest.raises(Cancelled):
        recovery.restore(plan, prefs, update=lambda n, total, processed, size: not processed)
    assert not plan.target.exists() and not list(tmp_path.glob(".makerhub-restore-*"))


def test_switch_failure_and_interrupted_startup(
    recovery: Recovery, saved: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = recovery.manager
    original = manager.current
    prefs = Preferences(Theme.LIGHT, original.location)
    plan = recovery.plan(saved, recovery.inspect(saved), tmp_path, "Recovered", tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(Profile, "save", lambda *args: False)
        with pytest.raises(CatalogError, match="Switching failed"):
            recovery.restore(plan, prefs, apply_theme=True)
    assert manager.current == original and manager.catalog.browse().count == 1
    assert (plan.target / DATABASE).is_file()
    profile = Profile(tmp_path / "profile")
    assert profile.pending.exists()
    # Even a completed settings write with an unacknowledged switch must return to the chooser.
    pending = json.loads(profile.pending.read_text())
    assert pending["old_id"] == pending["new_id"] and pending["old_root"] != pending["new_root"]
    assert Profile(tmp_path / "profile").save(Preferences(Theme.DARK, Location(plan.target, original.location.library_id)))
    assert profile.load().last is None and "interrupted" in profile.warning
    assert profile.save(prefs)
    assert not profile.pending.exists() and profile.load() == prefs
    assert next((tmp_path / "profile").glob("restore-*.interrupted")).is_file()
    assert manager.activate(Request(plan.target)).location.root == plan.target


def test_restore_boundaries_and_same_name_race(recovery: Recovery, saved: Path, tmp_path: Path) -> None:
    package = recovery.inspect(saved)
    for name in ("../escape", "C:\\bad", "NUL", "a:stream", "wrong.", "folder/name"):
        with pytest.raises(LibraryError):
            recovery.plan(saved, package, tmp_path, name, tmp_path)
    with pytest.raises(LibraryError):
        recovery.backup(recovery.review(), tmp_path / "Catalog", Theme.LIGHT)
    with pytest.raises(CatalogError, match="exists"):
        recovery.plan(saved, package, tmp_path, "Catalog", tmp_path)
    recovery.manager.close()
    plan = recovery.plan(saved, package, tmp_path, "Fresh")
    plan.target.mkdir()
    original = plan.target / "other.txt"
    original.write_bytes(b"untouched")
    with pytest.raises(CatalogError, match="exists"):
        recovery.restore(plan, Preferences())
    assert original.read_bytes() == b"untouched" and not (plan.target / DATABASE).exists()


def test_restore_refuses_swapped_junction(recovery: Recovery, tmp_path: Path, saved: Path) -> None:
    recovery.manager.close()
    folder = tmp_path / "Parent"
    folder.mkdir()
    plan = recovery.plan(saved, recovery.inspect(saved), folder, "Recovered")
    elsewhere = tmp_path / "Other"
    elsewhere.mkdir()
    folder.rename(tmp_path / "Before")
    _winapi.CreateJunction(str(elsewhere), str(folder))
    try:
        with pytest.raises(LibraryError):
            recovery.restore(plan, Preferences())
        assert not list(elsewhere.iterdir())
    finally:
        folder.rmdir()


def test_staged_bytes_rechecked_and_racing_directory_preserved(
    recovery: Recovery, tmp_path: Path, saved: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    active = recovery.manager.current
    plan = recovery.plan(saved, recovery.inspect(saved), tmp_path, "After", tmp_path)
    verify = archive.verify_staged

    def corrupt(root: Path, package: Package, meter: Meter) -> None:
        (root / DATABASE).write_bytes(b"damaged on disk")
        verify(root, package, meter)

    with monkeypatch.context() as patch:
        patch.setattr(archive, "verify_staged", corrupt)
        with pytest.raises(CatalogError):
            recovery.restore(plan, Preferences())
    assert recovery.manager.current == active and not plan.target.exists()
    publish = backups.publish_directory

    def late(source: Path, target: Path, signature: tuple[int, int]) -> None:
        target.mkdir()
        (target / "unrelated.txt").write_bytes(b"keep")
        publish(source, target, signature)

    monkeypatch.setattr(backups, "publish_directory", late)
    with pytest.raises(CatalogError):
        recovery.restore(plan, Preferences())
    assert recovery.manager.current == active
    assert (plan.target / "unrelated.txt").read_bytes() == b"keep"
    assert not (plan.target / DATABASE).exists()


def test_restore_and_create_apply_same_limits(
    recovery: Recovery, tmp_path: Path, saved: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(archive, "ENTRY_LIMIT", 3)
        with pytest.raises(CatalogError):
            recovery.inspect(saved)
        with pytest.raises(CatalogError):
            recovery.backup(recovery.review(), tmp_path, Theme.DARK)
    with monkeypatch.context() as patch:
        patch.setattr(archive, "PAYLOAD_LIMIT", 16)
        with pytest.raises(CatalogError):
            recovery.inspect(saved)
    with monkeypatch.context() as patch:
        patch.setattr(archive, "MANIFEST_LIMIT", 16)
        with pytest.raises(CatalogError):
            recovery.inspect(saved)
        with pytest.raises(CatalogError):
            recovery.backup(recovery.review(), tmp_path, Theme.SYSTEM)
    assert list(tmp_path.glob("*.mhbackup")) == [saved] and not list(tmp_path.glob("*.partial"))
