"""Recipes are always immutable. Each saved edit pins a fresh ordered set of steps."""

from datetime import date
from uuid import uuid4

from sqlalchemy import Connection, Row

from makerhub.domain.catalog import CatalogError, clean_name, key
from makerhub.domain.inventory import whole
from makerhub.domain.production import Ingredient, Job, Recipe, Step, check_day, operation_id
from makerhub.storage.database import transaction
from makerhub.storage.inventory import _place, touch
from makerhub.storage.resources import Profiles, resources


def read_recipe(db: Connection, rid: str) -> Recipe:
    row = db.exec_driver_sql("SELECT product_id,name,version FROM recipe WHERE id=?", (rid,)).first()
    if not row:
        raise CatalogError("Choose a saved recipe version.")
    steps = []
    for sid, name, machine, seconds, settings in db.exec_driver_sql("""
        SELECT id,name,machine_id,duration_s,settings FROM recipe_step WHERE recipe_id=? ORDER BY ordinal
    """, (rid,)):
        ingredients = tuple(Ingredient(*item) for item in db.exec_driver_sql(
            "SELECT material_id,quantity FROM recipe_material WHERE step_id=? ORDER BY rowid", (sid,)
        ))
        revisions = tuple(db.exec_driver_sql(
            "SELECT revision_id FROM recipe_asset_revision WHERE step_id=? ORDER BY rowid", (sid,)
        ).scalars())
        steps.append(Step(name, machine, seconds, settings or "", ingredients, revisions, sid))
    return Recipe(rid, *row, tuple(steps))


_JOBS = """
    SELECT j.id,j.product_id,p.name,j.recipe_id,r.name,r.version,j.business_day,j.planned,
           j.location_id,l.name,j.good,j.rejected,j.sheet_id,c.id IS NOT NULL
    FROM production_job j JOIN product p ON j.product_id=p.id
    JOIN recipe r ON r.id=j.recipe_id JOIN location l ON l.id=j.location_id
    LEFT JOIN posting c ON c.reverses=j.posting_id
"""


def _job(row: Row) -> Job:
    return Job(*row[:4], f"{row[4]} · v{row[5]}", date.fromisoformat(row[6]), *row[7:13], bool(row[13]))


def read_job(db: Connection, jid: str) -> Job:
    row = db.exec_driver_sql(_JOBS + " WHERE j.id=?", (jid,)).first()
    if not row:
        raise CatalogError("Choose a saved job.")
    return _job(row)


class Recipes(Profiles):
    def recipes(self, pid: str) -> tuple[Recipe, ...]:
        with transaction(self.db) as db:
            return tuple(read_recipe(db, rid) for rid in db.exec_driver_sql(
                "SELECT id FROM recipe WHERE product_id=? ORDER BY created_at DESC,rowid DESC", (pid,)
            ).scalars())

    def recipe(self, rid: str) -> Recipe:
        with transaction(self.db) as db:
            return read_recipe(db, rid)

    def pins(self, pid: str, include_archived: bool = False) -> dict[str, str]:
        with transaction(self.db) as db:
            rows = db.exec_driver_sql("""
                SELECT r.id,r.original_name,r.revision_no,a.group_path,c.revision_id=r.id
                FROM asset_revision r JOIN asset a ON a.id=r.asset_id JOIN asset_current c ON c.asset_id=a.id
                WHERE a.product_id=? AND a.mode='managed' AND (? OR a.archived_at IS NULL)
                ORDER BY a.group_path,r.original_name,r.revision_no DESC
            """, (pid, int(include_archived)))
            return {rid: f"{group+'/' if group else ''}{name} · r{n}" + (" · current" if current else "")
                    for rid, name, n, group, current in rows}

    def save_recipe(self, pid: str, name: str, steps: tuple[Step, ...]) -> Recipe:
        name = clean_name(name, "Recipe")
        if not steps:
            raise CatalogError("Add at least one step.")
        with transaction(self.db, write=True) as db:
            now = touch(db, pid, self.clock() // 1000)
            catalog = resources(db)
            rid = uuid4().hex
            versions = db.exec_driver_sql("SELECT name,version FROM recipe WHERE product_id=?", (pid,))
            version = 1 + max((v for title, v in versions if key(title) == key(name)), default=0)
            db.exec_driver_sql("INSERT INTO recipe VALUES (?,?,?,?,?)", (rid, pid, name, version, now))
            for n, step in enumerate(steps, 1):
                step.validate(catalog)
                sid = uuid4().hex
                db.exec_driver_sql("INSERT INTO recipe_step VALUES (?,?,?,?,?,?,?)", (
                    sid, rid, n, step.name.strip(), step.machine, step.seconds, step.settings or None))
                for part in step.materials:
                    db.exec_driver_sql("INSERT INTO recipe_material VALUES (?,?,?)",
                                       (sid, part.material, part.quantity))
                for revision in step.revisions:
                    if not db.exec_driver_sql("""
                        SELECT 1 FROM asset_revision r JOIN asset a ON a.id=r.asset_id
                        WHERE r.id=? AND a.product_id=? AND a.mode='managed' AND a.archived_at IS NULL
                    """, (revision, pid)).first():
                        raise CatalogError("Pin a managed revision from this product. Snapshot links in Files first.")
                    db.exec_driver_sql("INSERT INTO recipe_asset_revision VALUES (?,?)", (sid, revision))
            return read_recipe(db, rid)

    def schedule(self, rid: str, planned: int, location: str, day: date, jid: str) -> Job:
        whole(planned, "Planned pieces", 1)
        check_day(day)
        operation_id(jid)
        with transaction(self.db, write=True) as db:
            if db.exec_driver_sql("SELECT 1 FROM production_job WHERE id=?", (jid,)).first():
                existing = read_job(db, jid)
                if (existing.recipe, existing.planned, existing.location, existing.day) != (rid, planned, location, day):
                    raise CatalogError("This operation belongs to another job.")
                return existing
            _place(db, location)
            recipe = read_recipe(db, rid)
            catalog = resources(db)
            for step in recipe.steps:
                step.validate(catalog)
                for part in step.materials:
                    whole(part.quantity * planned, "Planned consumption", 1)
            touch(db, recipe.product, self.clock() // 1000)
            db.exec_driver_sql("""
                INSERT INTO production_job(id,product_id,recipe_id,business_day,planned,location_id)
                VALUES (?,?,?,?,?,?)
            """, (jid, recipe.product, rid, day.isoformat(), planned, location))
            return read_job(db, jid)

    def jobs(self, pid: str | None = None) -> tuple[Job, ...]:
        with transaction(self.db) as db:
            query = _JOBS + (" WHERE j.product_id=?" if pid else "")
            query += " ORDER BY j.posting_id IS NOT NULL,j.business_day DESC,j.rowid DESC"
            return tuple(_job(row) for row in db.exec_driver_sql(query, (pid,) if pid else ()))
