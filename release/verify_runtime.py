"""Frozen integration checks using only temporary data. Never in the release ZIP."""

from contextlib import closing
from functools import partial
from io import BytesIO
from pathlib import Path
import shutil
import socket
import sys
from time import monotonic
from zipfile import ZipFile

from PIL import Image
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QWidget

from makerhub.app import installation
from makerhub.domain.assets import Asset, Meter
from makerhub.domain.backup import HEAD, MVP, PRODUCTION, SALES, VERSION
from makerhub.domain.catalog import Metadata, Query
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.inventory import Movement
from makerhub.domain.labels import Label
from makerhub.domain.models import Library, Preferences, Theme, UpgradeRequired
from makerhub.domain.reports import Kind, Request as Report
from makerhub.integrations.labels import label_pdf, render
from makerhub.integrations.preview_process import process
from makerhub.integrations.windows import LocalFolders
from makerhub.services.backups import Recovery
from makerhub.services.catalog import Catalog
from makerhub.services.library import LibraryManager, Request
from makerhub.storage import archive
from makerhub.storage.backups import Backups
from makerhub.storage.database import DATABASE, MIGRATIONS, Schema, connect
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Events, Profile
from makerhub.ui.preview import PreviewDialog

OBJ = b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
STL = (b"solid test\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 1 0 0\n"
       b"vertex 0 1 0\nendloop\nendfacet\nendsolid test\n")


def dump(path: Path) -> list[str]:
    # SQLite's online backup can change header counters. Compare the schema and records.
    with closing(connect(path)) as db:
        return list(db.iterdump())


def historical_backup(base: Path, old: Library, store: LibraryStore, pid: str) -> None:
    """Create an old-format fixture, then use the unmodified reader and upgrade path."""
    root, uid = old.location.root, old.location.library_id
    data = inspect_database(root / DATABASE, uid, Meter(), old.revision)
    sample = base / f"{old.revision}.mhbackup"
    original = archive._manifest
    try:
        archive._manifest = partial(original, revision=old.revision)
        archive.VERSION = "0.5.5" if old.revision == MVP else "0.6.0"
        with sample.open("x+b") as output:
            archive.write(output, root, root / DATABASE, uid, data, Theme.LIGHT, "manual", Meter())
    finally:
        archive._manifest = original
        archive.VERSION = VERSION
    before = sample.read_bytes()
    packages = Backups(store.folders, base / "Profile")
    plan = packages.plan(sample, packages.preview(sample, Meter()), None, base, "Copy-" + old.revision, None)
    packages.publish(plan, Meter())
    restored = store.acquire(plan.target)
    try:
        assert restored.library.revision == HEAD and restored.library.location.library_id == uid
        assert restored.catalog.get(pid).metadata.name == "Older part"
        assert sample.read_bytes() == before and store.schema.inspect(root / DATABASE, old.location) == old
    finally:
        restored.close()
    print("Restored prior backup", old.revision, flush=True)


def upgrades(base: Path, store: LibraryStore) -> None:
    assert store.schema.head == HEAD and len(store.schema.revisions) == 7
    for revision in store.schema.revisions[1:]:
        scripts = base / ("scripts-" + revision)
        shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns(
            "__pycache__", *(v + ".py" for v in store.schema.revisions if v > revision)
        ))
        before = LibraryStore(store.folders, Schema(scripts)).acquire(base, name=revision)
        try:
            old = before.library
            if revision in (MVP, PRODUCTION, SALES):
                pid = before.catalog.create(Metadata("Older part")).id
        finally:
            before.close()
        if revision in (MVP, PRODUCTION, SALES):
            historical_backup(base, old, store, pid)
        assert old.revision == revision
        root = old.location.root
        original = (root / DATABASE).read_bytes()
        saved = dump(root / DATABASE)
        try:
            store.acquire(root)
        except UpgradeRequired as prompt:
            assert prompt.library == old
        else:
            raise AssertionError("Missing upgrade confirmation")
        assert original == (root / DATABASE).read_bytes()
        upgraded = store.acquire(root, approved=old)
        assert upgraded.library.location == old.location and upgraded.library.revision == HEAD
        upgraded.close()
        snapshot = next((root / "recovery").glob("*/before.sqlite3"))
        assert store.schema.inspect(snapshot, old.location) == old and dump(snapshot) == saved
        store.acquire(root).close()
        print("Upgraded", revision, flush=True)


def previews(photo: Path) -> None:
    buf = BytesIO()
    with ZipFile(buf, "w") as data:
        data.writestr("Metadata/plate_1.png", photo.read_bytes())
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><circle r="10"/></svg>'
    for kind, raw in (("3MF", buf.getvalue()), ("SVG", svg), ("OBJ", OBJ), ("STL", STL)):
        mesh = kind in {"OBJ", "STL"}
        result = process(raw, kind, mesh, Meter())
        assert result.image.startswith(b"\x89PNG") and result.faces == int(mesh)
        print("Worker", kind, flush=True)


def check_viewer(catalog: Catalog, pid: str, asset: Asset) -> None:
    rendered = catalog.files.preview(pid, asset.id)
    assert rendered and rendered.faces == 1
    parent = QWidget()
    dialog = PreviewDialog(parent, asset, rendered)
    dialog.show()
    try:
        deadline = monotonic() + 5.0
        while dialog.canvas and not dialog.canvas.ready and monotonic() < deadline:
            QApplication.processEvents()
        if dialog.canvas:
            assert dialog.canvas.ready and not dialog.canvas.grabFramebuffer().isNull()
            print("OpenGL frame captured", flush=True)
            dialog.canvas.failed.emit()
        QApplication.processEvents()
        assert not dialog.canvas and dialog.controls.isHidden() and not dialog.still.pixmap().isNull()
        print("Static viewer fallback passed", flush=True)
    finally:
        dialog.close()


def roundtrip(base: Path, store: LibraryStore, profile: Path) -> None:
    events = Events(profile)
    prefs = Profile(profile)
    manager = LibraryManager(store, events)
    desktop = base / "Desktop fixture"
    desktop.mkdir()
    try:
        original = manager.activate(Request(base, "Dílna #1"))
        catalog = manager.catalog
        product = catalog.create(Metadata("Fixture clamp"))
        pid = product.id
        photo = base / "cover.png"
        Image.new("RGB", (78, 60), "navy").save(photo)
        previews(photo)
        gallery = catalog.gallery
        gallery.import_photos(pid, gallery.inspect(pid, [photo]).accepted)
        files = catalog.files
        originals = {base / "part.obj": OBJ, base / "part.stl": STL}
        for path, data in originals.items():
            path.write_bytes(data)
        imported = files.import_files(pid, files.review(list(originals)).accepted, role="production_ready")
        check_viewer(catalog, pid, imported[0])
        manager.close()
        manager.activate(Request(original.location.root, expected=original.location.library_id))
        catalog = manager.catalog
        assert catalog.browse(Query("clamp")).rows[0].id == pid
        assert catalog.get(pid).cover
        exports = catalog.files.exports
        copied = exports.copy(exports.plan(catalog.get(pid), desktop, production=True))
        assert len(copied) == 2 and all(r.state == "Copied" for r in copied)
        for path, data in originals.items():
            assert path.read_bytes() == next(desktop.rglob(path.name)).read_bytes() == data
        shop = catalog.workshop
        lid = shop.stock(pid).default
        shop.post(Movement(pid, lid, "opening", 5))
        shop.post(Movement(pid, lid, "use", -2))
        costs = Costs(Currency(), manual=2600, sale=29900)
        shop.save_costs(pid, costs)
        pdf = label_pdf(Label.for_product(product, costs, 60, 35, True))
        assert not render(pdf, 600).isNull()
        report = catalog.reports.run(Report(Kind.STOCK))
        exports.report(base / "report.xlsx", report)
        exports.report(base / "report.csv", report)
        with ZipFile(base / "report.xlsx") as book:
            assert book.testzip() is None and "xl/workbook.xml" in book.namelist()
        recovery = Recovery(manager, Backups(store.folders, profile), prefs)
        summary = recovery.review()
        backup = recovery.backup(summary, base, Theme.LIGHT).path
        package = recovery.inspect(backup)
        assert len(package.contents.files) == 3
        plan = recovery.plan(backup, package, base, "Restored", base)
        restored = recovery.restore(plan, Preferences(Theme.LIGHT, original.location))
        assert recovery.inspect(restored.safety).kind == "safety"
        assert manager.catalog.workshop.stock(pid).total == 3
        assert manager.catalog.workshop.costs(pid).effective == 2600
        assert manager.catalog.workshop.costs(pid).sale == 29900
        assert recovery.review().contents == summary.contents
        print("MVP, PDF label, CSV, XLSX, verified restore and safety copy passed", flush=True)
    finally:
        manager.close()
        events.close()


def offline(*args: object, **kwargs: object) -> None:
    raise AssertionError("Unexpected network access")


if __name__ == "__main__":
    assert getattr(sys, "frozen", False) and __debug__
    socket.getaddrinfo = socket.socket.connect = offline
    app = QApplication([])
    assert app.platformName() == "windows"
    assert not QIcon(str(Path(sys.prefix) / "MakerHub.ico")).pixmap(32, 32).isNull()
    print("MakerHub", VERSION, "Windows native plugin and icon loaded", flush=True)
    root = Path(sys.argv[1])
    root.mkdir()
    profile = root / "Profile"
    profile.mkdir()
    libraries = LibraryStore(LocalFolders((profile, installation())), Schema(), profile=profile)
    upgrades(root, libraries)
    roundtrip(root, libraries, profile)
