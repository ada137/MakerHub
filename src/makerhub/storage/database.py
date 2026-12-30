"""Connection policy, version inspection and migrations for one locked library."""

import sqlite3
import stat
from functools import lru_cache
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, create_engine, event
from sqlalchemy.pool import NullPool

from makerhub.domain.backup import HEAD, PRODUCTION, SALES
from makerhub.domain.models import Library, LibraryError, Location, Problem
from makerhub.integrations.windows import regular_file

DATABASE = "library.sqlite3"
MIGRATIONS = Path(__file__).with_name("migrations")


def check_files(path: Path) -> None:
    if not regular_file(path):
        raise LibraryError(Problem.UNRECOGNIZED)
    if path.stat().st_file_attributes & stat.FILE_ATTRIBUTE_READONLY:
        raise LibraryError(Problem.ACCESS)
    # A hot journal needs explicit recovery, never a blind database replacement.
    for suffix in ("-wal", "-shm", "-journal"):
        if regular_file(path.with_name(path.name + suffix)):
            raise LibraryError(Problem.RECOVERY)


def connect(path: Path, *, write: bool = False, isolated: bool = False) -> sqlite3.Connection:
    if isolated and write:
        raise ValueError("Isolated snapshots are read-only")
    mode = "rw" if write else "ro"
    db = sqlite3.connect(
        f"{path.as_uri()}?mode={mode}", uri=True, timeout=5,
        isolation_level=None, autocommit=sqlite3.LEGACY_TRANSACTION_CONTROL,
    )
    try:
        if isolated:
            db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
            db.setconfig(sqlite3.SQLITE_DBCONFIG_ENABLE_LOAD_EXTENSION, False)
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 64 * 1024 * 1024)
            db.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 120)
            db.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 100_000)
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA cell_size_check=ON")
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute("PRAGMA synchronous = FULL")
        if db.execute("PRAGMA foreign_keys").fetchone() != (1,):
            raise LibraryError(Problem.DAMAGED)
        if db.execute("PRAGMA journal_mode").fetchone() != ("delete",):
            raise LibraryError(Problem.RECOVERY)
        return db
    except Exception:
        db.close()
        raise


@contextmanager
def transaction(path: Path, *, write: bool = False, isolated: bool = False) -> Iterator[Connection]:
    check_files(path)
    engine = create_engine(
        "sqlite+pysqlite://", creator=lambda: connect(path, write=write, isolated=isolated),
        hide_parameters=True, poolclass=NullPool,
    )

    @event.listens_for(engine, "begin")
    def begin(connection: Connection) -> None:
        connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")

    try:
        with engine.begin() as connection:
            yield connection
    finally:
        engine.dispose()


def schema_sql(db: Connection) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(r) for r in db.exec_driver_sql(
        "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name"
    ))


@lru_cache(maxsize=4)
def trusted_schema(revision: str = HEAD) -> tuple[tuple[str, ...], ...]:
    """Build the allowlist from the installed migrations, never the incoming file."""
    engine = create_engine("sqlite+pysqlite://")
    try:
        with engine.begin() as conn:
            Schema()._migrate(conn, revision)
            return schema_sql(conn)
    finally:
        engine.dispose()


def validate_schema(connection: Connection, revision: str) -> None:
    query = connection.exec_driver_sql
    if revision in (PRODUCTION, SALES, HEAD):
        if schema_sql(connection) != trusted_schema(revision) or query("PRAGMA integrity_check").all() != [("ok",)]:
            raise LibraryError(Problem.DAMAGED)
        if query("PRAGMA foreign_key_check").first():
            raise LibraryError(Problem.DAMAGED)
        check_pointers(connection)
        return
    objects = set(query(
        "SELECT type, name FROM sqlite_schema WHERE name NOT GLOB 'sqlite_*'"
    ))
    tables = {"library"}
    expected = {("table", "alembic_version")}
    if revision in ("0002_catalog", "0003_files", "0004_mvp"):
        tables.update({"category", "technology", "collection", "tag", "material", "product",
                       "product_technology", "product_collection", "product_tag", "product_material",
                       "catalog_view", "file_commit", "product_image"})
        expected.update(("index", name) for name in (
            "product_name", "product_status", "product_changed", "product_category",
            "technology_products", "collection_products", "tag_products", "material_products",
            "file_commit_time", "image_product", "image_commit", "image_content",
            "image_position", "image_cover",
        ))
        expected.update({("trigger", "product_identity"), ("trigger", "image_identity")})
    if revision in ("0003_files", "0004_mvp"):
        tables.update({"asset", "asset_revision", "asset_current"})
        expected.update(("index", name) for name in (
            "asset_product", "asset_content", "asset_batch", "asset_snapshot",
            "revision_content", "revision_batch",
        ))
        expected.update(("trigger", name) for name in (
            "asset_source", "asset_identity", "revision_source", "revision_identity", "revision_history",
        ))
    if revision == "0004_mvp":
        tables.update({"location", "product_stock", "posting", "stock_movement", "library_currency",
                       "unit", "cost_sheet", "cost_material", "cost_machine", "product_cost"})
        expected.update(("index", name) for name in (
            "stock_default", "posting_day", "posting_sequence", "one_opening", "stock_place",
            "stock_location", "stock_product", "material_price_unit",
        ))
        expected.update({("trigger", "currency_lock"), ("trigger", "currency_keep")})
        for table in ("posting", "stock_movement", "cost_sheet", "cost_material", "cost_machine", "unit"):
            expected.update(("trigger", f"{table}_{action}") for action in ("update", "delete"))
    expected.update(("table", name) for name in tables)
    if objects != expected:
        raise LibraryError(Problem.DAMAGED)
    if set(query("SELECT name FROM pragma_table_list WHERE strict = 1").scalars()) != tables:
        raise LibraryError(Problem.DAMAGED)
    if query("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise LibraryError(Problem.DAMAGED)
    if query("PRAGMA foreign_key_check").first() is not None:
        raise LibraryError(Problem.DAMAGED)
    if revision in ("0003_files", "0004_mvp"):
        check_pointers(connection)


def check_pointers(connection: Connection) -> None:
    if connection.exec_driver_sql("""
        SELECT 1 FROM asset a LEFT JOIN asset_current c ON a.id=c.asset_id
        WHERE (a.mode='managed') != (c.revision_id IS NOT NULL) LIMIT 1
    """).first():
        raise LibraryError(Problem.DAMAGED)


class Schema:
    def __init__(self, scripts: Path = MIGRATIONS) -> None:
        self.config = Config()
        self.config.set_main_option("script_location", str(scripts).replace("%", "%%"))
        directory = ScriptDirectory.from_config(self.config)
        self.revisions = tuple(rev.revision for rev in directory.walk_revisions())
        if len(directory.get_heads()) != 1 or len(directory.get_bases()) != 1:
            raise LibraryError(Problem.VERSION)
        self.head = self.revisions[0]

    def _migrate(self, connection: Connection, revision: str = "head") -> None:
        self.config.attributes["connection"] = connection
        try:
            command.upgrade(self.config, revision)
        finally:
            del self.config.attributes["connection"]

    def initialize(self, path: Path, identity: UUID, created_at: int) -> None:
        path.touch(exist_ok=False)
        with transaction(path, write=True) as conn:
            self._migrate(conn)
            conn.exec_driver_sql(
                "INSERT INTO library(singleton, library_id, created_at) VALUES (1, ?, ?)",
                (identity.hex, created_at),
            )

    def upgrade_copy(self, path: Path) -> None:
        with transaction(path, write=True) as conn:
            self._migrate(conn)

    def inspect(self, path: Path, location: Location) -> Library:
        with transaction(path) as conn:
            versions = conn.exec_driver_sql("SELECT version_num FROM alembic_version").all()
            if len(versions) != 1 or versions[0][0] not in self.revisions:
                raise LibraryError(Problem.VERSION)
            validate_schema(conn, versions[0][0])
            rows = conn.exec_driver_sql("SELECT singleton, library_id, created_at FROM library").all()
            if len(rows) != 1 or rows[0][0] != 1 or rows[0][2] < 0:
                raise LibraryError(Problem.DAMAGED)
            if rows[0][1] != location.library_id.hex:
                raise LibraryError(Problem.IDENTITY)
            return Library(location, versions[0][0], rows[0][2])
