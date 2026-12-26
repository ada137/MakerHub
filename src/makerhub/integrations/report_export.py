"""Encode a displayed report without re-querying or inferring types from user input."""

from collections.abc import Callable, Iterator
import csv
from datetime import date
from decimal import Decimal
from io import BytesIO, StringIO
import re
import unicodedata

from makerhub.domain.assets import Cancelled
from makerhub.domain.catalog import CatalogError
from makerhub.domain.reports import MONEY, Cell, Report, Row

type Progress = Callable[[int, int], bool]


def _csv_value(value: Cell) -> Cell:
    if value is None:
        return "Unknown"
    if isinstance(value, str):
        # Inspect a normalized prefix, but always deliver the original spelling.
        for char in unicodedata.normalize("NFKC", value):
            if char in "=+-@\t\r\n":
                return "'" + value
            if not char.isspace() and unicodedata.category(char) not in {"Cc", "Cf"}:
                break
    return value


def _csv(rows: Iterator[Row]) -> Iterator[bytes]:
    buffer = StringIO(newline="")
    writer = csv.writer(buffer, quoting=csv.QUOTE_NONNUMERIC)
    buffer.write("\ufeff")
    for row in rows:
        writer.writerow(map(_csv_value, row))
        if buffer.tell() >= 65536:
            yield buffer.getvalue().encode("utf-8")
            buffer.seek(0)
            buffer.truncate()
    if buffer.tell():
        yield buffer.getvalue().encode("utf-8")


_ILLEGAL_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


def _excel_value(value: Cell) -> Cell:
    if value is None:
        return "Unknown"
    if isinstance(value, str):
        if len(value.encode("utf-16-le")) > 2*32767 or _ILLEGAL_XML.search(value):
            raise CatalogError("A text field exceeds Excel's limits. Export CSV to keep the full text.")
        # Excel uses LF for in-cell line breaks. Avoid doubling CRLF in XML readers.
        return value.replace("\r\n", "\n").replace("\r", "\n")
    if isinstance(value, (int, Decimal)):
        # Excel only retains 15 significant digits in a numeric cell.
        digits = format(value, "f") if isinstance(value, Decimal) else str(value)
        if len(digits.lstrip("-").replace(".", "").lstrip("0")) > 15:
            return digits
    if isinstance(value, date) and value.year < 1900:
        return value.isoformat()
    return value


def _xlsx(report: Report, rows: Iterator[Row]) -> Iterator[bytes]:
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    count = len(report.table.rows) + 1
    if count > 1048576:
        raise CatalogError("Too many rows for Excel. Narrow the date range or export CSV.")
    book = Workbook(write_only=True)
    sheet = book.create_sheet(report.request.kind.value)
    sheet.freeze_panes = "B2"
    headers = report.table.headers
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{count}"
    for i, title in enumerate(headers, 1):
        wide = title in ("Material", "Product", "Reference", "Recipe", "Note", "First item")
        sheet.column_dimensions[get_column_letter(i)].width = 38 if wide or title.endswith(" ID") else 19
    sheet.row_dimensions[1].height = 23
    font = Font(name="Calibri", bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="195F71")
    places = report.currency.digits
    cash = "#,##0" + ("." + "0"*places if places else "")

    def cell(title: str, value: Cell, *, heading: bool = False):
        safe = _excel_value(value)
        result = WriteOnlyCell(sheet, value=safe)
        if isinstance(safe, str):
            # Override openpyxl's automatic formula and error detection.
            result.data_type = "s"
        elif isinstance(safe, date):
            result.number_format = "yyyy-mm-dd"
        elif title in MONEY:
            result.number_format = cash
        elif isinstance(safe, Decimal):
            result.number_format = "#,##0.############" if safe % 1 else "#,##0"
        if heading:
            result.font, result.fill = font, fill
        return result

    output = BytesIO()
    try:
        sheet.append([cell(h, h, heading=True) for h in headers])
        for row in rows:
            sheet.append([cell(h, v) for h, v in zip(headers, row, strict=True)])
    finally:
        # Finalizing the write-only sheet also releases its temporary XML on cancellation.
        book.save(output)
    yield output.getvalue()


def encode(report: Report, extension: str, advance: Progress) -> Iterator[bytes]:
    def rows() -> Iterator[Row]:
        total = len(report.table.rows)
        if extension == ".csv":
            yield report.table.headers
        for i, row in enumerate(report.table.rows):
            if i % 128 == 0 and not advance(i, total + 1):
                raise Cancelled("Export cancelled.")
            yield row

    if extension == ".csv":
        yield from _csv(rows())
    elif extension == ".xlsx":
        yield from _xlsx(report, rows())
    else:
        raise CatalogError("Choose CSV or XLSX.")
