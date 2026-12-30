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


def _corrections(db: Connection, table: str, item: str, *, net_jobs: bool = False) -> None:
    # Incrementally posted jobs have a single net debit, checked separately below.
    exclude = """NOT EXISTS (SELECT 1 FROM job_output o WHERE o.job_id=coalesce(p.reverses,p.id))
                 AND """ if net_jobs else ""
    _check(db.exec_driver_sql(f"""
        SELECT 1 FROM {table} m JOIN posting p ON p.id=m.posting_id
        LEFT JOIN {table} old ON old.id=m.reversal_of
        LEFT JOIN posting correction ON correction.reverses=p.id
        LEFT JOIN {table} c ON c.reversal_of=m.id
        WHERE {exclude}(p.reverses IS NOT old.posting_id OR correction.id IS NOT c.posting_id
           OR old.reversal_of IS NOT NULL OR m.delta<>-old.delta OR m.{item}<>old.{item}
           OR m.location_id<>old.location_id OR m.line_no<>old.line_no) LIMIT 1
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


def _outputs(db: Connection, meter: Meter) -> None:
    read = db.exec_driver_sql
    _check(read("SELECT count(*) FROM production_settings").scalar_one() == 1)
    _check(not read("""
        SELECT 1 FROM job_output o JOIN posting p ON p.id=o.posting_id
        JOIN production_job j ON j.id=o.job_id LEFT JOIN stock_movement m ON m.posting_id=p.id
        WHERE p.kind<>'job' OR m.id IS NULL OR NOT j.started OR o.revision>j.revision
           OR (j.posting_id IS NOT NULL AND o.revision>=j.revision)
           OR (o.revision=j.revision AND o.rejected IS NOT j.rejected)
           OR m.product_id<>j.product_id OR m.location_id<>j.location_id
           OR EXISTS (SELECT 1 FROM posting c WHERE c.reverses=p.id)
           OR EXISTS (SELECT 1 FROM material_movement t WHERE t.posting_id=p.id)
           OR EXISTS (SELECT 1 FROM production_job a WHERE a.id=p.id) LIMIT 1
    """).first())
    for row in read("""
        SELECT j.id,j.product_id,j.location_id,j.planned,j.good,j.archived,j.cost_method,j.revision,
               p.posted_at,p.note,m.delta,m.reason,m.product_id AS product,m.location_id AS place,
               c.id AS undo,u.delta AS debit,u.reason AS reason_undo,u.product_id AS item,u.location_id AS loc
        FROM production_job j LEFT JOIN posting p ON p.id=j.posting_id
        LEFT JOIN stock_movement m ON m.posting_id=p.id
        LEFT JOIN posting c ON c.reverses=p.id LEFT JOIN stock_movement u ON u.posting_id=c.id
    """):
        meter.tick()
        accepted, last = 0, -1
        for qty, rejected, posted, delta, reason, note in read("""
            SELECT o.accepted,o.rejected,p.posted_at,m.delta,m.reason,p.note
            FROM job_output o JOIN posting p ON p.id=o.posting_id JOIN stock_movement m ON m.posting_id=p.id
            WHERE o.job_id=? ORDER BY o.revision
        """, (row.id,)):
            check_balance(qty, rejected)
            _check(posted > last and qty == accepted + delta)
            _check(reason == ("production" if delta > 0 else "adjustment") and (delta > 0 or bool((note or "").strip())))
            accepted, last = qty, posted
        _check(not row.archived or last >= 0)
        if not row.cost_method:
            _check(accepted == (row.good or 0))
            continue
        _check(row.posted_at > last)
        _check(row.cost_method == "legacy" or row.good == row.planned or bool((row.note or "").strip()))
        delta = row.good - accepted
        _check((row.delta or 0) == delta)
        _check(delta >= 0 or bool((row.note or "").strip()))
        if delta:
            _check(row.product == row.product_id and row.place == row.location_id)
            _check(row.reason == ("production" if delta > 0 else "adjustment"))
        if row.undo and last >= 0:
            _check((row.debit or 0) == -row.good)
            if row.good:
                _check(row.reason_undo == "adjustment" and row.item == row.product_id and row.loc == row.location_id)


def _adjustments(db: Connection, meter: Meter) -> None:
    """A later price may change rates but must use the recorded quantities and time."""
    read = db.exec_driver_sql
    for job, sid, day, reason in read("SELECT job_id,sheet_id,business_day,reason FROM job_cost"):
        meter.tick()
        date.fromisoformat(day)
        _check(bool(reason.strip()))
        if not sid:
            continue
        consumed = read("""
            SELECT c.cost_line,c.quantity,u.dimension FROM job_consumption c
            JOIN job_step w ON w.id=c.job_step_id JOIN material_profile mp ON mp.material_id=c.material_id
            JOIN unit u ON u.code=mp.unit_code WHERE w.job_id=? ORDER BY c.cost_line
        """, (job,)).all()
        priced = read("""
            SELECT c.line_no,c.quantity,u.dimension FROM cost_material c JOIN unit u ON u.code=c.price_unit
            WHERE c.sheet_id=? ORDER BY c.line_no
        """, (sid,)).all()
        _check(consumed == priced)
        duration = read("""
            SELECT w.duration_s FROM job_step w LEFT JOIN recipe_step s ON s.id=w.step_id
            WHERE w.job_id=? AND w.machine_id IS NOT NULL ORDER BY s.ordinal
        """, (job,)).scalars().all()
        billed = read("SELECT duration_s FROM cost_machine WHERE sheet_id=? ORDER BY line_no", (sid,)).scalars().all()
        _check(duration == billed)


def validate_production(db: Connection, meter: Meter, *, refreshed: bool) -> None:
    read = db.exec_driver_sql

    def reject(query: str) -> None:
        _check(read(query + " LIMIT 1").first() is None)

    if refreshed:
        _outputs(db, meter)
    _corrections(db, "stock_movement", "product_id", net_jobs=refreshed)
    _corrections(db, "material_movement", "material_id")
    _materials(db, meter)
    for name, normalized in read("SELECT name,name_key FROM machine"):
        _check(key(name) == normalized)
    if not currency(db)[1]:
        reject("SELECT 1 FROM machine WHERE hourly IS NOT NULL")
        reject("SELECT 1 FROM material_profile WHERE price_rate IS NOT NULL")
        reject("SELECT 1 FROM production_job WHERE sheet_id IS NOT NULL")
        if refreshed:
            reject("SELECT 1 FROM production_job WHERE estimate_total IS NOT NULL")
            reject("SELECT 1 FROM job_cost")

    if refreshed:
        _adjustments(db, meter)
        reject("""SELECT 1 FROM job_cost a JOIN production_job j ON j.id=a.job_id
                  LEFT JOIN cost_sheet cs ON cs.id=a.sheet_id
                  WHERE j.posting_id IS NULL OR (a.sheet_id IS NOT NULL AND
                  (cs.good_units<>j.good OR cs.product_id<>j.product_id OR cs.batch_total IS NULL
                   OR EXISTS (SELECT 1 FROM production_job b WHERE b.sheet_id=a.sheet_id)))
                  OR (a.revision>1 AND NOT EXISTS (SELECT 1 FROM job_cost b
                     WHERE b.job_id=a.job_id AND b.revision=a.revision-1))""")
        reject("""SELECT 1 FROM production_job j
                  WHERE (j.cost_method='legacy' AND (j.recipe_id IS NULL OR j.revision<>0))
                     OR (j.cost_method IS NOT NULL AND j.cost_method<>'legacy' AND j.revision=0)""")
    progress = "AND NOT EXISTS (SELECT 1 FROM job_output o WHERE o.posting_id=p.id)" if refreshed else ""
    reject(f"""SELECT 1 FROM posting p LEFT JOIN posting parent ON p.reverses=parent.id
              WHERE parent.kind='correction' OR p.posted_at<=parent.posted_at
              OR (p.kind='job' AND NOT EXISTS (SELECT 1 FROM production_job j WHERE j.posting_id=p.id) {progress})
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
    old_output = "" if refreshed else """
                 OR (j.good>0)<>(m.id IS NOT NULL) OR j.good<>m.delta OR m.reason<>'production'
                 OR j.product_id<>m.product_id OR j.location_id<>m.location_id"""
    differing = "j.cost_method='legacy' AND " if refreshed else ""
    reject(f"""SELECT 1 FROM production_job j JOIN posting p ON j.posting_id=p.id
              LEFT JOIN cost_sheet cs ON cs.id=j.sheet_id LEFT JOIN stock_movement m ON m.posting_id=p.id
              WHERE p.kind<>'job' OR ({differing}j.business_day<>p.business_day) OR j.good<>cs.good_units
                 OR ({differing}j.good+j.rejected<>j.planned AND length(trim(coalesce(p.note,'')))=0)
                 {old_output}
                 OR (j.recipe_id IS NOT NULL AND (SELECT count(*) FROM job_step w WHERE w.job_id=j.id)
                    <>(SELECT count(*) FROM recipe_step s WHERE s.recipe_id=j.recipe_id))
                 OR (SELECT count(*) FROM job_step w WHERE w.job_id=j.id AND w.cost_line IS NOT NULL)
                    <>(SELECT count(*) FROM cost_machine cm WHERE cm.sheet_id=j.sheet_id)
                 OR (j.sheet_id IS NOT NULL AND (SELECT count(*) FROM material_movement mm WHERE mm.posting_id=p.id)
                    <>(SELECT count(*) FROM cost_material cm WHERE cm.sheet_id=j.sheet_id))""")
    reject("""SELECT 1 FROM job_step w JOIN production_job j ON w.job_id=j.id
              LEFT JOIN recipe_step s ON w.step_id=s.id LEFT JOIN cost_machine cm
              ON cm.sheet_id=j.sheet_id AND cm.line_no=w.cost_line
              WHERE j.posting_id IS NULL OR s.recipe_id IS NOT j.recipe_id
              OR (j.sheet_id IS NOT NULL AND w.machine_id IS NOT NULL AND w.duration_s>0
                  AND (cm.sheet_id IS NULL OR cm.duration_s<>w.duration_s))""")
    reject("""SELECT 1 FROM job_consumption c JOIN job_step w ON c.job_step_id=w.id
              JOIN production_job j ON w.job_id=j.id JOIN material_movement m ON m.id=c.movement_id
              JOIN material_profile mp ON mp.material_id=c.material_id JOIN unit u ON mp.unit_code=u.code
              LEFT JOIN cost_material cm ON cm.sheet_id=j.sheet_id AND cm.line_no=c.cost_line
              LEFT JOIN unit price ON cm.price_unit=price.code
              WHERE (j.sheet_id IS NOT NULL AND
                    (cm.sheet_id IS NULL OR cm.quantity<>c.quantity OR price.dimension<>u.dimension))
                 OR m.posting_id<>j.posting_id OR m.line_no<>c.cost_line OR m.material_id<>c.material_id
                 OR m.location_id<>c.location_id OR m.delta<>-c.quantity""")
    for day, good, rejected in read("SELECT business_day,good,rejected FROM production_job"):
        meter.tick()
        date.fromisoformat(day)
        if good is not None:
            check_balance(good, rejected)
