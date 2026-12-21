"""Optional backup timing with synthetic originals. No speed threshold in the test suite."""

from pathlib import Path
from time import perf_counter

from makerhub.domain.catalog import Metadata
from makerhub.domain.models import Preferences, Theme
from makerhub.services.backups import Recovery
from makerhub.services.library import LibraryManager, Request
from makerhub.storage.backups import Backups
from makerhub.storage.libraries import LibraryStore
from makerhub.storage.profile import Profile


def test_transfer_times(tmp_path: Path, store: LibraryStore, manager: LibraryManager) -> None:
    manager.activate(Request(tmp_path, "Timing"))
    pid = manager.catalog.create(Metadata("Sample")).id
    folder = tmp_path / "Input"
    folder.mkdir()
    for i in range(16):
        (folder / f"drawing-{i}.step").write_bytes(bytes([i]) * (4 * 1024**2))
    files = manager.catalog.files
    files.import_files(pid, files.review([folder]).accepted)
    profile = Profile(tmp_path / "profile")
    service = Recovery(manager, Backups(store.folders, profile.path.parent), profile)
    summary = service.review()
    start = perf_counter()
    backup = service.backup(summary, tmp_path, Theme.SYSTEM)
    created = perf_counter()
    package = service.inspect(backup.path)
    verified = perf_counter()
    plan = service.plan(backup.path, package, tmp_path, "Restored", tmp_path)
    prepared = perf_counter()
    result = service.restore(plan, Preferences())
    switched = perf_counter()
    assert result.safety.is_file() and len(package.contents.files) == 16
    assert service.review().contents == summary.contents
    print(f"64 MiB across 16 managed revisions. Create and verify {created - start:.2f} s, "
          f"inspect {verified - created:.2f} s, restore including safety and switch {switched - prepared:.2f} s.")
