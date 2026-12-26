import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from makerhub.domain.assets import Cancelled
from makerhub.domain.catalog import CatalogError, Metadata
from makerhub.domain.costing import Costs, Currency
from makerhub.domain.inventory import Movement
from makerhub.domain.production import MaterialMove, MaterialProfile
from makerhub.domain.reports import Kind, Report, Request, Table
from makerhub.domain.sales import Sale, SaleLine
from makerhub.services.catalog import Catalog


def sales(catalog: Catalog) -> Report:
    shop = catalog.workshop
    unit = Currency("KWD", 3)
    shop.set_currency(unit)
    pid = catalog.create(Metadata('=Žlutá, "A"')).id
    lid = shop.location("+Outlet")
    shop.post(Movement(pid, lid, "opening", 2))
    shop.save_costs(pid, Costs(unit, manual=2000))
    sale = catalog.sales.post(Sale((SaleLine(pid, lid, 2, 3005, 1),), date(2026, 1, 31),
                                   "@SUM(A1)", 'detail, "1"\nnext'))
    catalog.sales.post(sale.reverse(day=date(2026, 2, 1), reference=" \t-3", note="=2+2"))
    return catalog.reports.run(Request(Kind.SALES))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_exports_match_displayed_snapshot_not_later_sales(catalog: Catalog, tmp_path: Path) -> None:
    report = sales(catalog)
    another = catalog.create(Metadata("Another")).id
    lid = catalog.workshop.stock(another).default
    catalog.workshop.post(Movement(another, lid, "opening", 1))
    catalog.sales.post(Sale((SaleLine(another, lid, 1, 2000),)))
    outputs = catalog.files.exports
    path = tmp_path / "výsledky.CSV"
    outputs.report(path, report)
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    refund, sale = read_csv(path)
    assert (sale["Product"], sale["Location"]) == ('\'=Žlutá, "A"', "'+Outlet")
    assert sale["Reference"] == "'@SUM(A1)" and sale["Note"] == 'detail, "1"\nnext'
    assert refund["Note"] == "'=2+2" and refund["Reference"] == "' \t-3"
    assert (refund["Revenue"], refund["Est. margin"]) == ("-6.009", "-2.009")
    assert (refund["Pieces"], refund["Unit"], refund["Currency"]) == ("-2", "pieces", "KWD")
    path = tmp_path / "výsledky.xlsx"
    outputs.report(path, report)
    book = load_workbook(path)
    sheet = book.active
    assert sheet.freeze_panes == "B2" and sheet.auto_filter.ref.endswith("3")
    headers, refund, sale = sheet.rows
    assert not any(c.data_type == "f" or c.hyperlink for c in (*refund, *sale))
    fields = {k.value: v for k, v in zip(headers, refund, strict=True)}
    assert fields["Date"].value.date() == date(2026, 2, 1)
    assert fields["Note"].data_type == "s" and fields["Note"].value == "=2+2"
    assert fields["Product"].value == '=Žlutá, "A"' and fields["Location"].value == "+Outlet"
    assert fields["Revenue"].data_type == "n" and fields["Revenue"].value == -6.009
    assert fields["Revenue"].number_format == "#,##0.000" and fields["Currency"].value == "KWD"
    book.close()
    with ZipFile(path) as archive:
        assert b"<f>" not in archive.read("xl/worksheets/sheet1.xml")


def test_formula_prefixes_error_text_unknowns_and_precision(catalog: Catalog, tmp_path: Path) -> None:
    risky = ("=1", "+1", "-1", "@test", "\rX", "\tX", "\nX", "  =1", "\ufeff\u200b+1", "＝1", "＠1")
    plain = ("#N/A", "žluťoučký", 'x,"=2', "2+3")
    values = (*risky, *plain, None, -20, Decimal("-0.125"), 987654321012345678)
    data = Table(("Value",), tuple((v,) for v in values))
    snapshot = replace(catalog.reports.run(Request(Kind.USE)), table=data)
    paths = tmp_path / "test.csv", tmp_path / "test.xlsx"
    for path in paths:
        catalog.files.exports.report(path, snapshot)
    items = [r["Value"] for r in read_csv(paths[0])]
    assert items == [*("'" + v for v in risky), *plain, "Unknown", "-20", "-0.125", "987654321012345678"]
    book = load_workbook(paths[1])
    cells = book.active["A"][1:]
    assert all(c.data_type == "s" for c in cells[:-3])
    lines = [text.replace("\r", "\n") for text in risky]
    assert [c.value for c in cells] == [*lines, *plain, "Unknown", -20, -0.125, "987654321012345678"]
    book.close()


def test_daily_and_current_material_units_and_empty_sheet(catalog: Catalog, tmp_path: Path) -> None:
    export = catalog.files.exports.report
    empty = tmp_path / "empty.xlsx"
    export(empty, catalog.reports.run(Request(Kind.STOCK)))
    book = load_workbook(empty)
    assert book.active.max_row == 1
    book.close()
    lid = catalog.workshop.location("Bench")
    mid = catalog.production.save_material(MaterialProfile("Sklo", "Sheet", "m²", lid))
    catalog.production.post_material(MaterialMove(mid, lid, "opening", 123456))
    catalog.production.post_material(MaterialMove(mid, lid, "use", -123455))
    path = tmp_path / "area.csv"
    export(path, catalog.reports.run(Request(Kind.USE, daily=True)))
    use, = read_csv(path)
    assert use["Unit"] == "mm²" and use["Used"] == "0.123455"
    path = tmp_path / "glass.xlsx"
    export(path, catalog.reports.run(Request(Kind.MATERIALS)))
    book = load_workbook(path)
    assert book.active["D2"].value == 1e-12 and book.active["E2"].value == "m²"
    book.close()


@pytest.mark.parametrize("ext", [".csv", ".xlsx"])
def test_export_protects_files_and_links_and_cancels(catalog: Catalog, tmp_path: Path, ext: str) -> None:
    snapshot = sales(catalog)
    files = catalog.files
    export = files.exports.report
    path = tmp_path / ("export" + ext)
    for cancel_at in (0, 3):
        with pytest.raises(Cancelled):
            export(path, snapshot, lambda done, total: done != cancel_at)
        assert not path.exists() and not list(tmp_path.glob(".makerhub-*.tmp"))
    with pytest.raises(CatalogError):
        export(tmp_path / "Catalog" / path.name, snapshot)
    with pytest.raises(CatalogError):
        export(path.with_suffix(".xls"), snapshot)
    path.write_bytes(b"existing")
    with pytest.raises(CatalogError, match="already exists"):
        export(path, snapshot)
    assert path.read_bytes() == b"existing"
    pid = catalog.create(Metadata("Linked")).id
    files.import_files(pid, files.review([path]).accepted, mode="link")
    path.rename(path.with_suffix(".old"))
    with pytest.raises(CatalogError, match="link"):
        export(path, snapshot)
    catalog.close()
    with pytest.raises(CatalogError, match="closed"):
        export(path, snapshot)
    assert not path.exists()


@pytest.mark.parametrize("text", ["long" * 8192, "control\x01"])
def test_no_silent_xlsx_truncation(catalog: Catalog, tmp_path: Path, text: str) -> None:
    snapshot = replace(catalog.reports.run(Request(Kind.USE)), table=Table(("Note",), ((text,),)))
    with pytest.raises(CatalogError, match="CSV"):
        catalog.files.exports.report(tmp_path / "notes.xlsx", snapshot)
    assert not (tmp_path / "notes.xlsx").exists() and not list(tmp_path.glob(".makerhub-*.tmp"))
    catalog.files.exports.report(tmp_path / "notes.csv", snapshot)
    assert read_csv(tmp_path / "notes.csv")[0]["Note"] == text
