from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from makerhub.domain.catalog import PAGE_SIZE, CatalogError, Metadata, Query, View
from makerhub.services.catalog import Catalog
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.libraries import LibraryStore

DETAILS = Metadata(
    "Červený clamp", description="Die Straße", category="Parts", technologies=("CNC", "Laser cutting"),
    collections=("Holiday", "Winter"), tags=("Dílna", "blue", "BLUE"), materials=("PLA", "Pine"),
    status="active", favorite=True, source_url="https://example.test/clamp", author="Jiří",
    license="CC0", notes="First run",
)


def test_create_edit_duplicate_archive_restore(catalog: Catalog) -> None:
    with pytest.raises(CatalogError):
        catalog.create(Metadata("  "))
    first = catalog.create(DETAILS)
    assert first.display_id == "MH-000001"
    assert first.metadata.tags == ("blue", "Dílna")
    edited = catalog.update(first.id, replace(DETAILS, description="Revised", tags=("Only",)))
    assert edited.created_at == first.created_at and edited.updated_at > first.updated_at
    assert edited.number == first.number and edited.metadata.tags == ("Only",)
    second = catalog.duplicate(first.id)
    assert second.metadata == replace(edited.metadata, favorite=False, status="draft")
    assert second.id != first.id and second.number == 2 and second.cover is None
    archived = catalog.archive(first.id, True)
    assert archived.archived_at and archived.metadata.status == "active"
    assert catalog.browse().rows == (second,)
    assert catalog.browse(Query(archive="archived")).rows == (archived,)
    assert catalog.browse(Query(archive="all")).count == 2
    with pytest.raises(CatalogError):
        catalog.update(first.id, Metadata("Revised", category="Uncommitted"))
    assert "Uncommitted" not in dict(catalog.choices())["category"]
    restored = catalog.archive(first.id, False)
    assert restored.id == first.id and restored.metadata == edited.metadata
    assert catalog.favorite(first.id, False).metadata.favorite is False


def test_search_and_filters(catalog: Catalog) -> None:
    first = catalog.create(DETAILS)
    catalog.create(Metadata("100%_clamp", materials=("PETG",), technologies=("CNC",)))
    for expression in ("C\u030cERVENÝ strasse dílna JIŘÍ", "MH-000001", first.id, first.uuid):
        assert catalog.browse(Query(expression)).rows == (first,)
    assert catalog.browse(Query("%_")).count == 1
    assert catalog.browse(Query("clamp x")).count == 0
    picks = (("technology", ("CNC", "3D printing")), ("category", ("parts",)),
             ("collection", ("Holiday",)), ("material", ("pla", "ABS")),
             ("status", ("active",)), ("tag", ("BLUE",)))
    assert catalog.browse(Query("clamp", picks, True)).rows == (first,)
    assert catalog.browse(Query("clamp", (("material", ("PETG",)),), True)).count == 0
    assert catalog.browse(Query("clamp", (("material", ("PETG", "PLA")),))).count == 2
    assert set(dict(catalog.choices())["technology"]) == {"3D printing", "Laser engraving", "Laser cutting", "CNC"}


def test_paging_and_table_parity(catalog: Catalog) -> None:
    products = [catalog.create(Metadata("Same")) for _ in range(PAGE_SIZE + 1)]
    for descending in (True, False):
        view = View(descending=descending)
        first = catalog.browse(view=view)
        assert len(first.rows) == PAGE_SIZE and first.next_cursor
        last = catalog.browse(view=view, after=first.next_cursor)
        assert not last.next_cursor
        assert [p.id for p in (*first.rows, *last.rows)] == sorted(p.id for p in products)
        assert first == catalog.browse(view=replace(view, mode="table"))
    assert catalog.browse(view=View(sort="number", descending=True)).rows[0] == products[-1]


def test_catalog_is_local_and_identity_is_immutable(store: LibraryStore, tmp_path: Path) -> None:
    session = store.acquire(tmp_path, name="A")
    root, catalog = session.library.location.root, session.catalog
    product = catalog.create(DETAILS)
    view = View("table", "number", True, (("name", 250),))
    catalog.remember(view)
    with pytest.raises(IntegrityError), transaction(root / DATABASE, write=True) as db:
        db.exec_driver_sql("UPDATE product SET number=9")
    with pytest.raises(IntegrityError, match="ck_product_status"), transaction(root / DATABASE, write=True) as db:
        db.exec_driver_sql("UPDATE product SET status='unknown'")
    session.close()
    with pytest.raises(CatalogError):
        catalog.create(DETAILS)
    other = store.acquire(tmp_path, name="B")
    assert other.catalog.browse().count == 0 and other.catalog.preferences() == View()
    other.close()
    session = store.acquire(root)
    assert session.catalog.preferences() == view and session.catalog.get(product.id) == product
    session.close()
