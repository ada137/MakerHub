from dataclasses import replace
import hashlib
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import _winapi

import pytest
from sqlalchemy.exc import IntegrityError

from makerhub.domain.assets import MAX_BYTES, MAX_DEPTH, Batch, Cancelled, Source
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.models import LibraryError, Problem
from makerhub.services.catalog import Catalog
from makerhub.storage.asset_files import AssetFiles
from makerhub.storage.assets import AssetRecords
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.transfers import parts


def test_nested_folder_types_revisions_and_reopen(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Workshop")
    root, catalog = session.library.location.root, session.catalog
    try:
        pid = catalog.create(Metadata("Fixture")).id
        files = catalog.files
        folder = tmp_path / "Sada" / "Nested"
        folder.mkdir(parents=True)
        for suffix in ("stl", "obj", "3mf", "step", "svg", "dxf", "gcode", "nc", "pdf", "zip", "jpg", "data"):
            (folder / f"part.{suffix}").write_bytes(suffix.encode())
        (folder / "part2.stl").write_bytes(b"stl")
        before = {p: hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir()}
        review = files.review([folder.parent])
        assert len(review.accepted) == 13 and not review.rejected
        assert sum(s.duplicate for s in review.accepted) == 1
        (folder / "late.txt").touch()
        rows = files.import_files(pid, review.accepted, role="production_ready", note="First")
        assert len(rows) == 13 and {a.group for a in rows} == {"Sada/Nested"}
        assert {a.kind for a in rows} == {
            "STL", "OBJ", "3MF", "STEP", "SVG", "DXF", "G-code", "NC", "PDF", "ZIP", "JPEG", "Other",
        }
        assert all(state == "Ready" for state in files.states(pid).values())
        assert all(s.duplicate for s in files.review([p for p in before]).accepted)
        a, b = rows[:2]
        new = tmp_path / "updated.obj"
        new.write_bytes(b"new")
        second, = files.import_files(pid, files.review([new]).accepted, revision_of=a.id, note="Changed")
        assert second.current.number == 2 and second.name == new.name
        assert second.role == "production_ready"
        with pytest.raises(CatalogError):
            files.select(pid, a.id, b.current.id)
        files.select(pid, a.id, a.current.id)
        assert a in files.list(pid)
        third, = files.import_files(pid, files.review([new]).accepted, revision_of=a.id)
        assert third.current.number == 3
        assert [r.note for r in files.revisions(pid, a.id)] == ["", "Changed", "First"]
        files.select(pid, a.id, second.current.id)
        assert before == {p: hashlib.sha256(p.read_bytes()).digest() for p in before}
        with pytest.raises(IntegrityError), transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("UPDATE asset_current SET revision_id=? WHERE asset_id=?", (b.current.id, a.id))
        with pytest.raises(IntegrityError), transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("UPDATE asset_revision SET note='mutated'")
        with pytest.raises(IntegrityError), transaction(root / DATABASE, write=True) as db:
            db.exec_driver_sql("UPDATE asset SET mode='link'")
    finally:
        session.close()
    with pytest.raises(CatalogError):
        files.list(pid)
    session = store.acquire(root)
    try:
        assert second in session.catalog.files.list(pid)
        assert len(list((root / "assets").rglob("original"))) == 15
    finally:
        session.close()


def test_link_state_relink_and_snapshot(tmp_path: Path, catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Part")).id
    files = catalog.files
    item = tmp_path / "drawing.svg"
    item.write_bytes(b"old")
    original, = files.import_files(pid, files.review([item]).accepted, mode="link")
    assert original.path == item and original.current is None
    assert not (tmp_path / "Catalog" / "assets").exists()
    with pytest.raises(CatalogError):
        files.import_files(pid, files.review([item]).accepted, revision_of=original.id)
    moved = item.rename(tmp_path / "new.svg")
    assert files.states(pid)[original.id] == "Missing"
    files.relink(pid, original.id, files.review([moved]).accepted[0])
    moved.write_bytes(b"new")
    assert files.states(pid)[original.id] == "Changed"
    reviewed = files.review([moved]).accepted
    with pytest.raises(CatalogError, match="Confirm"):
        files.relink(pid, original.id, reviewed[0])
    with pytest.raises(CatalogError):
        files.import_files(pid, reviewed, snapshot_of=original.id)
    files.relink(pid, original.id, reviewed[0], accept_changed=True)
    copy, = files.import_files(pid, reviewed, snapshot_of=original.id)
    assert copy.snapshot_of == original.id and copy.path is None
    assert len(files.list(pid)) == 2
    assert moved.read_bytes() == b"new"
    moved.rename(tmp_path / "away")
    moved.mkdir()
    assert files.states(pid) == {original.id: "Inaccessible", copy.id: "Ready"}
    files.classify(pid, copy.id, "documentation", archived=True)
    assert files.states(pid)[copy.id] == "Archived"
    files.classify(pid, copy.id, "source")
    catalog.archive(pid, True)
    with pytest.raises(CatalogError, match="Restore"):
        files.import_files(pid, files.review([tmp_path / "away"]).accepted)
    assert len(files.list(pid)) == 2


def test_cancel_change_disk_full_and_traversal(tmp_path: Path, catalog: Catalog,
                                               monkeypatch: pytest.MonkeyPatch) -> None:
    pid = catalog.create(Metadata("Part")).id
    files = catalog.files
    paths = [tmp_path / f"file{i}" for i in range(2)]
    for p in paths:
        p.write_bytes(b"abc")
    review = files.review(paths)
    paths[-1].write_bytes(b"xyz")
    with pytest.raises(CatalogError, match="changed"):
        files.import_files(pid, review.accepted)
    selected = files.review(paths).accepted
    with pytest.raises(Cancelled):
        files.import_files(pid, selected, update=lambda n, total, done, size: n < 1)
    with pytest.raises(Cancelled):
        files.review(paths, lambda *args: False)
    with monkeypatch.context() as patch:
        patch.setattr("makerhub.storage.asset_files.shutil.disk_usage", lambda path: SimpleNamespace(free=0))
        with pytest.raises(CatalogError, match="free space"):
            files.import_files(pid, selected)
    assert not files.list(pid)
    assert not list((tmp_path / "Catalog" / "staging").iterdir())
    assert not (tmp_path / "Catalog" / "file-import.pending").exists()
    for path in ("../escape", "/root", "A/../B", r"..\folder", "folder//name", "CON", "C:/bad", "x:alt"):
        with pytest.raises(LibraryError):
            parts(path)
    assert not files.review([tmp_path / "Catalog", tmp_path / "sub" / ".." / paths[0].name]).accepted
    with pytest.raises(LibraryError):
        files.import_files(pid, [replace(selected[0], group="../forged")])
    assert not files.list(pid)


@pytest.mark.parametrize("committed", [False, True])
def test_file_interruption(tmp_path: Path, store: LibraryStore, committed: bool,
                           monkeypatch: pytest.MonkeyPatch) -> None:
    class Crash(BaseException):
        pass

    original = AssetRecords.commit

    def stop(self: AssetRecords, batch: Batch, sources: tuple[Source, ...], role: str, note: str,
             revision_of: str | None, snapshot_of: str | None) -> None:
        if committed:
            original(self, batch, sources, role, note, revision_of, snapshot_of)
        raise Crash

    session = store.acquire(tmp_path, name="Library")
    root = session.library.location.root
    pid = session.catalog.create(Metadata("Part")).id
    source = tmp_path / "part.step"
    source.write_bytes(b"original")
    files = session.catalog.files
    try:
        with monkeypatch.context() as patch:
            patch.setattr(AssetRecords, "commit", stop)
            with pytest.raises(Crash):
                files.import_files(pid, files.review([source]).accepted)
    finally:
        session.close()
    pending = root / "file-import.pending"
    assert pending.exists()
    session = store.acquire(root)
    try:
        assert not pending.exists()
        assert len(session.catalog.files.list(pid)) == int(committed)
        assert len(list((root / "assets").rglob("original"))) == int(committed)
        retained = list((root / "staging").glob("*/*"))
        assert len(retained) == int(not committed)
        assert source.read_bytes() == b"original"
    finally:
        session.close()
    pending.write_text('{"version":1,"operation":"../invalid","items":[1]}')
    with pytest.raises(LibraryError) as error:
        store.acquire(root)
    assert error.value.problem == Problem.RECOVERY and pending.exists()


def test_junction_substitution_between_review_and_commit(tmp_path: Path, catalog: Catalog) -> None:
    pid = catalog.create(Metadata("Parts")).id
    folder = tmp_path / "Input"
    folder.mkdir()
    source = folder / "test.bin"
    source.write_bytes(b"safe")
    files = catalog.files
    reviewed = files.review([folder]).accepted
    real = folder.rename(tmp_path / "real")
    _winapi.CreateJunction(str(real), str(folder))
    try:
        assert not files.review([folder]).accepted
        with pytest.raises(LibraryError):
            files.import_files(pid, reviewed)
        assert not files.list(pid)
    finally:
        folder.rmdir()
    assert (real / source.name).read_bytes() == b"safe"

def test_process_exit_after_first_promotion(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Interrupted")
    try:
        root = session.library.location.root
        pid = session.catalog.create(Metadata("Batch")).id
    finally:
        session.close()
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for name in ("one", "two"):
        (inputs / name).write_bytes(name.encode())
    code = """
import os, sys
from pathlib import Path
from makerhub.integrations.windows import LocalFolders
from makerhub.storage.database import Schema
from makerhub.storage.libraries import LibraryStore

root, inputs, pid = sys.argv[1:]
session = LibraryStore(LocalFolders(()), Schema()).acquire(Path(root))
files = session.catalog.files
def exit_between_moves(done, total, processed, size):
    if done == 1:
        os._exit(27)
    return True
files.import_files(pid, files.review([Path(inputs)]).accepted, update=exit_between_moves)
"""
    proc = subprocess.run([sys.executable, "-c", code, str(root), str(inputs), pid],
                          capture_output=True, timeout=30)
    assert proc.returncode == 27, proc.stderr
    assert len(list((root / "assets").rglob("original"))) == 1
    assert (root / "file-import.pending").exists()
    session = store.acquire(root)
    try:
        assert not session.catalog.files.list(pid)
        assert not (root / "file-import.pending").exists()
        assert not list((root / "assets").rglob("original"))
        assert {p.read_bytes() for p in (root / "staging").glob("*/*")} == {b"one", b"two"}
        assert {p.read_bytes() for p in inputs.iterdir()} == {b"one", b"two"}
        assert len(session.catalog.files.import_files(pid, session.catalog.files.review([inputs]).accepted)) == 2
    finally:
        session.close()


def test_acknowledgement_loss_and_damaged_committed_payload(
    tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = store.acquire(tmp_path, name="Import")
    root, files = session.library.location.root, session.catalog.files
    pid = session.catalog.create(Metadata("Bracket")).id
    path = tmp_path / "test.stl"
    path.write_bytes(b"fixture")
    commit = AssetRecords.commit

    def missing_ack(self: AssetRecords, batch: Batch, sources: tuple[Source, ...], role: str, note: str,
                    revision_of: str | None, snapshot_of: str | None) -> None:
        commit(self, batch, sources, role, note, revision_of, snapshot_of)
        raise OSError("Acknowledgement lost")

    def denied(self: AssetFiles, batch: Batch) -> None:
        raise PermissionError

    try:
        with monkeypatch.context() as patch:
            patch.setattr(AssetRecords, "commit", missing_ack)
            saved, = files.import_files(pid, files.review([path]).accepted)
            assert saved.current.number == 1 and len(files.list(pid)) == 1
            assert not (root / "file-import.pending").exists()
        with monkeypatch.context() as patch:
            patch.setattr(AssetFiles, "finish", denied)
            with pytest.raises(CatalogError, match="Files saved"):
                files.import_files(pid, files.review([path]).accepted, revision_of=saved.id)
            with pytest.raises(CatalogError, match="Reopen"):
                files.review([path])
        batch = files.files.interrupted()
        assert batch
    finally:
        session.close()
    payload = root / "assets" / pid / saved.id / batch.items[0].revision / "original"
    payload.write_bytes(b"damaged")
    with pytest.raises(LibraryError) as error:
        store.acquire(root)
    assert error.value.problem == Problem.RECOVERY
    assert (root / "file-import.pending").exists()
    assert payload.read_bytes() == b"damaged" and path.read_bytes() == b"fixture"


def test_attachment_limits_and_empty_files(tmp_path: Path, catalog: Catalog,
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    pid = catalog.create(Metadata("Limits")).id
    files = catalog.files
    assert MAX_BYTES == 20 * 1024**3 and MAX_DEPTH == 32
    empty, big = tmp_path / "empty", tmp_path / "too_big"
    empty.touch()
    big.write_bytes(b"over")
    with monkeypatch.context() as patch:
        patch.setattr("makerhub.storage.asset_files.MAX_BYTES", 3)
        review = files.review([empty, big])
        assert len(review.accepted) == 1 and len(review.rejected) == 1
        file, = files.import_files(pid, review.accepted)
        assert file.size == 0 and files.states(pid)[file.id] == "Ready"
    with monkeypatch.context() as patch:
        patch.setattr("makerhub.storage.asset_files.MAX_COUNT", 1)
        with pytest.raises(CatalogError, match="smaller batches"):
            files.review([empty, big])
    nested = tmp_path / "folder"
    (nested / "sub").mkdir(parents=True)
    (nested / "sub" / "hidden").touch()
    with monkeypatch.context() as patch:
        patch.setattr("makerhub.storage.asset_files.MAX_DEPTH", 1)
        review = files.review([nested])
        assert not review.accepted and len(review.rejected) == 1
