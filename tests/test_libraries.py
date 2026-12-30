import json
from pathlib import Path
import sqlite3
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from makerhub.domain.models import LibraryError, Problem
from makerhub.services.library import LibraryManager, Request
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.libraries import LibraryStore, MARKER, PENDING


def test_create_open_and_switch(tmp_path: Path, manager: LibraryManager, store: LibraryStore) -> None:
    first = manager.activate(Request(tmp_path, "Dílna #1 50%"))
    root = first.location.root
    assert first.created_at == 123 and first.revision == "0007_job_progress"
    assert manager.activate(Request(root)) == first
    with pytest.raises(LibraryError) as error:
        manager.activate(Request(tmp_path / "missing"))
    assert error.value.problem is Problem.MISSING
    assert not (tmp_path / "missing").exists()
    with pytest.raises(LibraryError) as error:
        store.acquire(root)
    assert error.value.problem is Problem.BUSY
    with pytest.raises(LibraryError) as error:
        manager.activate(Request(root, expected=uuid4()))
    assert error.value.problem is Problem.IDENTITY
    other = manager.activate(Request(tmp_path, "Second"))
    assert other.location.library_id != first.location.library_id
    reopened = manager.activate(Request(root, expected=first.location.library_id))
    assert reopened == first
    assert not (root / PENDING).exists()
    assert {p.name for p in root.iterdir()} == {MARKER, DATABASE, "library.lock"}
    log = (tmp_path / "profile" / "makerhub.log").read_text()
    assert "result=MISSING" in log and "result=ready" in log
    assert str(tmp_path) not in log and "Second" not in log and first.location.library_id.hex not in log


def test_collision_and_nested_locations(tmp_path: Path, store: LibraryStore) -> None:
    (tmp_path / "plain").mkdir()
    with pytest.raises(LibraryError) as exc:
        store.acquire(tmp_path, name="plain")
    assert exc.value.problem is Problem.EXISTS
    with pytest.raises(LibraryError) as exc:
        store.acquire(tmp_path / "plain")
    assert exc.value.problem is Problem.UNRECOGNIZED
    assert not list((tmp_path / "plain").iterdir())
    with pytest.raises(LibraryError):
        store.acquire(tmp_path, name="excluded")
    assert not (tmp_path / "excluded").exists()
    active = store.acquire(tmp_path, name="Outer")
    try:
        with pytest.raises(LibraryError) as exc:
            store.acquire(active.library.location.root, name="Nested")
        assert exc.value.problem is Problem.UNSAFE
        assert not (active.library.location.root / "Nested").exists()
    finally:
        active.close()


@pytest.mark.parametrize("damage, problem", [
    ("missing", Problem.UNRECOGNIZED), ("missing_lock", Problem.UNRECOGNIZED),
    ("marker", Problem.UNRECOGNIZED), ("identity", Problem.IDENTITY),
    ("unknown", Problem.VERSION), ("corrupt", Problem.DAMAGED),
    ("aliases", Problem.UNSAFE), ("pending", Problem.RECOVERY),
])
def test_unusable_library_is_preserved(
    tmp_path: Path, store: LibraryStore, damage: str, problem: Problem
) -> None:
    session = store.acquire(tmp_path, name="Workshop")
    root = session.library.location.root
    session.close()
    marker, db = root / MARKER, root / DATABASE
    match damage:
        case "missing":
            db.rename(root / "retained")
        case "missing_lock":
            (root / "library.lock").rename(root / "retained")
        case "marker":
            marker.write_bytes(b"bad")
        case "identity":
            data = json.loads(marker.read_text())
            data["library_id"] = uuid4().hex
            marker.write_text(json.dumps(data))
        case "unknown":
            with transaction(db, write=True) as conn:
                conn.exec_driver_sql("UPDATE alembic_version SET version_num = 'future'")
        case "corrupt":
            db.write_bytes(b"corrupt")
        case "aliases":
            (root / "alias").hardlink_to(db)
        case "pending":
            (root / "upgrade.pending").write_text("{}")
    before = {p.name: p.read_bytes() for p in root.iterdir()}
    with pytest.raises(LibraryError) as exc:
        store.acquire(root)
    assert exc.value.problem is problem
    assert before == {p.name: p.read_bytes() for p in root.iterdir()}


def test_incomplete_creation(tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupted(*args: object) -> None:
        raise PermissionError

    monkeypatch.setattr(store.schema, "initialize", interrupted)
    with pytest.raises(LibraryError) as exc:
        store.acquire(tmp_path, name="New")
    assert exc.value.problem is Problem.ACCESS
    root = tmp_path / "New"
    assert (root / PENDING).exists() and not (root / MARKER).exists()
    with pytest.raises(LibraryError) as exc:
        store.acquire(root)
    assert exc.value.problem is Problem.INCOMPLETE


def test_connection_and_rollback(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Local")
    db = session.library.location.root / DATABASE
    try:
        with pytest.raises(IntegrityError), transaction(db, write=True) as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert conn.exec_driver_sql("PRAGMA synchronous").scalar() == 2
            assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
            assert conn.exec_driver_sql("PRAGMA trusted_schema").scalar() == 0
            with conn.begin_nested():
                conn.exec_driver_sql("CREATE TABLE probe (x INTEGER)")
            conn.exec_driver_sql("INSERT INTO library VALUES (2, ?, 0)", (uuid4().hex,))
        with transaction(db) as conn:
            assert conn.exec_driver_sql("SELECT count(*) FROM library").scalar() == 1
            assert conn.exec_driver_sql("SELECT count(*) FROM sqlite_schema WHERE name='probe'").scalar() == 0
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    finally:
        session.close()


def test_read_only_database(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Protected")
    root = session.library.location.root
    session.close()
    db = root / DATABASE
    before = db.read_bytes()
    db.chmod(0o444)
    try:
        with pytest.raises(LibraryError) as error:
            store.acquire(root)
        assert error.value.problem is Problem.ACCESS
    finally:
        db.chmod(0o666)
    assert db.read_bytes() == before


def test_unexpected_schema_is_rejected(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Unexpected")
    root = session.library.location.root
    session.close()
    with transaction(root / DATABASE, write=True) as conn:
        conn.exec_driver_sql("CREATE TABLE unrelated (id INTEGER)")
    with pytest.raises(LibraryError) as error:
        store.acquire(root)
    assert error.value.problem is Problem.DAMAGED


def test_explicit_transactions(tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch) -> None:
    from makerhub.storage import database

    original = database.connect
    statements: list[str] = []

    def traced(path: Path, *, write: bool = False, isolated: bool = False) -> sqlite3.Connection:
        db = original(path, write=write, isolated=isolated)
        db.set_trace_callback(statements.append)
        return db

    monkeypatch.setattr(database, "connect", traced)
    session = store.acquire(tmp_path, name="Trace")
    session.close()
    assert [s for s in statements if s.startswith("BEGIN")] == ["BEGIN IMMEDIATE", "BEGIN"]
    assert statements.count("COMMIT") == 2
