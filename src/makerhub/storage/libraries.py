import sqlite3
import time
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

from alembic.util.exc import CommandError
from sqlalchemy.exc import SQLAlchemyError

from makerhub.domain.backup import SUPPORTED
from makerhub.domain.models import Library, LibraryError, Location, Problem, UpgradeRequired
from makerhub.integrations.preview_process import process
from makerhub.integrations.shell import WindowsShell
from makerhub.integrations.windows import LocalFolders, exclusive_lock, regular_file, validate_name
from makerhub.services.attachments import Attachments
from makerhub.services.catalog import Catalog
from makerhub.services.gallery import Gallery
from makerhub.services.imports import Imports
from makerhub.services.previews import Previews
from makerhub.services.production import Production
from makerhub.services.reports import Reports
from makerhub.services.sales import Sales
from makerhub.services.workshop import Workshop
from makerhub.storage import recovery
from makerhub.storage.asset_files import AssetFiles
from makerhub.storage.assets import AssetRecords
from makerhub.storage.catalog import Products
from makerhub.storage.costing import CostRecords
from makerhub.storage.database import DATABASE, Schema
from makerhub.storage.delivery import Delivery, Shell
from makerhub.storage.files import read_record, write_record
from makerhub.storage.image_files import ImageFiles
from makerhub.storage.imports import ImportRecords
from makerhub.storage.inventory import Ledger
from makerhub.storage.photos import PhotoRecords
from makerhub.storage.preview_files import PreviewFiles
from makerhub.storage.production import ProductionRecords
from makerhub.storage.reports import ReportRecords
from makerhub.storage.sales import SalesRecords
from makerhub.storage.transfers import Receipts

MARKER = "makerhub.json"
PENDING = "creation.pending"


@dataclass
class Session:
    library: Library
    resources: ExitStack
    catalog: Catalog

    def close(self) -> None:
        self.catalog.close()
        self.resources.close()


def _location(root: Path, marker: Path) -> Location:
    try:
        data = read_record(marker)
        if data.get("format") != "MakerHub" or data.get("layout") != 1:
            raise LibraryError(Problem.VERSION)
        identity = UUID(hex=str(data["library_id"]))
        if data["library_id"] != identity.hex:
            raise LibraryError(Problem.IDENTITY)
    except (KeyError, ValueError, RecursionError) as exc:
        raise LibraryError(Problem.UNRECOGNIZED) from exc
    return Location(root, identity)


def _error(exc: Exception) -> Problem:
    if isinstance(exc, FileExistsError):
        return Problem.EXISTS
    if isinstance(exc, FileNotFoundError):
        return Problem.MISSING
    if isinstance(exc, PermissionError):
        return Problem.ACCESS
    if isinstance(exc, (sqlite3.Error, SQLAlchemyError, CommandError)):
        cause = getattr(exc, "orig", exc)
        code = getattr(cause, "sqlite_errorcode", 0) & 255
        if code in {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}:
            return Problem.BUSY
        if code in {sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_READONLY, sqlite3.SQLITE_FULL}:
            return Problem.ACCESS
        return Problem.DAMAGED
    return Problem.IO


class LibraryStore:
    def __init__(self, folders: LocalFolders, schema: Schema,
                 now_ns: Callable[[], int] = time.time_ns, *, profile: Path | None = None,
                 shell: Shell | None = None) -> None:
        self.folders = folders
        self.shell = shell or WindowsShell()
        self.profile = profile
        self.schema = schema
        self.now_ns = now_ns

    def acquire(self, path: Path, *, name: str | None = None, expected: UUID | None = None,
                approved: Library | None = None) -> Session:
        try:
            with ExitStack() as stack:
                if name is not None:
                    validate_name(name)
                    with self.folders.guard(path, parent=True) as parent:
                        path = parent / name
                        self.folders.check_destination(path)
                        path.mkdir()
                        root = stack.enter_context(self.folders.guard(path))
                    stack.enter_context(exclusive_lock(root, creating=True))
                    library = self._initialize(root)
                else:
                    root = stack.enter_context(self.folders.guard(path))
                    if not regular_file(root / MARKER):
                        if regular_file(root / PENDING):
                            raise LibraryError(Problem.INCOMPLETE)
                        raise LibraryError(Problem.UNRECOGNIZED)
                    stack.enter_context(exclusive_lock(root))
                    library = self._open(root, expected, approved)
                receipts = Receipts(self.profile, library.location.library_id.hex)
                depot = AssetFiles(root, receipts)
                previews = Previews(PreviewFiles(depot), process)
                attachments = AssetRecords(root, self.now_ns)
                files = Attachments(attachments, depot, Delivery(depot, self.shell), previews)
                if library.revision in ("0003_files", *SUPPORTED):
                    files.recover()
                images = PhotoRecords(root, self.now_ns)
                gallery = Gallery(images, ImageFiles(root, receipts))
                gallery.recover()
                workshop = Workshop(Ledger(root, self.now_ns), CostRecords(root, self.now_ns))
                products = Products(root, self.now_ns)
                imports = Imports(ImportRecords(products, attachments, images), files, gallery)
                production = Production(ProductionRecords(root, self.now_ns))
                sales = Sales(SalesRecords(root, self.now_ns))
                reports = Reports(ReportRecords(root))
                catalog = Catalog(products, gallery, files, workshop, imports, production, sales, reports)
                return Session(library, stack.pop_all(), catalog)
        except (OSError, sqlite3.Error, SQLAlchemyError, CommandError) as exc:
            raise LibraryError(_error(exc)) from exc

    def _initialize(self, root: Path) -> Library:
        location = Location(root, uuid4())
        pending = root / PENDING
        write_record(pending, {"format": "MakerHub", "layout": 1,
                               "library_id": location.library_id.hex})
        path = root / DATABASE
        self.schema.initialize(path, location.library_id, self.now_ns() // 1000)
        library = self.schema.inspect(path, location)
        if library.revision != self.schema.head:
            raise LibraryError(Problem.VERSION)
        pending.rename(root / MARKER)
        return library

    def _open(self, root: Path, expected: UUID | None, approved: Library | None) -> Library:
        if regular_file(root / PENDING):
            raise LibraryError(Problem.INCOMPLETE)
        location = _location(root, root / MARKER)
        if expected is not None and location.library_id != expected:
            raise LibraryError(Problem.IDENTITY)
        library = self.schema.inspect(root / DATABASE, location)
        recovery.reconcile(library, self.schema)
        if library.revision == self.schema.head:
            return library
        if library != approved:
            raise UpgradeRequired(library, self.schema.head)
        return recovery.upgrade(library, self.schema)
