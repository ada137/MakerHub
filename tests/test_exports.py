from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import BinaryIO
import _winapi

import pytest

from makerhub.domain.assets import CopyPlan
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.models import LibraryError
from makerhub.services.catalog import Catalog
from makerhub.storage import delivery
from makerhub.storage.libraries import LibraryStore


class FakeShell:
    def __init__(self, path: Path) -> None:
        self.folder = path
        self.opened: list[Path] = []
        self.revealed: list[Path] = []

    def desktop(self) -> Path:
        return self.folder

    def open_copy(self, path: Path) -> None:
        self.opened.append(path)

    def reveal(self, path: Path) -> None:
        self.revealed.append(path)


@pytest.fixture
def local(tmp_path: Path, store: LibraryStore) -> Iterator[tuple[Catalog, FakeShell]]:
    target = tmp_path / "OneDrive" / "Plocha"
    target.mkdir(parents=True)
    fake = FakeShell(target)
    store.shell = fake
    session = store.acquire(tmp_path, name="Library")
    try:
        yield session.catalog, fake
    finally:
        session.close()


def test_production_set_and_partial_failure(tmp_path: Path, local: tuple[Catalog, FakeShell]) -> None:
    catalog, fake = local
    files, exports = catalog.files, catalog.files.exports
    product = catalog.create(Metadata("A/B: parts"))
    folder = tmp_path / "Input" / "Laser"
    folder.mkdir(parents=True)
    first, second = folder / "job.gcode", folder / "drawing.svg"
    first.write_bytes(b"never run")
    second.write_bytes(b"svg")
    linked = tmp_path / "linked.nc"
    linked.write_bytes(b"nc")
    files.import_files(product.id, files.review([folder.parent]).accepted, role="production_ready")
    link, = files.import_files(product.id, files.review([linked]).accepted, role="production_ready", mode="link")
    files.import_files(product.id, files.review([linked]).accepted, role="source")
    destination = exports.desktop()
    assert destination == fake.folder
    plan = exports.plan(product, destination, production=True)
    assert len(plan.items) == 3 and not list(destination.iterdir())
    assert plan.destination.subfolder == "A_B_ parts MH-000001"
    linked.write_bytes(b"XX")
    report = exports.copy(plan)
    assert [r.state for r in report].count("Copied") == 2
    assert [r.state for r in report if r.name == linked.name] == ["Failed"]
    out = destination / plan.destination.subfolder
    assert (out / "Input" / "Laser" / first.name).read_bytes() == first.read_bytes() == b"never run"
    assert (out / "Input" / "Laser" / second.name).read_bytes() == second.read_bytes()
    assert not (out / linked.name).exists() and not fake.opened
    assert not files.review([out]).accepted
    linked.rename(tmp_path / "moved.nc")
    plan = exports.plan(product, destination, production=True)
    assert next(i for i in plan.items if i.asset.id == link.id).state == "Missing"
    assert all(r.state == "Skipped" for r in exports.copy(plan))
    files.classify(product.id, link.id, link.role, archived=True)
    assert len(exports.plan(product, destination, production=True).items) == 2


def test_conflicts_rename_verified_overwrite_and_stale_preview(
    tmp_path: Path, local: tuple[Catalog, FakeShell]
) -> None:
    catalog, fake = local
    files, exports = catalog.files, catalog.files.exports
    product = catalog.create(Metadata("Bracket"))
    source = tmp_path / "part.stl"
    source.write_bytes(b"first")
    asset, = files.import_files(product.id, files.review([source]).accepted)
    desktop = fake.folder
    path = desktop / source.name
    path.write_bytes(b"unrelated")

    def plan() -> CopyPlan:
        return exports.plan(product, desktop, [asset.id])

    preview = plan()
    assert preview.items[0].state == "Conflict" and preview.items[0].previous is None
    assert exports.copy(preview)[0].state == "Skipped"
    assert exports.copy(preview, {asset.id: "overwrite"})[0].state == "Failed"
    assert exports.copy(preview, {asset.id: "rename"})[0].state == "Copied"
    assert (desktop / "part (2).stl").read_bytes() == b"first"
    assert path.read_bytes() == b"unrelated"
    path.rename(desktop / "user-file")
    assert exports.copy(plan())[0].state == "Copied"
    source.write_bytes(b"second")
    files.import_files(product.id, files.review([source]).accepted, revision_of=asset.id)
    preview = plan()
    assert preview.items[0].previous
    report = exports.copy(preview, {asset.id: "overwrite"})
    assert report[0].state == "Copied", report
    assert path.read_bytes() == b"second"
    preview = plan()
    assert preview.items[0].previous
    path.write_bytes(b"change")
    assert exports.copy(preview, {asset.id: "overwrite"})[0].state == "Failed"
    assert path.read_bytes() == b"change" and not plan().items[0].previous
    assert not list(desktop.glob(".makerhub-*"))


@pytest.mark.parametrize("mode", ["managed", "link"])
def test_exports_that_become_sources_are_protected(local: tuple[Catalog, FakeShell], tmp_path: Path,
                                                    mode: str) -> None:
    catalog, fake = local
    files, exports = catalog.files, catalog.files.exports
    product = catalog.create(Metadata("Part"))
    source = tmp_path / "part.stl"
    source.write_bytes(b"source")
    a, = files.import_files(product.id, files.review([source]).accepted)
    assert exports.copy(exports.plan(product, fake.folder, [a.id]))[0].state == "Copied"
    target = fake.folder / source.name
    stale = exports.plan(product, fake.folder, [a.id])
    assert stale.items[0].previous
    files.import_files(product.id, files.review([target]).accepted, mode=mode)
    assert not exports.plan(product, fake.folder, [a.id]).items[0].previous
    assert exports.copy(stale, {a.id: "overwrite"})[0].state == "Failed"
    assert target.read_bytes() == source.read_bytes() == b"source"


def test_cancel_traversal_and_aliases(local: tuple[Catalog, FakeShell], tmp_path: Path) -> None:
    catalog, fake = local
    files, exports = catalog.files, catalog.files.exports
    product = catalog.create(Metadata("A"))
    sources = []
    for name in ("Tést.txt", "Te\u0301st.txt"):
        source = tmp_path / name
        source.write_bytes(b"abc")
        sources.append(source)
    rows = files.import_files(product.id, files.review(sources).accepted)
    plan = exports.plan(product, fake.folder, [a.id for a in rows])
    assert [r.state for r in plan.items] == ["Ready", "Conflict"]
    single = exports.plan(product, fake.folder, [rows[0].id])
    bad = replace(single, items=(replace(single.items[0], relative="../escape.txt"),))
    assert exports.copy(bad)[0].state == "Failed"
    assert not (fake.folder.parent / "escape.txt").exists()
    assert exports.copy(single, update=lambda n, count, done, size: done == 0)[0].state == "Cancelled"
    assert not list(fake.folder.iterdir())
    with pytest.raises(LibraryError):
        exports.plan(product, tmp_path / "Library", [rows[0].id])
    fake.folder = tmp_path / "missing"
    with pytest.raises(CatalogError):
        exports.desktop()
    assert not fake.folder.exists()


def test_allowed_working_copy_and_reveal(local: tuple[Catalog, FakeShell], tmp_path: Path) -> None:
    catalog, fake = local
    files, exports = catalog.files, catalog.files.exports
    pid = catalog.create(Metadata("Part")).id
    for name in ("readme.txt", "run.gcode", "test.nc", "file.lnk", "test.exe", "script.ps1", "part.stl",
                 "unknown.xyz", "fake.pdf", "bad.png"):
        path = tmp_path / name
        path.write_bytes(b"safe test")
        a, = files.import_files(pid, files.review([path]).accepted, mode="link")
        exports.reveal(pid, a.id)
        assert fake.revealed[-1] == path
        if name == "readme.txt":
            exports.open_copy(pid, a.id)
            copy, = fake.opened
            assert copy.is_relative_to(tmp_path / "profile") and copy.read_bytes() == path.read_bytes()
            copy.write_bytes(b"changed")
            assert path.read_bytes() == b"safe test"
        else:
            with pytest.raises(CatalogError):
                exports.open_copy(pid, a.id)
    assert len(fake.opened) == 1


def test_junction_swap_during_export(tmp_path: Path, local: tuple[Catalog, FakeShell]) -> None:
    catalog, fake = local
    files, exports = catalog.files, catalog.files.exports
    product = catalog.create(Metadata("Parts"))
    source = tmp_path / "part.step"
    source.write_bytes(b"test")
    files.import_files(product.id, files.review([source]).accepted, role="production_ready")
    plan = exports.plan(product, fake.folder, production=True)
    dest = fake.folder / plan.destination.subfolder
    redirected = tmp_path / "unrelated"
    redirected.mkdir()
    _winapi.CreateJunction(str(redirected), str(dest))
    try:
        assert exports.copy(plan)[0].state == "Failed"
        assert not list(redirected.iterdir())
    finally:
        dest.rmdir()

@pytest.mark.parametrize("intervening", [False, True])
def test_failed_replacement_preserves_existing_bytes(
    tmp_path: Path, local: tuple[Catalog, FakeShell], monkeypatch: pytest.MonkeyPatch, intervening: bool
) -> None:
    catalog, fake = local
    exports = catalog.files.exports
    product = catalog.create(Metadata("Part"))
    source = tmp_path / "part.step"
    source.write_bytes(b"first")
    file, = catalog.files.import_files(product.id, catalog.files.review([source]).accepted)
    assert exports.copy(exports.plan(product, fake.folder, [file.id]))[0].state == "Copied"
    target = fake.folder / source.name
    source.write_bytes(b"new")
    catalog.files.import_files(product.id, catalog.files.review([source]).accepted, revision_of=file.id)
    plan = exports.plan(product, fake.folder, [file.id])
    assert plan.items[0].previous
    rename = delivery.rename
    interrupted = False

    def stop(handle: BinaryIO, path: Path) -> None:
        nonlocal interrupted
        if not interrupted and path == target:
            interrupted = True
            if intervening:
                target.write_bytes(b"another program")
            raise OSError("Publication failed")
        rename(handle, path)

    monkeypatch.setattr(delivery, "rename", stop)
    result, = exports.copy(plan, {file.id: "overwrite"})
    assert result.state == "Failed" and interrupted
    assert source.read_bytes() == b"new"
    assert not list(fake.folder.glob("*.tmp"))
    if intervening:
        saved, = fake.folder.glob("*.previous")
        assert saved.read_bytes() == b"first" and saved.name in result.detail
        assert target.read_bytes() == b"another program"
    else:
        assert target.read_bytes() == b"first"
        assert not list(fake.folder.glob("*.previous"))


def test_replaced_folder_and_identical_substitution_have_no_overwrite_authority(
    tmp_path: Path, local: tuple[Catalog, FakeShell], monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog, fake = local
    exports = catalog.files.exports
    product = catalog.create(Metadata("Bracket"))
    source = tmp_path / "part.step"
    source.write_bytes(b"unchanged")
    file, = catalog.files.import_files(product.id, catalog.files.review([source]).accepted)
    plan = exports.plan(product, fake.folder, [file.id])
    fake.folder.rename(tmp_path / "moved")
    fake.folder.mkdir()
    assert exports.copy(plan)[0].state == "Failed"
    assert not list(fake.folder.iterdir())

    plan = exports.plan(product, fake.folder, [file.id])
    target = fake.folder / source.name
    write = delivery.Delivery._write

    def swap(*args, **kwargs):
        published = write(*args, **kwargs)
        target.rename(tmp_path / "preserved")
        target.write_bytes(source.read_bytes())
        return published

    with monkeypatch.context() as patch:
        patch.setattr(delivery.Delivery, "_write", swap)
        result, = exports.copy(plan)
        assert result.state == "Failed" and "changed" in result.detail

    def refuse_read(*args, **kwargs) -> None:
        pytest.fail("No authority to read the contents of an unrelated destination file")

    monkeypatch.setattr(delivery, "read_source", refuse_read)
    conflict, = exports.plan(product, fake.folder, [file.id]).items
    assert conflict.state == "Conflict" and not conflict.previous
    assert target.read_bytes() == b"unchanged"


def test_invalid_receipt_and_cancelled_copy_leave_files_alone(
    tmp_path: Path, local: tuple[Catalog, FakeShell]
) -> None:
    catalog, fake = local
    exports = catalog.files.exports
    product = catalog.create(Metadata("Batch"))
    paths = [tmp_path / "first.stl", tmp_path / "second.stl"]
    for path in paths:
        path.write_bytes(path.name.encode())
    files = catalog.files.import_files(product.id, catalog.files.review(paths).accepted, role="production_ready")
    plan = exports.plan(product, fake.folder, production=True)
    results = exports.copy(plan, update=lambda n, count, processed, size: n == 0)
    assert [r.state for r in results] == ["Copied", "Cancelled"]
    output = fake.folder / plan.destination.subfolder
    assert (output / files[0].name).read_bytes() == paths[0].read_bytes()
    assert not (output / files[1].name).exists()
    renewed = exports.plan(product, fake.folder, production=True)
    assert renewed.items[0].previous
    receipt, = (tmp_path / "profile" / "transfers-v1").glob("*.json")
    receipt.write_text("invalid", encoding="utf-8")
    assert not exports.plan(product, fake.folder, production=True).items[0].previous
    result, _ = exports.copy(renewed, {files[0].id: "overwrite", files[1].id: "skip"})
    assert result.state == "Failed" and (output / files[0].name).read_bytes() == paths[0].read_bytes()
