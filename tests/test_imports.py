from dataclasses import replace
from pathlib import Path
import _winapi

from PIL import Image
import pytest

from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.imports import Cleanup, Plan, Target, combine, suggest
from makerhub.services.catalog import Catalog
from makerhub.storage.libraries import LibraryStore


def sample(path: Path, data: bytes = b"") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data or str(path).encode())
    return path


def test_names_and_hints() -> None:
    assert Cleanup().apply("01_Velikonoční+vajíčka_4.5mm_v2.1.STL", file=True) == "Velikonoční vajíčka 4.5mm v2.1"
    assert Cleanup().apply("3_mm_plate", file=False) == "3 mm plate"
    assert Cleanup().apply("01_3D_set", file=False) == "3D set"
    assert Cleanup(False, False).apply("01_čaj+Káva.dxf", file=True) == "01_čaj+Káva"
    assert Cleanup(camel=True, capitalize=True).apply("čajČerný.v1", file=False) == "Čaj Černý.v1"
    for path, expected in (("x.3MF", "3D print · FDM"), ("x.stl", "3D printing"),
                           ("FDM/x.obj", "3D print · FDM"), ("3Dprint_SLA/x.stl", "3D print · SLA"),
                           ("x.ctb", "3D print · SLA"), ("x.dxf", "Laser"), ("x.unknown", "")):
        assert suggest((Path(path),))[0] == expected
    assert suggest((Path("a.ctb"), Path("a.svg"))) == ("", ("3D printing", "Laser cutting"))


def test_grouping_and_role_mapping(tmp_path: Path, catalog: Catalog) -> None:
    folder = tmp_path / "Projects"
    files = [sample(folder / "01_Printa" / f"one.{ext}") for ext in ("chitubox", "ctb")]
    files.append(sample(folder / "01_Printa" / "sub" / "two.ctb"))
    service = catalog.imports
    per = service.scan(files, "files")
    assert len(per.groups) == 3 and per.groups[0].same_name
    assert len(combine(per.groups).items) == 3
    group, = service.scan([files[0].parent], "folder").groups
    assert group.name == "Printa" and group.metadata.category == "3D print · SLA"
    assert [i.role for i in group.items] == ["source", "production_ready", "production_ready"]
    assert group.items[-1].relative == "01_Printa/sub/two.ctb"
    sample(folder / "02_Laser" / "x.lbrn2")
    sample(folder / "03_Podtácky" / "more" / "a.ai")
    sample(folder / "03_Podtácky" / "b.cdr")
    sample(folder / "root.pdf")
    (folder / "Empty").mkdir()
    _winapi.CreateJunction(str(folder / "02_Laser"), str(folder / "unsafe"))
    plan = service.scan([folder], "children")
    assert [g.name for g in plan.groups] == ["Printa", "Laser", "Podtácky"]
    assert len(plan.skipped) == 3
    assert catalog.browse().count == 0
    report = service.run(plan)
    assert [r.state for r in report.results] == ["Created"] * 3, report.results
    assert {a.kind for r in report.results for a in catalog.files.list(r.product.id)} == {
        "CHITUBOX", "CTB", "LightBurn", "Illustrator", "CorelDRAW"}
    assert catalog.browse().count == 3


def test_conflicts_and_existing_after_reopen(tmp_path: Path, store: LibraryStore) -> None:
    paths = [sample(tmp_path / name, b"same") for name in ("One.svg", "Two.svg", "Three.svg")]
    session = store.acquire(tmp_path, name="Workshop")
    root = session.library.location.root
    try:
        service = session.catalog.imports
        plan = service.scan(paths, "files")
        assert plan.unresolved == 2
        with pytest.raises(CatalogError, match="matching files"):
            service.run(plan)
        a, b, c = plan.groups
        result = service.run(Plan((a, replace(b, items=(replace(b.items[0], action="allow"),)),
                                   replace(c, items=(replace(c.items[0], action="skip"),)))))
        assert [r.state for r in result.results] == ["Created", "Created", "Skipped"]
        original = result.results[0].product
    finally:
        session.close()
    session = store.acquire(root)
    try:
        catalog = session.catalog
        service = catalog.imports
        plan = service.scan(paths[:1], "files")
        group, = plan.groups
        assert original.display_id in group.same_name and original.display_id in group.items[0].match
        group = replace(group, items=(replace(group.items[0], action="allow"),))
        with pytest.raises(CatalogError, match="separate IDs"):
            service.run(Plan((group,)))
        second, = service.run(Plan((group,), keep_names=True)).results
        assert second.product.id != original.id
        target = Target.from_product(original)
        group, = service.scan([paths[2]], "existing", target=target).groups
        with pytest.raises(CatalogError, match="new products"):
            combine((group,))
        item = replace(group.items[0], action="allow")
        link = replace(group, mode="link", items=(item,), metadata=Metadata("Ignored"))
        saved, = service.run(Plan((link,))).results
        assert saved.product.metadata == original.metadata and saved.product.id == original.id
        assert len(catalog.files.list(original.id)) == 2 and catalog.browse().count == 3
        assert paths[2] in {a.path for a in catalog.files.list(original.id)}
    finally:
        session.close()


def photo_plan(catalog: Catalog, tmp_path: Path, color: str = "red", target: Target | None = None) -> Plan:
    image = tmp_path / (color + ".png")
    Image.new("RGB", (18, 19), color).save(image)
    group, = catalog.imports.scan([image], "existing" if target else "files", target=target).groups
    assert group.items[0].image and catalog.imports.thumbnail(group.items[0], lambda *_: True)
    return Plan((replace(group, items=(replace(group.items[0], photo=True),)),))


def test_gallery_and_transaction(tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch) -> None:
    service = catalog.imports
    plan = photo_plan(catalog, tmp_path)
    assert plan.groups[0].required == (tmp_path / "red.png").stat().st_size * 2
    with pytest.raises(CatalogError, match="Confirm"):
        service.run(plan)
    with monkeypatch.context() as patch:
        def fail(*args):
            raise OSError("Write error after product and attachments")
        patch.setattr(catalog.gallery.records, "commit_in", fail)
        failure = service.run(plan, confirm_images=True)
        assert failure.unfinished and catalog.browse().count == 0
        assert catalog.files.files.interrupted() is None and catalog.gallery.depot.interrupted() is None
    created, = service.run(service.retry(failure), confirm_images=True).results
    assert created.state == "Created", created
    pid = created.product.id
    photo, = catalog.gallery.photos(pid)
    catalog.gallery.change(pid, photo.id, "cover")
    extra = photo_plan(catalog, tmp_path, "blue", Target.from_product(created.product))
    updated, = service.run(extra, confirm_images=True).results
    assert updated.product.cover.id == photo.id and len(catalog.gallery.photos(pid)) == 2
    assert len(catalog.files.list(pid)) == 2


def test_changes_space_and_cancellation(tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch) -> None:
    paths = [sample(tmp_path / f"{n}.dxf") for n in range(4)]
    service = catalog.imports
    plan = service.scan(paths, "files")
    with monkeypatch.context() as patch:
        patch.setattr(service.records, "available", lambda: 1024)
        with pytest.raises(CatalogError, match="space"):
            service.run(plan)
    assert len(service.run(plan, update=lambda *_: False).unfinished) == 4 and catalog.browse().count == 0
    result = service.run(plan, update=lambda done, total, copied, size: done < 1 or copied <= paths[0].stat().st_size*2)
    assert [r.state for r in result.results] == ["Created", "Cancelled", "Pending", "Pending"]
    retry = service.retry(result)
    assert len(retry.groups) == 3
    paths[1].unlink()
    paths[2].write_bytes(b"Changed")
    failure = service.run(retry)
    assert len(failure.unfinished) == 2 and catalog.browse().count == 2
    sample(paths[1])
    assert not service.run(service.retry(failure)).unfinished
    assert catalog.browse().count == 4


@pytest.mark.parametrize("after", [False, True])
def test_interrupt_joint_commit(tmp_path: Path, store: LibraryStore, monkeypatch: pytest.MonkeyPatch,
                                after: bool) -> None:
    session = store.acquire(tmp_path, name="Test")
    root = session.library.location.root
    try:
        service = session.catalog.imports
        commit = service.records.commit
        plan = photo_plan(session.catalog, tmp_path)

        def stop(*args):
            if after:
                commit(*args)
            raise SystemExit

        monkeypatch.setattr(service.records, "commit", stop)
        with pytest.raises(SystemExit):
            service.run(plan, confirm_images=True)
    finally:
        session.close()
    session = store.acquire(root)
    try:
        catalog = session.catalog
        assert catalog.browse().count == int(after)
        assert catalog.files.files.interrupted() is None and catalog.gallery.depot.interrupted() is None
        if after:
            product, = catalog.browse().rows
            assert catalog.cover(product) and len(catalog.files.list(product.id)) == 1
        else:
            # A restart discards the in-memory proposal. Re-scan without touching quarantined bytes.
            fresh = photo_plan(catalog, tmp_path)
            assert catalog.imports.run(fresh, confirm_images=True).results[0].product
    finally:
        session.close()


def test_checked_source_error_and_cancel_within_group(tmp_path: Path, catalog: Catalog) -> None:
    service = catalog.imports
    folder = tmp_path / "01_Sada"
    paths = [sample(folder / n) for n in ("A.step", "B.gcode", "C.pdf", "D.unknown")]
    plan = service.scan([folder], "folder")
    assert [i.role for i in plan.groups[0].items] == ["source", "production_ready", "documentation", "other"]
    cancelled = service.run(plan, update=lambda done, *_: not done)
    assert cancelled.results[0].state == "Cancelled"
    assert catalog.browse().count == 0 and catalog.files.files.interrupted() is None
    paths[1].unlink()
    retry = service.retry(cancelled)
    assert retry.groups[0].items[1].problem and not retry.skipped
    failure = service.run(retry)
    assert failure.results[0].failed_file == paths[1] and catalog.browse().count == 0
    sample(paths[1])
    good = service.retry(failure)
    assert not good.groups[0].items[1].problem
    assert service.run(good).results[0].product


def test_lost_commit_acknowledgement(tmp_path: Path, catalog: Catalog, monkeypatch: pytest.MonkeyPatch) -> None:
    plan = photo_plan(catalog, tmp_path)
    service = catalog.imports
    commit = service.records.commit

    def lost(*args):
        commit(*args)
        raise OSError("Commit response lost")

    monkeypatch.setattr(service.records, "commit", lost)
    saved = service.run(plan, confirm_images=True)
    assert not saved.unfinished and catalog.browse().count == 1
    assert saved.results[0].product.cover is not None
    assert not catalog.gallery.depot.interrupted() and not catalog.files.files.interrupted()
    assert not service.retry(saved).groups


def test_previous_library_and_archived_target(tmp_path: Path, store: LibraryStore) -> None:
    session = store.acquire(tmp_path, name="Test")
    file = sample(tmp_path / "source.dxf")
    try:
        catalog = session.catalog
        target = catalog.create(Metadata("Demo"))
        service = catalog.imports
        plan = service.scan([file], "existing", target=Target.from_product(target))
        catalog.archive(target.id, True)
        with pytest.raises(CatalogError, match="archived"):
            service.run(plan)
    finally:
        session.close()
    with pytest.raises(CatalogError, match="closed|Reopen"):
        service.scan([file], "files")
