"""Job-level recipes and shared publishing preserve previous work and history."""

from dataclasses import replace
from pathlib import Path

import pytest

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import SCALE
from makerhub.domain.production import (
    Actuals, Ingredient, MaterialMove, MaterialProfile, Plan, Progress, Step, Use, Work, recipe_draft,
)
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE
from makerhub.storage.inspection import inspect_database
from makerhub.storage.libraries import LibraryStore


def test_private_publish_selected_and_files(store: LibraryStore, tmp_path: Path) -> None:
    session = store.acquire(tmp_path, name="Plans")
    try:
        catalog = session.catalog
        pid = catalog.create(Metadata("Plate")).id
        prod = catalog.production
        lid = catalog.workshop.stock(pid).default
        material = prod.save_material(MaterialProfile("Acrylic", "Sheet", "piece", lid, SCALE))
        source = tmp_path / "plate.svg"
        source.write_bytes(b"first")
        files = catalog.files
        original, = files.import_files(pid, files.review([source]).accepted)
        source.write_bytes(b"updated")
        files.import_files(pid, files.review([source]).accepted, revision_of=original.id)
        pin = next(r for r in prod.pins(pid) if r != original.current.id)
        step = Step("Cut", seconds=120, materials=(Ingredient(material, SCALE),),
                    revisions=(original.current.id,))
        v1 = prod.save_recipe(pid, "Main", (step,))
        plan = Plan(pid, 5, lid, recipe=v1.id, method="calculate")
        jobs = [prod.plan(plan) for _ in range(9)]
        selected, keep, private, started, cancelled, finished, changed, rejects, stale = jobs
        started = prod.transition(started, "start")
        cancelled = prod.transition(cancelled, "cancel")
        rejects = prod.save_progress(Progress(rejects, 0, 1))
        actual = Actuals(5, 0, (Work(v1.steps[0].id, None, 130),))
        record = prod.complete(finished.id, actual)
        updated = replace(step, materials=(Ingredient(material, 2*SCALE),), revisions=(pin,))
        local = prod.preview_recipe(private, "Main", (updated,))
        assert not local.publish and not local.eligible
        local_recipe = prod.apply_recipe(local)
        assert local_recipe.local and prod.recipes(pid) == (v1,)
        assert prod.recipe(v1.id) == v1
        review = prod.preview_recipe(changed, "Main", (updated,), publish=True)
        assert {e.job.id for e in review.eligible} == {selected.id, keep.id, stale.id}
        assert review.current.calculated.total == 1000 and changed.estimate_total == 500
        for invalid in (private, started, cancelled, finished, rejects):
            with pytest.raises(CatalogError):
                prod.apply_recipe(review, (invalid.id,))
        prod.transition(stale, "start")
        with pytest.raises(CatalogError):
            prod.apply_recipe(review, (selected.id, stale.id))
        assert prod.recipes(pid) == (v1,)
        v2 = prod.apply_recipe(review, (selected.id,))
        assert v2.version == 2 and v2.steps[0].seconds == 120
        assert prod.recipe(v1.id).steps[0].revisions == (original.current.id,)
        assert prod.recipes(pid) == (v2, v1)
        results = {j.id: j for j in prod.jobs()}
        for prior in (keep, cancelled, rejects, started):
            assert results[prior.id] == prior
        for prior in (changed, selected):
            assert results[prior.id].recipe == v2.id and results[prior.id].estimate_total == 1000
        assert results[private.id].recipe == local_recipe.id
        assert prod.record(finished.id) == record
        assert prod.recipe(v2.id).steps[0].revisions == (pin,)
        current = prod.save_progress(Progress(results[selected.id], 3, 1))
        v3 = prod.apply_recipe(prod.preview_recipe(current, "Main", (step,), publish=True))
        assert v3.version == 3
        active = next(j for j in prod.jobs() if j.id == current.id)
        assert active.recipe == v3.id and active.accepted == 3
        assert prod.edit(active, replace(Plan.from_job(active), recipe=None)).recipe is None
        assert catalog.workshop.stock(pid).total == 8
        assert source.read_bytes() == b"updated"
        inspect_database(session.library.location.root / DATABASE, session.library.location.library_id, Meter())
    finally:
        session.close()


def test_recipe_from_actual_includes_waste_and_keeps_batch_time(catalog: Catalog) -> None:
    prod = catalog.production
    pid = catalog.create(Metadata("Sign")).id
    lid = catalog.workshop.stock(pid).default
    mid = prod.save_material(MaterialProfile("Resin", "UV", "mL", lid, SCALE))
    prod.post_material(MaterialMove(mid, lid, "opening", 100*SCALE))
    job = prod.plan(Plan(pid, 5, lid))
    uses = (Use(mid, lid, 60*SCALE), Use(mid, lid, 40*SCALE))
    record = prod.complete(job.id, Actuals(4, 1, (Work("", None, 240, "Cure", uses),), note="One reject"))
    draft = recipe_draft(record, prod.resources())
    assert not prod.recipes(pid)
    assert draft.steps == (Step("Production", None, 240, "Cure", (Ingredient(mid, 25*SCALE),)),)
    recipe = prod.save_recipe(pid, draft.name, draft.steps)
    planned = prod.plan(Plan(pid, 2, lid, recipe=recipe.id, method="calculate"))
    assert planned.estimate_total == 5000 and recipe.steps[0].seconds == 240
    assert prod.record(job.id) == record
