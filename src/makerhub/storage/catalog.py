"""SQLite projections and atomic metadata/relationship updates."""

import json
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.backup import SUPPORTED
from makerhub.domain.catalog import (
    FACETS, GROUPS, PAGE_SIZE, SORTS, STATUSES, CatalogError, Choices, Cursor,
    Metadata, Page, Photo, Product, Query, View, key,
)
from makerhub.storage.database import DATABASE, transaction
from makerhub.domain.inventory import STOCK_FILTERS
from makerhub.domain.labels import Preset

# Only fixed schema identifiers are interpolated. All values use bound parameters.
_FIELDS = ("description", "source_url", "author", "license", "notes")
_CURRENT = """(
    SELECT product.*, coalesce((SELECT sum(delta) FROM stock_movement INDEXED BY stock_product
        WHERE product_id=product.id),0) AS stock, s.reorder_threshold,
        coalesce(CASE WHEN pc.mode='manual' THEN pc.manual ELSE cs.unit_cost END,-1) AS cost,
        lc.code AS currency, lc.minor_digits,
        EXISTS(SELECT 1 FROM asset WHERE product_id=product.id AND archived_at IS NULL) AS has_files
    FROM product CROSS JOIN library_currency lc
    LEFT JOIN product_stock s ON product.id=s.product_id
    LEFT JOIN product_cost pc ON product.id=pc.product_id
    LEFT JOIN cost_sheet cs ON cs.id=pc.sheet_id
) p"""
_LEGACY = """(SELECT product.*,0 AS stock,NULL AS reorder_threshold,-1 AS cost,
             'CZK' AS currency,2 AS minor_digits,0 AS has_files FROM product) p"""
_PROJECTION = """
    SELECT p.*, c.name AS category, i.id AS photo_id, i.original_name, i.bytes, i.sha256, i.is_cover
    FROM {source} LEFT JOIN category c ON p.category_id=c.id
    LEFT JOIN product_image i ON i.id=(
        SELECT pi.id FROM product_image pi
        WHERE pi.product_id=p.id AND pi.removed_at IS NULL
        ORDER BY pi.is_cover DESC, pi.position LIMIT 1
    )
"""


def _products(db: Connection, clause: str, values: tuple[object, ...]) -> tuple[Product, ...]:
    revision = db.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
    source = _CURRENT if revision in SUPPORTED else _LEGACY
    rows = db.exec_driver_sql(_PROJECTION.format(source=source) + clause, values).mappings().all()
    if not rows:
        return ()
    ids = tuple(row["id"] for row in rows)
    placeholders = ",".join("?" for _ in ids)
    links: dict[str, dict[str, list[str]]] = {pid: {k: [] for k in GROUPS.values()} for pid in ids}
    for table, field in GROUPS.items():
        sql = f"""SELECT e.product_id, d.name FROM product_{table} e
                  JOIN {table} d ON e.{table}_id=d.id
                  WHERE e.product_id IN ({placeholders}) ORDER BY d.name_key"""
        for pid, name in db.exec_driver_sql(sql, ids):
            links[pid][field].append(name)
    return tuple(_product(row, links[row["id"]]) for row in rows)


def _product(row: Mapping[str, Any], groups: dict[str, list[str]]) -> Product:
    metadata = Metadata(
        name=row["name"], category=row["category"] or "", status=row["status"],
        favorite=bool(row["favorite"]), **{field: row[field] or "" for field in _FIELDS},
        **{field: tuple(names) for field, names in groups.items()},
    )
    photo = None
    if row["photo_id"]:
        photo = Photo(row["photo_id"], row["id"], row["original_name"],
                      row["bytes"], row["sha256"], bool(row["is_cover"]))
    return Product(row["id"], row["number"], metadata, row["created_at"],
                   row["updated_at"], row["archived_at"], photo, row["stock"], row["reorder_threshold"],
                   None if row["cost"] == -1 else row["cost"], row["currency"], row["minor_digits"],
                   bool(row["has_files"]))


def _one(db: Connection, pid: str) -> Product:
    products = _products(db, "WHERE p.id=?", (pid,))
    if not products:
        raise CatalogError("Product not found. Refresh the library.")
    return products[0]


def _label(db: Connection, table: str, name: str) -> str:
    normalized = key(name)
    existing = db.exec_driver_sql(f"SELECT id FROM {table} WHERE name_key=?", (normalized,)).scalar()
    if existing:
        return existing
    identity = uuid4().hex
    db.exec_driver_sql(f"INSERT INTO {table}(id,name,name_key) VALUES (?,?,?)", (identity, name, normalized))
    return identity


def _where(query: Query) -> tuple[str, tuple[object, ...]]:
    conditions = ["1"]
    values: list[object] = []
    if query.archive != "all":
        conditions.append("p.archived_at IS NOT NULL" if query.archive == "archived" else "p.archived_at IS NULL")
    if query.favorites:
        conditions.append("p.favorite=1")
    terms = key(query.search).split()
    if len(terms) > 64:
        raise CatalogError("Use up to 64 search terms.")
    for term in terms:
        conditions.append("""(
            instr(p.name_key, ?) OR instr(printf('mh-%06d',p.number), ?)
            OR instr(p.id, ?) OR instr(mh_key(p.description), ?) OR instr(mh_key(p.author), ?)
            OR EXISTS (SELECT 1 FROM product_tag e JOIN tag t ON t.id=e.tag_id
                       WHERE e.product_id=p.id AND instr(t.name_key, ?))
        )""")
        identity = term.replace("-", "") if len(term) == 36 and term.count("-") == 4 else term
        values.extend((term, term, identity, term, term, term))
    for group, names in query.filters:
        if group not in FACETS:
            raise CatalogError("Unknown filter.")
        if not names:
            continue
        if group == "stock":
            tests = {"in stock": "p.stock>0", "out of stock": "p.stock=0", "low stock": "p.stock<=p.reorder_threshold"}
            if any(key(name) not in tests for name in names):
                raise CatalogError("Unknown stock filter.")
            conditions.append("(" + " OR ".join(tests[key(name)] for name in names) + ")")
            continue
        options = "SELECT value FROM json_each(?)"
        values.append(json.dumps([key(name) for name in names]))
        if group == "status":
            conditions.append(f"p.status IN ({options})")
        elif group == "category":
            conditions.append(f"p.category_id IN (SELECT id FROM category WHERE name_key IN ({options}))")
        else:
            conditions.append(f"""EXISTS (SELECT 1 FROM product_{group} e
                JOIN {group} d ON d.id=e.{group}_id
                WHERE e.product_id=p.id AND d.name_key IN ({options}))""")
    return "WHERE " + " AND ".join(conditions), tuple(values)


class Products:
    def __init__(self, root: Path, now_ns: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.now_ns = now_ns

    def choices(self) -> Choices:
        with transaction(self.db) as db:
            rows = tuple((table, tuple(db.exec_driver_sql(
                f"SELECT name FROM {table} WHERE archived_at IS NULL ORDER BY name_key"
            ).scalars())) for table in ("category", *GROUPS))
            return (*rows, ("status", STATUSES), ("stock", STOCK_FILTERS))

    def label_presets(self) -> tuple[Preset, ...]:
        with transaction(self.db) as db:
            return tuple(Preset(name, width, height, bool(price)) for name, width, height, price in
                         db.exec_driver_sql("SELECT name,width_um,height_um,show_price FROM label_preset ORDER BY name_key"))

    def save_label_preset(self, preset: Preset) -> None:
        with transaction(self.db, write=True) as db:
            name_key = key(preset.name)
            if db.exec_driver_sql("SELECT 1 FROM label_preset WHERE name_key=?", (name_key,)).first():
                raise CatalogError("This preset already exists. Choose a different name.")
            db.exec_driver_sql("INSERT INTO label_preset VALUES (?,?,?,?,?,?)", (
                uuid4().hex, preset.name, name_key, preset.width_um, preset.height_um, int(preset.show_price),
            ))

    def lookup(self, code: str | int) -> Product:
        column = "number" if isinstance(code, int) else "id"
        with transaction(self.db) as db:
            matches = _products(db, f"WHERE p.{column}=?", (code,))
            if not matches:
                raise CatalogError("No matching product in the open library. Check the code or library.")
            return matches[0]

    def get(self, pid: str) -> Product:
        with transaction(self.db) as db:
            return _one(db, pid)

    def save(self, data: Metadata, pid: str | None) -> Product:
        with transaction(self.db, write=True) as db:
            return self.save_in(db, data, pid)

    def save_in(self, db: Connection, data: Metadata, pid: str | None, *, new_id: str | None = None) -> Product:
        now = self.now_ns() // 1000
        category = _label(db, "category", data.category) if data.category else None
        fields = ("name", "name_key", "category_id", "status", "favorite", *_FIELDS)
        values = (data.name, key(data.name), category, data.status, int(data.favorite),
                  *(getattr(data, field) or None for field in _FIELDS))
        if pid is None:
            pid = new_id or uuid4().hex
            db.exec_driver_sql(f"""
                INSERT INTO product(id,number,created_at,updated_at,{','.join(fields)})
                SELECT ?,COALESCE(MAX(number),0)+1,?,?,{','.join('?' for _ in fields)} FROM product
            """, (pid, now, now, *values))
        else:
            result = db.exec_driver_sql(f"""
                UPDATE product SET {','.join(f+'=?' for f in fields)},
                updated_at=max(updated_at+1,?) WHERE id=? AND archived_at IS NULL
            """, (*values, now, pid))
            if result.rowcount != 1:
                raise CatalogError("Restore the product before editing it.")
        for table, field in GROUPS.items():
            db.exec_driver_sql(f"DELETE FROM product_{table} WHERE product_id=?", (pid,))
            edges = [(pid, _label(db, table, name)) for name in getattr(data, field)]
            if edges:
                db.exec_driver_sql(f"INSERT INTO product_{table} VALUES (?,?)", edges)
        return _one(db, pid)

    def archive(self, pid: str, archived: bool) -> Product:
        with transaction(self.db, write=True) as db:
            now = self.now_ns() // 1000
            db.exec_driver_sql("""
                UPDATE product SET archived_at=CASE WHEN ? THEN max(updated_at+1,?) END,
                updated_at=max(updated_at+1,?) WHERE id=? AND (archived_at IS NULL)=?
            """, (archived, now, now, pid, archived))
            return _one(db, pid)

    def page(self, query: Query, view: View, after: Cursor | None) -> Page:
        if view.sort not in SORTS:
            raise CatalogError("Choose a supported sort order.")
        col = "name_key" if view.sort == "name" else view.sort
        direction = "DESC" if view.descending else "ASC"
        where, values = _where(query)
        with transaction(self.db) as db:
            db.connection.driver_connection.create_function("mh_key", 1, lambda s: key(s or ""),
                                                            deterministic=True)
            source = _CURRENT if any(g == "stock" for g, _ in query.filters) else "product p"
            count = db.exec_driver_sql(f"SELECT count(*) FROM {source} " + where, values).scalar_one()
            if after is not None:
                comparison = "<" if view.descending else ">"
                where += f" AND (p.{col} {comparison} ? OR (p.{col}=? AND p.id>?))"
                values += (after[0], after[0], after[1])
            clause = f"{where} ORDER BY p.{col} {direction}, p.id ASC LIMIT {PAGE_SIZE + 1}"
            rows = _products(db, clause, values)
            cursor = None
            if len(rows) > PAGE_SIZE:
                last = rows[PAGE_SIZE - 1]
                last_value = {"name": key(last.metadata.name), "number": last.number,
                              "status": last.metadata.status, "updated_at": last.updated_at,
                              "stock": last.stock, "cost": last.cost if last.cost is not None else -1}[view.sort]
                cursor = (last_value, last.id)
            return Page(rows[:PAGE_SIZE], count, cursor)

    def view(self) -> View:
        with transaction(self.db) as db:
            row = db.exec_driver_sql("SELECT mode,sort_key,descending,column_widths FROM catalog_view").first()
        if not row:
            return View()
        widths: tuple[tuple[str, int], ...] = ()
        try:
            settings = json.loads(row[3])
            if isinstance(settings, dict) and settings.get("version") == 1:
                widths = tuple((k, v) for k, v in settings.items()
                               if k in SORTS and type(v) is int and 50 <= v <= 2000)
        except (ValueError, RecursionError):
            pass
        return View(row[0], row[1], bool(row[2]), widths)

    def remember(self, view: View) -> None:
        with transaction(self.db, write=True) as db:
            db.exec_driver_sql("""
                INSERT INTO catalog_view VALUES(1,?,?,?,?) ON CONFLICT(singleton) DO UPDATE SET
                mode=excluded.mode, sort_key=excluded.sort_key, descending=excluded.descending,
                column_widths=excluded.column_widths
            """, (view.mode, view.sort, view.descending, json.dumps({"version": 1, **dict(view.widths)})))
