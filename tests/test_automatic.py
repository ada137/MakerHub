"""Automatic backup integration against synthetic libraries in temporary Windows folders."""


from datetime import date, datetime, time, timedelta, timezone
import hashlib
import os
from pathlib import Path
import shutil
import _winapi
from zipfile import ZipFile

import pytest

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.models import Preferences, Theme
from makerhub.domain.schedules import Issue, Policy, Schedule
from makerhub.services.automatic import AutomaticBackups
from makerhub.services.backups import Recovery
from makerhub.services.library import LibraryManager, Request
from makerhub.storage import archive, automatic, backups
from makerhub.storage.automatic import AutomaticFiles
from makerhub.storage.backups import Backups, directory_id
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Profile

START = datetime(2026, 3, 27, 17, 59, tzinfo=timezone(timedelta(hours=1)))


@pytest.fixture
def auto(manager: LibraryManager, store: LibraryStore, tmp_path: Path) -> AutomaticBackups:
    manager.activate(Request(tmp_path, "Catalog"))
    manager.catalog.create(Metadata("Červený drak"))
    profile = Profile(tmp_path / "profile")
    assert profile.save(Preferences(Theme.DARK, manager.current.location))
    packages = Backups(store.folders, profile.path.parent)
    return AutomaticBackups(Recovery(manager, packages, profile), AutomaticFiles(packages), lambda: START)


def enable(auto: AutomaticBackups, root: Path, keep: int = 7) -> Schedule:
    return auto.configure(auto.select(root), Policy(keep=keep), auto.status())


def run(auto: AutomaticBackups, state: Schedule) -> Schedule:
    return auto.run(state, Theme.DARK, force=True)


def newest(state: Schedule) -> Path:
    return state.target.folder / state.copies[0].name


def test_disabled_and_confirmed_slot_catch_up_and_restart(auto: AutomaticBackups, tmp_path: Path) -> None:
    assert auto.status() is None
    target = auto.select(tmp_path)
    assert not target.folder.exists()
    before = auto.configure(target, Policy(), None)
    assert before.next_run == datetime(2026, 3, 27, 18)
    assert auto.run(before, Theme.DARK) == before
    assert not list(target.folder.glob("*.mhbackup"))
    now = START + timedelta(minutes=1)
    auto.clock = lambda: now
    first = auto.run(before, Theme.DARK)
    assert first.issue == Issue.NONE and first.verified == first.attempt == now
    package = auto.recovery.inspect(newest(first))
    assert package.kind == "automatic" and package.theme == Theme.DARK
    assert auto.recovery.latest() == ""
    assert auto.status() == first == auto.run(first, Theme.DARK)
    with pytest.raises(CatalogError, match="changed"):
        auto.run(before, Theme.DARK)
    # Reopen the same physical library with a fresh scheduler after several missed dates.
    manager = auto.recovery.manager
    manager.close()
    manager.activate(Request(tmp_path / "Catalog"))
    now = START + timedelta(days=5)
    resumed = AutomaticBackups(auto.recovery, AutomaticFiles(auto.recovery.packages), lambda: now)
    assert resumed.status() == first
    second = resumed.run(first, Theme.LIGHT)
    assert second.through == now.date() - timedelta(days=1) and len(second.copies) == 2
    assert not second.due(now) and second.due(now + timedelta(minutes=1))
    now -= timedelta(days=3)
    assert resumed.run(second, Theme.LIGHT) == second
    paused = resumed.disable(second)
    assert not paused.due(now + timedelta(days=100))
    with pytest.raises(CatalogError):
        run(resumed, paused)
    now += timedelta(days=10)
    again = resumed.configure(target, Policy(time(9), 3), paused)
    assert not again.due(now) and len(again.copies) == 2


def test_dst_clock_skip_and_repeated_hour(auto: AutomaticBackups, tmp_path: Path) -> None:
    policy = Policy(time(2, 30))
    auto.clock = lambda: datetime(2026, 3, 29, 1, 59, tzinfo=timezone(timedelta(hours=1)))
    state = auto.configure(auto.select(tmp_path), policy, None)
    assert state.due(datetime(2026, 3, 29, 3, 1, tzinfo=timezone(timedelta(hours=2))))
    auto.clock = lambda: datetime(2026, 10, 25, 2, 31, tzinfo=timezone(timedelta(hours=2)))
    state = auto.run(state, Theme.DARK)
    assert state.through == date(2026, 10, 25)
    assert not state.due(datetime(2026, 10, 25, 2, 32, tzinfo=timezone(timedelta(hours=1))))
    assert not state.due(datetime(2026, 10, 25, 2, 5))
    for keep in (True, 0, -1, 4.5):
        with pytest.raises(CatalogError):
            Policy(keep=keep)


def test_retention_is_inventory_based_and_manual_receipts_stay_independent(
    auto: AutomaticBackups, tmp_path: Path,
) -> None:
    state = run(auto, enable(auto, tmp_path, 2))
    folder = state.target.folder
    old = newest(state)
    assert state.copies[0].digest == hashlib.sha256(old.read_bytes()).hexdigest()
    manual = auto.recovery.backup(auto.recovery.review(), folder, Theme.LIGHT).path
    latest = auto.recovery.latest()
    safety = auto.recovery.packages.create(auto.recovery.review(), folder, Theme.LIGHT, Meter(),
                                           safety_id=directory_id(folder)).path
    other = folder / ("MakerHub-automatic-20260401T000000Z-" + "7"*32 + ".mhbackup")
    shutil.copyfile(old, other)
    partial = folder / ".makerhub-fixture.partial"
    partial.write_bytes(b"partial")
    protected = {p: p.read_bytes() for p in (manual, safety, other, partial)}
    second = run(auto, state)
    assert second.issue == Issue.NONE and old.exists()
    third = run(auto, second)
    assert third.issue == Issue.NONE and not old.exists()
    assert len(third.copies) == 2 and newest(second).exists() and newest(third).exists()
    assert all(path.read_bytes() == data for path, data in protected.items())
    assert auto.recovery.latest() == latest and latest
    # Lowering the limit alone or changing folders must never delete anything.
    few = auto.configure(third.target, Policy(keep=1), third)
    assert newest(second).exists()
    fourth = run(auto, few)
    assert fourth.issue == Issue.NONE and len(fourth.copies) == 1
    assert not newest(second).exists() and not newest(third).exists()
    fresh = enable(auto, tmp_path, 1)
    assert fresh.target != few.target and not fresh.copies and newest(fourth).exists()
    assert run(auto, fresh).issue == Issue.NONE and newest(fourth).exists()


@pytest.mark.parametrize("change", ["altered", "replaced", "hardlink", "library_link", "missing", "locked"])
def test_unproven_copies_remain_protected(auto: AutomaticBackups, tmp_path: Path, change: str,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    old = newest(first)
    before = old.read_bytes()
    if change == "altered":
        old.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))
    elif change == "replaced":
        old.rename(tmp_path / "previous.mhbackup")
        old.write_bytes(before)
    elif change == "hardlink":
        (tmp_path / "other-name").hardlink_to(old)
    elif change == "library_link":
        catalog = auto.recovery.manager.catalog
        pid = catalog.browse().rows[0].id
        files = catalog.files
        linked, = files.import_files(pid, files.review([old]).accepted, mode="link")
        files.classify(pid, linked.id, linked.role, archived=True)
    elif change == "missing":
        old.rename(tmp_path / "relocated.mhbackup")
    else:
        def refuse(*args: object) -> None:
            raise OSError("file locked")

        monkeypatch.setattr(automatic, "discard", refuse)
    proof = old.read_bytes() if old.exists() else None
    status = run(auto, first)
    assert status.issue == Issue.RETENTION and status.verified
    assert newest(status).exists() and auto.status() == status
    assert (old.read_bytes() if old.exists() else None) == proof


def test_pin_file_during_deletion(auto: AutomaticBackups, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    old = newest(first)
    attempts = []
    digest = automatic.package_hash

    def race(handle, meter):
        if not os.path.samestat(old.lstat(), os.fstat(handle.fileno())):
            return digest(handle, meter)
        with pytest.raises(OSError):
            old.rename(tmp_path / "swap")
        with pytest.raises(OSError):
            old.parent.rename(tmp_path / "other")
        attempts.append(True)
        return digest(handle, meter)

    monkeypatch.setattr(automatic, "package_hash", race)
    assert run(auto, first).issue == Issue.NONE and attempts
    assert not old.exists()


@pytest.mark.parametrize("change", ["unavailable", "junction", "cloned", "marker"])
def test_changed_folder_never_inherits_access(auto: AutomaticBackups, tmp_path: Path, change: str) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    folder = first.target.folder
    if change == "marker":
        (folder / ".makerhub-automatic.json").write_text("{}", encoding="utf-8")
        original = folder
    else:
        original = folder.rename(tmp_path / "original")
        if change == "junction":
            _winapi.CreateJunction(str(original), str(folder))
        elif change == "cloned":
            shutil.copytree(original, folder)
    try:
        failed = run(auto, first)
        assert failed.issue == Issue.DESTINATION and failed.verified == first.verified
        assert failed.copies == first.copies
        assert len(list(original.glob("*.mhbackup"))) == 1
        if change == "cloned":
            assert len(list(folder.glob("*.mhbackup"))) == 1
        if change == "unavailable":
            assert not folder.exists()
        assert not auto.disable(failed).enabled
    finally:
        if change == "junction":
            folder.rmdir()


def test_enrollment_rejects_bad_parents_and_swaps(auto: AutomaticBackups, tmp_path: Path) -> None:
    for folder in (tmp_path / "Catalog", tmp_path / "OneDrive", Path("relative"), Path(r"\\server\backup")):
        with pytest.raises(CatalogError):
            auto.select(folder)
    parent = tmp_path / "chosen"
    parent.mkdir()
    target = auto.select(parent)
    parent.rename(tmp_path / "before")
    parent.mkdir()
    with pytest.raises(CatalogError):
        auto.configure(target, Policy(), None)
    assert auto.status() is None and not list(parent.iterdir())


@pytest.mark.parametrize("failure", ["space", "corrupt", "cancel", "io"])
def test_failed_attempt_does_not_prune_or_repeat(auto: AutomaticBackups, tmp_path: Path,
                                                monkeypatch: pytest.MonkeyPatch, failure: str) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    folder = first.target.folder
    auto.clock = lambda: START + timedelta(minutes=3)
    write = archive.write

    def broken(handle, *args):
        if failure == "io":
            raise OSError("external error")
        token = write(handle, *args)
        handle.truncate(64)
        return token

    expected = Issue.BACKUP
    with monkeypatch.context() as patch:
        if failure == "space":
            def full(*args: object) -> None:
                raise backups.InsufficientSpace("Full")

            patch.setattr(backups, "_space", full)
            expected = Issue.SPACE
        elif failure == "cancel":
            expected = Issue.CANCELLED
        else:
            patch.setattr(archive, "write", broken)
        failed = auto.run(first, Theme.LIGHT, lambda *args: failure != "cancel")
    assert failed.issue == expected and failed.attempt > first.attempt
    assert failed.verified == first.verified and failed.copies == first.copies
    assert not list(folder.glob("*.partial")) and list(folder.glob("*.mhbackup")) == [newest(first)]
    assert auto.run(failed, Theme.LIGHT) == failed
    retry = run(auto, failed)
    assert retry.issue == Issue.NONE and not newest(first).exists()


def test_claim_survives_interruption_and_missing_receipt_blocks_retention(
    auto: AutomaticBackups, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    auto.clock = lambda: START + timedelta(hours=1)
    records = auto.files.records
    save = records.save

    def interrupt(library, state, previous):
        if state.verified != first.verified:
            raise OSError("profile unavailable")
        save(library, state, previous)

    monkeypatch.setattr(records, "save", interrupt)
    with pytest.raises(CatalogError, match="save"):
        auto.run(first, Theme.DARK)
    pending = auto.status()
    assert pending.issue == Issue.INTERRUPTED and pending.verified == first.verified
    assert not pending.due(auto.clock()) and newest(first).exists()
    assert len(list(first.target.folder.glob("*.mhbackup"))) == 2


def test_damaged_record_never_triggers_cleanup(auto: AutomaticBackups, tmp_path: Path) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    record, = (tmp_path / "profile").glob("automatic-*.json")
    record.write_text(record.read_text().replace('"keep": 1', '"keep": 2'), encoding="utf-8")
    with pytest.raises(CatalogError, match="damaged"):
        run(auto, first)
    assert newest(first).exists()


def test_copied_profile_moved_library_and_other_session_have_no_authority(auto: AutomaticBackups, tmp_path: Path) -> None:
    state = run(auto, enable(auto, tmp_path, 1))
    other = tmp_path / "other installation"
    other.mkdir()
    record, = (tmp_path / "profile").glob("automatic-*.json")
    shutil.copyfile(record, other / record.name)
    separate = AutomaticBackups(auto.recovery, AutomaticFiles(Backups(auto.files.packages.folders, other)))
    assert separate.status() is None
    manager = auto.recovery.manager
    manager.close()
    moved = (tmp_path / "Catalog").rename(tmp_path / "Moved")
    manager.activate(Request(moved))
    assert auto.status() is None
    with pytest.raises(CatalogError, match="changed"):
        run(auto, state)
    manager.close()
    shutil.copytree(moved, tmp_path / "Catalog")
    manager.activate(Request(tmp_path / "Catalog"))
    assert auto.status() is None and newest(state).exists()


def test_automatic_restore_has_no_schedule_and_requires_safety(auto: AutomaticBackups, tmp_path: Path) -> None:
    state = run(auto, enable(auto, tmp_path, 1))
    source = newest(state)
    recovery = auto.recovery
    original = recovery.manager.current
    with ZipFile(source) as package:
        assert not any("automatic" in name or "schedule" in name for name in package.namelist())
    broken = tmp_path / "bad.mhbackup"
    broken.write_bytes(source.read_bytes()[:-25])
    with pytest.raises(CatalogError):
        recovery.inspect(broken)
    inspected = recovery.inspect(source)
    with pytest.raises(CatalogError, match="safety"):
        recovery.plan(source, inspected, tmp_path, "After")
    plan = recovery.plan(source, inspected, tmp_path, "After", tmp_path)
    result = recovery.restore(plan, Preferences(Theme.LIGHT, original.location))
    assert recovery.inspect(result.safety).kind == "safety"
    assert result.library.location.library_id == original.location.library_id
    assert auto.status() is None and recovery.review().contents == inspected.contents
    assert not list(tmp_path.glob(".makerhub-restore-*"))
    with pytest.raises(CatalogError):
        run(auto, state)
    restored = run(auto, enable(auto, tmp_path, 1))
    assert restored.target.owner != state.target.owner
    recovery.manager.activate(Request(original.location.root))
    assert auto.status() == state and source.exists()


def test_corruption_after_publication_stops_cleanup(auto: AutomaticBackups, tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    first = run(auto, enable(auto, tmp_path, 1))
    normal = auto.files.retire

    def change(library, state, links, meter):
        path = newest(state)
        data = path.read_bytes()
        path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        normal(library, state, links, meter)

    monkeypatch.setattr(auto.files, "retire", change)
    result = run(auto, first)
    assert result.issue == Issue.RETENTION
    assert auto.recovery.inspect(newest(first)).kind == "automatic"


def test_automatic_contents_include_revisions_and_exclude_link_bytes(auto: AutomaticBackups, tmp_path: Path) -> None:
    catalog = auto.recovery.manager.catalog
    pid = catalog.browse().rows[0].id
    source = tmp_path / "test.gcode"
    files = catalog.files
    source.write_bytes(b"first managed revision")
    asset, = files.import_files(pid, files.review([source]).accepted)
    source.write_bytes(b"second managed revision")
    files.import_files(pid, files.review([source]).accepted, revision_of=asset.id)
    source.write_bytes(b"external bytes excluded")
    files.import_files(pid, files.review([source]).accepted, mode="link")
    result = run(auto, enable(auto, tmp_path))
    path = newest(result)
    package = auto.recovery.inspect(path)
    assert len(package.contents.files) == 2 and len(package.contents.links) == 1
    assert source.read_bytes() not in path.read_bytes()
    source.rename(tmp_path / "not here.gcode")
    assert run(auto, result).issue == Issue.NONE
