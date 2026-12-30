"""Recipes are always immutable. Each saved edit pins a fresh ordered set of steps."""

from dataclasses import astuple
from datetime import date
from uuid import uuid4

from sqlalchemy import Connection, Row

from makerhub.domain.catalog import CatalogError, clean_name, key
from makerhub.domain.inventory import whole
from makerhub.domain.job_costs import UNKNOWN, planned_cost
from makerhub.domain.production import (
    Ingredient, Job, Plan, ProductionSettings, Recipe, RecipeEffect, RecipeReview, Step, operation_id,
)
from makerhub.storage.database import transaction
from makerhub.storage.inventory import _place, touch
from makerhub.storage.resources import Profiles, lock_currency, resources


def read_recipe(db: Connection, rid: str) -> Recipe:
    row = db.exec_driver_sql("SELECT product_id,name,version,scope FROM recipe WHERE id=?", (rid,)).first()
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
    return Recipe(rid, *row[:3], tuple(steps), bool(row[3]))


_JOBS = """
    SELECT j.id,j.product_id,p.name,j.recipe_id,r.name,CASE WHEN r.scope='' THEN r.version END,j.business_day,j.planned,
           j.location_id,l.name,j.good,j.rejected,j.sheet_id,c.id IS NOT NULL,
           j.revision,j.started,j.cancelled,j.archived,EXISTS(SELECT 1 FROM job_output o WHERE o.job_id=j.id),
           j.notes,j.estimate_method,j.estimate_total,j.cost_method,j.manual_total
    FROM production_job j JOIN product p ON j.product_id=p.id
    LEFT JOIN recipe r ON r.id=j.recipe_id JOIN location l ON l.id=j.location_id
    LEFT JOIN posting c ON c.reverses=j.posting_id
"""


def _job(row: Row) -> Job:
    title = f"{row[4]} · v{row[5]}" if row[5] else f"{row[4]} · This job only" if row[4] else "No recipe"
    return Job(*row[:4], title, date.fromisoformat(row[6]), *row[7:13], bool(row[13]), row[14],
               *(bool(value) for value in row[15:19]), *row[19:])


def read_job(db: Connection, jid: str) -> Job:
    row = db.exec_driver_sql(_JOBS + " WHERE j.id=?", (jid,)).first()
    if not row:
        raise CatalogError("Choose a saved job.")
    return _job(row)


def current_job(db: Connection, expected: Job) -> Job:
    job = read_job(db, expected.id)
    if job != expected:
        raise CatalogError("This job changed. Reload and review it again.")
    return job


def settings(db: Connection) -> ProductionSettings:
    row = db.exec_driver_sql("SELECT * FROM production_settings WHERE singleton=1").one()
    return ProductionSettings(*(bool(x) for x in row[1:]))


def check_plan(db: Connection, plan: Plan, *, existing: Job | None = None,
               direct: bool = False) -> tuple[str, int | None]:
    plan.validate()
    _place(db, plan.location)
    rules = settings(db)
    if direct and not rules.allow_direct:
        raise CatalogError("Recording without planning is disabled in Production settings.")
    recipe = read_recipe(db, plan.recipe) if plan.recipe else None
    if recipe and recipe.product != plan.product:
        raise CatalogError("Choose a recipe from this product.")
    scheduling = not existing and not direct
    if scheduling and rules.require_recipe and (not recipe or recipe.local):
        raise CatalogError("Choose a saved recipe version before planning.")
    catalog = resources(db)
    for step in recipe.steps if recipe else ():
        step.validate(catalog)
        for part in step.materials:
            whole(part.quantity * plan.planned, "Planned consumption", 1)

    if not rules.track_costs:
        if existing and existing.product == plan.product:
            return existing.estimate_method, existing.estimate_total
        return "skip", None
    if direct:
        return "skip", None
    total = planned_cost(catalog, recipe, plan.planned).total if plan.method == "calculate" else plan.total
    if scheduling and rules.require_estimate and total is None:
        raise CatalogError("Enter a batch estimate or choose fully priced inputs before planning.")
    return plan.method, total


def insert_plan(db: Connection, plan: Plan, jid: str, now: int, *, direct: bool = False) -> Job:
    operation_id(jid)
    if db.exec_driver_sql("SELECT 1 FROM production_job WHERE id=?", (jid,)).first():
        existing = read_job(db, jid)
        if Plan.from_job(existing) != plan:
            raise CatalogError("This operation belongs to another job.")
        return existing
    method, total = check_plan(db, plan, direct=direct)
    touch(db, plan.product, now)
    if total is not None:
        lock_currency(db, now)
    db.exec_driver_sql("""
        INSERT INTO production_job(id,product_id,recipe_id,business_day,planned,location_id,notes,
                                   estimate_method,estimate_total)
        VALUES (?,?,?,?,?,?,?,?,?)
    """, (jid, plan.product, plan.recipe, plan.day.isoformat(), plan.planned, plan.location, plan.notes,
          method, total))
    return read_job(db, jid)


def save_version(db: Connection, pid: str, name: str, steps: tuple[Step, ...], now: int,
                 *, publish: bool) -> Recipe:
    name = clean_name(name, "Recipe")
    if not steps:
        raise CatalogError("Add at least one step.")
    catalog = resources(db)
    rid = uuid4().hex
    versions = db.exec_driver_sql("SELECT name,version FROM recipe WHERE product_id=? AND scope=''", (pid,))
    version = 1 + max((v for title, v in versions if key(title) == key(name)), default=0)
    db.exec_driver_sql("INSERT INTO recipe VALUES (?,?,?,?,?,?)",
                       (rid, pid, name, version if publish else 1, now, "" if publish else rid))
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


def recipe_preview(db: Connection, expected: Job, name: str, steps: tuple[Step, ...],
                   publish: bool) -> RecipeReview:
    job = current_job(db, expected)
    job.require_active()
    name = clean_name(name, "Recipe")
    if not steps:
        raise CatalogError("Add at least one step.")
    previous = read_recipe(db, job.recipe) if job.recipe else None
    data = resources(db)
    for step in steps:
        step.validate(data)
    tracking = settings(db).track_costs
    draft = Recipe("", job.product, name, 0, steps)

    def effect(row: Job) -> RecipeEffect:
        price = planned_cost(data, draft, row.planned) if tracking else UNKNOWN
        return RecipeEffect(row, price)

    others = ()
    if publish and previous and not previous.local:
        query = _JOBS + """
            WHERE j.recipe_id=? AND j.id<>? AND j.posting_id IS NULL AND NOT j.started
              AND NOT j.cancelled AND NOT j.archived AND j.good IS NULL AND j.rejected IS NULL
            ORDER BY j.business_day,j.id
        """
        others = tuple(effect(_job(row)) for row in db.exec_driver_sql(query, (job.recipe, job.id)))
    return RecipeReview(name, steps, publish, previous, effect(job), others, data.currency, tracking)


class Recipes(Profiles):
    def settings(self) -> ProductionSettings:
        with transaction(self.db) as db:
            return settings(db)

    def save_settings(self, rules: ProductionSettings) -> None:
        if not isinstance(rules, ProductionSettings) or any(type(v) is not bool for v in astuple(rules)):
            raise CatalogError("Check the production preferences.")
        with transaction(self.db, write=True) as db:
            db.exec_driver_sql("""
                UPDATE production_settings SET require_recipe=?,track_costs=?,require_estimate=?,
                       require_material=?,require_time=?,allow_direct=? WHERE singleton=1
            """, tuple(map(int, astuple(rules))))

    def recipes(self, pid: str) -> tuple[Recipe, ...]:
        with transaction(self.db) as db:
            return tuple(read_recipe(db, rid) for rid in db.exec_driver_sql(
                "SELECT id FROM recipe WHERE product_id=? AND scope='' ORDER BY created_at DESC,rowid DESC", (pid,)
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
        with transaction(self.db, write=True) as db:
            now = touch(db, pid, self.clock() // 1000)
            return save_version(db, pid, name, steps, now, publish=True)

    def preview_recipe(self, job: Job, name: str, steps: tuple[Step, ...], publish: bool) -> RecipeReview:
        with transaction(self.db) as db:
            return recipe_preview(db, job, name, steps, publish)

    def apply_recipe(self, review: RecipeReview, others: tuple[str, ...]) -> Recipe:
        with transaction(self.db, write=True) as db:
            job = review.current.job
            current = recipe_preview(db, job, review.name, review.steps, review.publish)
            chosen = review.selection(others)
            if (current.selection(others) != chosen or current.tracking != review.tracking
                    or current.currency != review.currency or current.previous != review.previous):
                raise CatalogError("Jobs or prices changed. Review the recipe again.")
            now = touch(db, job.product, self.clock() // 1000)
            recipe = save_version(db, job.product, review.name, review.steps, now, publish=review.publish)
            for effect in chosen:
                target = effect.job
                for step in recipe.steps:
                    for part in step.materials:
                        whole(part.quantity * target.planned, "Planned consumption", 1)
                total = target.estimate_total
                if current.tracking and target.estimate_method == "calculate":
                    total = effect.calculated.total
                    if total is not None:
                        lock_currency(db, now)
                db.exec_driver_sql("""
                    UPDATE production_job SET revision=revision+1,recipe_id=?,estimate_total=? WHERE id=?
                """, (recipe.id, total, target.id))
            return recipe

    def plan(self, plan: Plan, jid: str) -> Job:
        with transaction(self.db, write=True) as db:
            return insert_plan(db, plan, jid, self.clock() // 1000)

    def edit(self, expected: Job, plan: Plan, confirmed: bool) -> Job:
        with transaction(self.db, write=True) as db:
            job = current_job(db, expected)
            job.require_active()
            if job.started and plan.product != job.product:
                raise CatalogError("Keep the product once work has started.")
            if job.posted and plan.location != job.location:
                raise CatalogError("Keep the original stock location after posting.")
            if plan.planned < job.accepted and plan.planned < job.planned and not confirmed:
                raise CatalogError("Confirm lowering the target below the accepted quantity.")
            method, total = check_plan(db, plan, existing=job)
            now = touch(db, plan.product, self.clock() // 1000)
            if total is not None:
                lock_currency(db, now)
            db.exec_driver_sql("""
                UPDATE production_job SET revision=revision+1,product_id=?,recipe_id=?,business_day=?,
                       planned=?,location_id=?,notes=?,estimate_method=?,estimate_total=? WHERE id=?
            """, (plan.product, plan.recipe, plan.day.isoformat(), plan.planned, plan.location, plan.notes,
                  method, total, job.id))
            return read_job(db, job.id)

    def transition(self, expected: Job, action: str) -> Job | None:
        with transaction(self.db, write=True) as db:
            job = current_job(db, expected)
            if job.closed:
                raise CatalogError("Keep completed and reversed jobs in history.")
            if action == "delete":
                if job.posted or db.exec_driver_sql("SELECT 1 FROM posting WHERE id=?", (job.id,)).first():
                    raise CatalogError("Use Delete from list to keep posted stock and history.")
                db.exec_driver_sql("DELETE FROM production_job WHERE id=?", (job.id,))
                return None
            if action == "restore" and (job.archived or job.cancelled):
                change = "archived=0" if job.archived else "cancelled=0"
            elif action == "archive" and job.posted and not job.archived:
                change = "archived=1"
            elif action == "cancel" and job.active:
                change = "cancelled=1"
            elif action == "start" and job.active and not job.started:
                touch(db, job.product, self.clock() // 1000)
                change = "started=1"
            else:
                raise CatalogError("That action is unavailable for this job.")
            db.exec_driver_sql(f"UPDATE production_job SET revision=revision+1,{change} WHERE id=?", (job.id,))
            return read_job(db, job.id)

    def jobs(self, pid: str | None = None) -> tuple[Job, ...]:
        with transaction(self.db) as db:
            query = _JOBS + (" WHERE j.product_id=?" if pid else "")
            query += " ORDER BY j.posting_id IS NOT NULL,j.business_day DESC,j.rowid DESC"
            return tuple(_job(row) for row in db.exec_driver_sql(query, (pid,) if pid else ()))
