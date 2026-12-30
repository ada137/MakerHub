"""Check a private database snapshot against the application and its referenced files."""

from datetime import datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import Connection

from makerhub.domain.assets import MAX_BYTES, Meter, identity, managed_path
from makerhub.domain.backup import Contents, ENTRY_LIMIT, HEAD, MVP, SALES, Member
from makerhub.domain.catalog import CatalogError, key
from makerhub.domain.costing import MVP_UNITS, UNITS, estimate
from makerhub.domain.inventory import check_balance
from makerhub.integrations.windows import validate_name
from makerhub.storage.costing import currency, read_batch
from makerhub.storage.database import schema_sql, transaction, trusted_schema, validate_schema
from makerhub.storage.inventory import entries
from makerhub.storage.production_checks import validate_production
from makerhub.storage.sales_checks import validate_sales
from makerhub.storage.transfers import parts


def require(condition: bool) -> None:
    if not condition:
        raise CatalogError("The backup is damaged or incompatible. Keep the original and choose a verified copy.")


def _ledger(db: Connection, meter: Meter) -> None:
    require(db.exec_driver_sql("""
        SELECT 1 FROM posting p LEFT JOIN stock_movement m ON m.posting_id=p.id
        LEFT JOIN stock_movement original ON original.id=m.reversal_of
        LEFT JOIN posting parent ON parent.id=p.reverses
        WHERE parent.kind='correction' OR coalesce(parent.kind,p.kind)='manual' AND
        (m.id IS NULL OR m.line_no<>1 OR p.reverses IS NOT original.posting_id
        OR (original.id IS NOT NULL AND (original.reversal_of IS NOT NULL OR original.delta<>-m.delta
            OR original.location_id<>m.location_id OR original.product_id<>m.product_id)))
        LIMIT 1
    """).first() is None)
    require(db.exec_driver_sql("""
        SELECT 1 FROM location WHERE name_key='default' AND archived_at IS NULL
    """).first() is not None)
    require(db.exec_driver_sql("""
        SELECT 1 FROM product_stock s JOIN location l ON l.id=s.default_location_id
        WHERE l.archived_at IS NOT NULL LIMIT 1
    """).first() is None)
    amounts: dict[tuple[str, str], int] = {}
    totals: dict[str, int] = {}
    for entry in entries(db):
        meter.tick()
        move = entry.movement
        move.validate()
        datetime.fromtimestamp(entry.posted / 1_000_000)
        pair = move.product, move.location
        require(move.reason != "opening" or pair not in amounts)
        amounts[pair] = check_balance(amounts.get(pair, 0), move.delta)
        totals[move.product] = check_balance(totals.get(move.product, 0), move.delta)
    for lid, name, normalized, archived in db.exec_driver_sql("SELECT * FROM location"):
        require(key(name) == normalized)
        if archived is not None:
            require(not any(balance for (_, loc), balance in amounts.items() if loc == lid))


def _costs(db: Connection, meter: Meter, revision: str) -> None:
    current = revision != MVP
    unit, locked = currency(db)
    require({k: (d, factor) for k, d, factor in db.exec_driver_sql("SELECT * FROM unit")} == (UNITS if current else MVP_UNITS))
    if not locked:
        require(db.exec_driver_sql(
            "SELECT 1 FROM product_cost WHERE manual IS NOT NULL OR sale_price IS NOT NULL LIMIT 1"
        ).first() is None)
    for sid, code, total, each in db.exec_driver_sql("SELECT id,currency,batch_total,unit_cost FROM cost_sheet"):
        meter.tick()
        batch = read_batch(db, sid)
        if batch.good == 0:
            require(current)
            owner = db.exec_driver_sql("SELECT 1 FROM production_job WHERE sheet_id=? AND good=0", (sid,)).first()
            require(owner is not None or (revision == HEAD and db.exec_driver_sql(
                "SELECT 1 FROM job_cost c JOIN production_job j ON c.job_id=j.id WHERE c.sheet_id=? AND j.good=0",
                (sid,)).first() is not None))
            require(db.exec_driver_sql("SELECT 1 FROM product_cost WHERE sheet_id=?", (sid,)).first() is None)
        require(not batch.monetary or (locked and code == unit.code))
        result = estimate(batch, unit)
        require((total, each) == (result.total, result.unit))


def _references(db: Connection) -> tuple[tuple[Member, ...], tuple[tuple[str, str], ...]]:
    members, links = [], []
    for pid, photo, path, size, digest in db.exec_driver_sql(
        "SELECT product_id,id,relative_path,bytes,sha256 FROM product_image"
    ):
        require(path == f"images/{identity(pid)}/{identity(photo)}/original" and size <= 50 * 1024**2)
        members.append(Member(path, size, digest.hex()))
    for pid, aid, rid, path, size, digest, name in db.exec_driver_sql("""
        SELECT a.product_id,a.id,r.id,r.relative_path,r.bytes,r.sha256,r.original_name
        FROM asset_revision r JOIN asset a ON a.id=r.asset_id WHERE a.mode='managed'
    """):
        require(path == managed_path(pid, aid, rid) and size <= MAX_BYTES)
        validate_name(name)
        members.append(Member(path, size, digest.hex()))
    for aid, group, external in db.exec_driver_sql("SELECT id,group_path,external_path FROM asset ORDER BY id"):
        parts(group or "")
        if external is not None:
            path = Path(external)
            require(path.is_absolute() and len(path.drive) == 2 and path.drive[0].isalpha() and bool(path.name))
            for component in path.parts[1:]:
                validate_name(component)
            links.append((identity(aid), path.name))
    return tuple(sorted(members)), tuple(links)


def inspect_database(path: Path, expected: UUID, meter: Meter, revision: str = HEAD) -> Contents:
    # Only the app's DDL and bound queries are permitted. Never open external paths here.
    reference = trusted_schema(revision)
    with transaction(path, isolated=True) as db:
        raw = db.connection.driver_connection
        interrupted: list[Exception] = []

        def progress() -> int:
            try:
                meter.tick()
                return 0
            except Exception as exc:
                interrupted.append(exc)
                return 1

        raw.set_progress_handler(progress, 50_000)
        try:
            require(schema_sql(db) == reference)
            require(db.exec_driver_sql("SELECT version_num FROM alembic_version").all() == [(revision,)])
            require(db.exec_driver_sql("SELECT library_id FROM library").all() == [(expected.hex,)])
            validate_schema(db, revision)
            tables = [name for kind, name, _, _ in reference if kind == "table"]
            counts = {name: db.exec_driver_sql(f'SELECT count(*) FROM "{name}"').scalar_one() for name in tables}
            require(counts["asset_revision"] + counts["product_image"] + 4 <= ENTRY_LIMIT)
            require(counts["asset"] - counts["asset_current"] <= ENTRY_LIMIT)
            files, links = _references(db)
            require(len(files) == counts["asset_revision"] + counts["product_image"])
            _ledger(db, meter)
            _costs(db, meter, revision)
            if revision != MVP:
                validate_production(db, meter, refreshed=revision == HEAD)
            if revision in (SALES, HEAD):
                validate_sales(db, meter)
            return Contents(tuple(sorted(counts.items())), files, links)
        finally:
            raw.set_progress_handler(None, 0)
            if interrupted:
                raise interrupted[0]
