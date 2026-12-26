"""Check historical facts independently of current profile prices and machine availability."""

from datetime import date

from sqlalchemy import Connection

from makerhub.domain.assets import Meter
from makerhub.domain.catalog import CatalogError, key
from makerhub.domain.inventory import check_balance
from makerhub.domain.production import checked
from makerhub.storage.costing import currency
from makerhub.storage.resources import material_entries


def _check(ok: bool) -> None:
    if not ok:
        raise CatalogError("Production history is inconsistent. Keep the original and choose a verified copy.")


def _corrections(db: Connection, table: str, item: str) -> None:
    # Each correction mirrors every original line with the opposite quantity and no extras.
    _check(db.exec_driver_sql(f"""
        SELECT 1 FROM {table} m JOIN posting p ON p.id=m.posting_id
        LEFT JOIN {table} old ON old.id=m.reversal_of
        LEFT JOIN posting correction ON correction.reverses=p.id
        LEFT JOIN {table} c ON c.reversal_of=m.id
        WHERE p.reverses IS NOT old.posting_id OR correction.id IS NOT c.posting_id
           OR old.reversal_of IS NOT NULL OR m.delta<>-old.delta OR m.{item}<>old.{item}
           OR m.location_id<>old.location_id OR m.line_no<>old.line_no LIMIT 1
    """).first() is None)


def _materials(db: Connection, meter: Meter) -> None:
    units = {}
    archived = set(db.exec_driver_sql("SELECT id FROM location WHERE archived_at IS NOT NULL").scalars())
    for mid, unit, threshold, lid in db.exec_driver_sql(
        "SELECT material_id,unit_code,threshold,location_id FROM material_profile"
    ):
        _check(lid not in archived)
        units[mid] = unit
        if threshold is not None:
            checked(threshold, unit, zero=True)
    balances, totals = {}, {}
    for entry in material_entries(db):
        meter.tick()
        move = entry.move
        pair = move.material, move.location
        checked(abs(move.delta), units[move.material])
        _check(move.reason != "opening" or pair not in balances)
        _check(move.reason not in ("adjustment", "reversal") or bool(move.note.strip()))
        balances[pair] = check_balance(balances.get(pair, 0), move.delta)
        totals[move.material] = check_balance(totals.get(move.material, 0), move.delta)
    _check(not any(q for (_, lid), q in balances.items() if lid in archived))
    for mid, value in db.exec_driver_sql("SELECT material_id,quantity FROM recipe_material"):
        checked(value, units[mid])


def validate_production(db: Connection, meter: Meter) -> None:
    read = db.exec_driver_sql

    def reject(query: str) -> None:
        _check(read(query + " LIMIT 1").first() is None)

    _corrections(db, "stock_movement", "product_id")
    _corrections(db, "material_movement", "material_id")
    _materials(db, meter)
    for name, normalized in read("SELECT name,name_key FROM machine"):
        _check(key(name) == normalized)
    if not currency(db)[1]:
        reject("SELECT 1 FROM machine WHERE hourly IS NOT NULL")
        reject("SELECT 1 FROM material_profile WHERE price_rate IS NOT NULL")
        reject("SELECT 1 FROM production_job WHERE posting_id IS NOT NULL")

    reject("""SELECT 1 FROM posting p LEFT JOIN posting parent ON p.reverses=parent.id
              WHERE parent.kind='correction' OR p.posted_at<=parent.posted_at
              OR (p.kind='job' AND NOT EXISTS (SELECT 1 FROM production_job j WHERE j.posting_id=p.id))
              OR (p.kind='material' AND (SELECT count(*) FROM material_movement m WHERE m.posting_id=p.id)<>1)""")
    reject("""SELECT 1 FROM stock_movement m JOIN posting p ON m.posting_id=p.id
              WHERE p.kind='material' OR (m.line_no<>1 AND p.kind NOT IN ('sale','sale_return'))""")
    reject("""SELECT 1 FROM material_movement m JOIN posting p ON m.posting_id=p.id
              LEFT JOIN job_consumption c ON c.movement_id=m.id
              WHERE p.kind IN ('manual','sale','sale_return') OR (p.kind='job')<>(m.reason='job')
              OR (p.kind='job')<>(c.movement_id IS NOT NULL)""")
    reject("""SELECT 1 FROM recipe r LEFT JOIN recipe_step s ON s.recipe_id=r.id
              GROUP BY r.id HAVING count(s.id)=0 OR max(s.ordinal)<>count(s.id)""")
    reject("""SELECT 1 FROM recipe_asset_revision pin JOIN recipe_step s ON pin.step_id=s.id
              JOIN recipe r ON r.id=s.recipe_id JOIN asset_revision rev ON pin.revision_id=rev.id
              JOIN asset a ON rev.asset_id=a.id WHERE a.product_id<>r.product_id OR a.mode<>'managed'""")
    reject("""SELECT 1 FROM production_job j JOIN posting p ON j.posting_id=p.id
              JOIN cost_sheet cs ON cs.id=j.sheet_id LEFT JOIN stock_movement m ON m.posting_id=p.id
              WHERE p.kind<>'job' OR j.business_day<>p.business_day OR j.good<>cs.good_units
                 OR (j.good+j.rejected<>j.planned AND length(trim(coalesce(p.note,'')))=0)
                 OR (j.good>0)<>(m.id IS NOT NULL) OR j.good<>m.delta OR m.reason<>'production'
                 OR j.product_id<>m.product_id OR j.location_id<>m.location_id
                 OR (SELECT count(*) FROM job_step w WHERE w.job_id=j.id)
                    <>(SELECT count(*) FROM recipe_step s WHERE s.recipe_id=j.recipe_id)
                 OR (SELECT count(*) FROM job_step w WHERE w.job_id=j.id AND w.cost_line IS NOT NULL)
                    <>(SELECT count(*) FROM cost_machine cm WHERE cm.sheet_id=j.sheet_id)
                 OR (SELECT count(*) FROM material_movement mm WHERE mm.posting_id=p.id)
                    <>(SELECT count(*) FROM cost_material cm WHERE cm.sheet_id=j.sheet_id)""")
    reject("""SELECT 1 FROM job_step w JOIN production_job j ON w.job_id=j.id
              JOIN recipe_step s ON w.step_id=s.id LEFT JOIN cost_machine cm
              ON cm.sheet_id=j.sheet_id AND cm.line_no=w.cost_line
              WHERE j.posting_id IS NULL OR s.recipe_id<>j.recipe_id OR (w.machine_id IS NOT NULL
              AND (cm.sheet_id IS NULL OR cm.duration_s<>w.duration_s))""")
    reject("""SELECT 1 FROM job_consumption c JOIN job_step w ON c.job_step_id=w.id
              JOIN production_job j ON w.job_id=j.id JOIN material_movement m ON m.id=c.movement_id
              JOIN material_profile mp ON mp.material_id=c.material_id JOIN unit u ON mp.unit_code=u.code
              LEFT JOIN cost_material cm ON cm.sheet_id=j.sheet_id AND cm.line_no=c.cost_line
              LEFT JOIN unit price ON cm.price_unit=price.code
              WHERE cm.sheet_id IS NULL OR cm.quantity<>c.quantity OR price.dimension<>u.dimension
                 OR m.posting_id<>j.posting_id OR m.line_no<>c.cost_line OR m.material_id<>c.material_id
                 OR m.location_id<>c.location_id OR m.delta<>-c.quantity""")
    for day, good, rejected in read("SELECT business_day,good,rejected FROM production_job"):
        meter.tick()
        date.fromisoformat(day)
        if good is not None:
            check_balance(good, rejected)
