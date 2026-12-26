"""Material and machine records over the same locations, currency and posting clock as stock."""

import time
from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Connection

from makerhub.domain.catalog import CatalogError, clean_name, key
from makerhub.domain.inventory import Place, whole
from makerhub.domain.production import (
    Equipment, MaterialEntry, MaterialMove, MaterialProfile, Resources, Supply, amount, check_text,
    checked, compatible,
)
from makerhub.storage.catalog import _label
from makerhub.storage.costing import currency
from makerhub.storage.database import DATABASE, transaction
from makerhub.storage.inventory import _place


def stamp(db: Connection, now: int) -> int:
    last = db.exec_driver_sql("SELECT coalesce(max(posted_at),-1) FROM posting").scalar_one()
    return whole(max(now, last+1), "Posting time")


def lock_currency(db: Connection, now: int) -> None:
    db.exec_driver_sql("UPDATE library_currency SET locked_at=? WHERE locked_at IS NULL", (now,))


def resources(db: Connection) -> Resources:
    read = db.exec_driver_sql
    locations = tuple(Place(*r) for r in read(
        "SELECT id,name,0 FROM location WHERE archived_at IS NULL ORDER BY name_key"
    ))
    balances = {(mid, lid): value for mid, lid, value in read("""
        SELECT material_id,location_id,sum(delta) FROM material_movement GROUP BY material_id,location_id
    """)}
    supplies = []
    for row in read("""
        SELECT m.name,p.type,p.unit_code,p.location_id,p.price_rate,coalesce(p.supplier,''),p.threshold,m.id
        FROM material_profile p JOIN material m ON p.material_id=m.id ORDER BY m.name_key
    """):
        profile = MaterialProfile(*row)
        places = tuple(Place(p.id, p.name, balances.get((profile.id, p.id), 0)) for p in locations)
        supplies.append(Supply(profile, places))
    machines = tuple(Equipment(*r[:5], bool(r[5]), r[6], r[7], bool(r[8])) for r in read("""
        SELECT m.name,t.name,coalesce(m.model,''),m.power_w,m.hourly,m.includes_energy,
               coalesce(m.notes,''),m.id,m.archived_at IS NOT NULL
        FROM machine m JOIN technology t ON t.id=m.technology_id ORDER BY m.name_key
    """))
    names = tuple(read("""SELECT name FROM material WHERE archived_at IS NULL AND id NOT IN
                       (SELECT material_id FROM material_profile) ORDER BY name_key""").scalars())
    technologies = tuple(read("SELECT name FROM technology WHERE archived_at IS NULL ORDER BY name_key").scalars())
    return Resources(currency(db)[0], locations, names, technologies, tuple(supplies), machines)


def material_entries(db: Connection, where: str = "", args: tuple[str, ...] = ()) -> Iterator[MaterialEntry]:
    query = """
        SELECT m.id,m.material_id,m.location_id,m.reason,m.delta,p.business_day,p.note,m.reversal_of,
               p.id,p.posted_at,c.id IS NOT NULL,l.name,p.reference
        FROM material_movement m JOIN posting p ON p.id=m.posting_id JOIN location l ON l.id=m.location_id
        LEFT JOIN material_movement c ON c.reversal_of=m.id
    """ + where + " ORDER BY p.posted_at,p.id,m.line_no"
    for r in db.exec_driver_sql(query, args):
        command = MaterialMove(*r[1:5], date.fromisoformat(r[5]), r[6] or "", r[7], r[8])
        yield MaterialEntry(r[0], command, r[9], bool(r[10]), r[11], r[12] or "")


def available(supply: Supply, location: str, delta: int) -> Place:
    place = next((p for p in supply.places if p.id == location), None)
    if place is None:
        raise CatalogError("Restore the stock location before posting.")
    profile = supply.profile
    checked(abs(delta), profile.unit)
    if place.balance + delta < 0:
        raise CatalogError(f"{profile.name} at {place.name} has {amount(place.balance, profile.unit)}. "
                           f"This change requires {amount(-delta, profile.unit)}.")
    whole(place.balance + delta, "Resulting material balance")
    whole(supply.total + delta, "Material total")
    return place


class Profiles:
    def __init__(self, root: Path, clock: Callable[[], int] = time.time_ns) -> None:
        self.db = root / DATABASE
        self.clock = clock

    def resources(self) -> Resources:
        with transaction(self.db) as db:
            return resources(db)

    def save_material(self, profile: MaterialProfile) -> str:
        name = clean_name(profile.name, "Material")
        kind = clean_name(profile.kind, "Material type")
        check_text(profile.supplier)
        compatible(profile.unit)
        if profile.threshold is not None:
            checked(profile.threshold, profile.unit, zero=True)
        if profile.rate is not None:
            whole(profile.rate, "Price")
        with transaction(self.db, write=True) as db:
            _place(db, profile.location)
            existing = db.exec_driver_sql("SELECT id FROM material WHERE name_key=?", (key(name),)).scalar()
            if profile.id:
                old = resources(db).supply(profile.id).profile
                if existing and existing != profile.id:
                    raise CatalogError("A different material already has this name.")
                if profile.unit not in compatible(old.unit):
                    raise CatalogError("Keep the original measurement type. Create a separate material instead.")
                mid = profile.id
                db.exec_driver_sql("UPDATE material SET name=?,name_key=? WHERE id=?", (name, key(name), mid))
            else:
                mid = _label(db, "material", name)
                if db.exec_driver_sql("SELECT 1 FROM material_profile WHERE material_id=?", (mid,)).first():
                    raise CatalogError("This material already has a profile. Edit it instead.")
            if profile.rate is not None:
                lock_currency(db, self.clock() // 1000)
            db.exec_driver_sql("""
                INSERT INTO material_profile VALUES (?,?,?,?,?,?,?) ON CONFLICT(material_id) DO UPDATE SET
                type=excluded.type,unit_code=excluded.unit_code,supplier=excluded.supplier,
                price_rate=excluded.price_rate,threshold=excluded.threshold,location_id=excluded.location_id
            """, (mid, kind, profile.unit, profile.supplier or None, profile.rate, profile.threshold, profile.location))
            return mid

    def history(self, mid: str) -> tuple[MaterialEntry, ...]:
        with transaction(self.db) as db:
            return tuple(material_entries(db, " WHERE m.material_id=?", (mid,)))

    def post_material(self, move: MaterialMove) -> str:
        move.validate()
        with transaction(self.db, write=True) as db:
            prior = next(material_entries(db, " WHERE p.id=?", (move.operation,)), None)
            if prior and prior.move == move:
                return prior.id
            if db.exec_driver_sql("SELECT 1 FROM posting WHERE id=?", (move.operation,)).first():
                raise CatalogError("This operation was used for a different movement.")
            supply = resources(db).supply(move.material)
            available(supply, move.location, move.delta)
            if move.reason == "opening" and db.exec_driver_sql(
                "SELECT 1 FROM material_movement WHERE material_id=? AND location_id=? LIMIT 1",
                (move.material, move.location),
            ).first():
                raise CatalogError("Opening must be first at this location. Use an adjustment.")
            reversal = None
            if move.reversal_of:
                original = next(material_entries(db, " WHERE m.id=?", (move.reversal_of,)), None)
                if (not original or original.reversed or original.move.reversal_of or original.move.reason == "job"
                        or original.move.material != move.material or original.move.location != move.location
                        or original.move.delta != -move.delta):
                    raise CatalogError("Reverse only an original material movement once. Correct jobs in Production.")
                reversal = original.move.operation
            now = stamp(db, self.clock() // 1000)
            db.exec_driver_sql("INSERT INTO posting VALUES (?,?,?,?,NULL,?,?)",
                               (move.operation, "correction" if reversal else "material", move.day.isoformat(),
                                now, move.note or None, reversal))
            ident = uuid4().hex
            db.exec_driver_sql("INSERT INTO material_movement VALUES (?,?,1,?,?,?,?,?)",
                               (ident, move.operation, move.material, move.location, move.delta,
                                move.reason, move.reversal_of))
            return ident

    def save_machine(self, machine: Equipment) -> str:
        name, tech = clean_name(machine.name, "Machine"), clean_name(machine.technology, "Technology")
        check_text(machine.notes)
        check_text(machine.model)
        for value in (machine.watts, machine.hourly):
            if value is not None:
                whole(value, "Power or rate")
        if type(machine.inclusive) is not bool:
            raise CatalogError("Specify how electricity is charged.")
        with transaction(self.db, write=True) as db:
            row = db.exec_driver_sql("SELECT id FROM machine WHERE name_key=?", (key(name),)).scalar()
            if row and row != machine.id:
                raise CatalogError("Choose a different machine name or restore the original.")
            if machine.id:
                resources(db).machine(machine.id)
            mid = machine.id or uuid4().hex
            if machine.hourly is not None:
                lock_currency(db, self.clock() // 1000)
            db.exec_driver_sql("""
                INSERT INTO machine VALUES (?,?,?,?,?,?,?,?,?,NULL) ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,name_key=excluded.name_key,technology_id=excluded.technology_id,
                model=excluded.model,power_w=excluded.power_w,hourly=excluded.hourly,
                includes_energy=excluded.includes_energy,notes=excluded.notes
            """, (mid, name, key(name), _label(db, "technology", tech), machine.model or None,
                  machine.watts, machine.hourly, int(machine.inclusive), machine.notes or None))
            return mid

    def archive_machine(self, mid: str, archived: bool) -> None:
        with transaction(self.db, write=True) as db:
            if db.exec_driver_sql("UPDATE machine SET archived_at=? WHERE id=?",
                                  (self.clock() // 1000 if archived else None, mid)).rowcount != 1:
                raise CatalogError("Choose an existing machine.")
