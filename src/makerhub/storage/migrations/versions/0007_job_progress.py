"""Editable plans, incremental output, optional inputs and append-only cost revisions."""

from alembic import op

revision = "0007_job_progress"
down_revision = "0006_sales"


def upgrade() -> None:
    db = op.get_bind().exec_driver_sql
    uid = "id TEXT PRIMARY KEY CHECK(length(id)=32 AND id NOT GLOB '*[^0-9a-f]*')"
    day = "TEXT NOT NULL CHECK(length(business_day)=10 AND date(business_day) IS business_day)"
    # The guarded migration copy keeps foreign keys enabled. Restore all original
    # columns and row order before checking references, including old reversals.
    db("PRAGMA defer_foreign_keys=ON")
    tables = ("recipe", "production_job", "job_step")
    for table in reversed(tables):
        db(f"CREATE TEMP TABLE saved_{table} AS SELECT * FROM {table} ORDER BY rowid")
        db(f"DROP TABLE {table}")
    db(f"""CREATE TABLE recipe (
        {uid}, product_id TEXT NOT NULL REFERENCES product(id),
        name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 200 AND instr(name,char(0))=0),
        version INTEGER NOT NULL CHECK(version>0), created_at INTEGER NOT NULL CHECK(created_at>=0),
        scope TEXT NOT NULL DEFAULT '' CHECK(scope='' OR scope=id),
        UNIQUE(product_id,name,scope,version), UNIQUE(product_id,id)
    ) STRICT""")
    db(f"""CREATE TABLE production_job (
        {uid}, product_id TEXT NOT NULL REFERENCES product(id), recipe_id TEXT, business_day {day},
        planned INTEGER NOT NULL CHECK(planned>0), good INTEGER CHECK(good>=0), rejected INTEGER CHECK(rejected>=0),
        location_id TEXT NOT NULL REFERENCES location(id),
        sheet_id TEXT UNIQUE, posting_id TEXT UNIQUE REFERENCES posting(id) CHECK(posting_id=id),
        revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
        started INTEGER NOT NULL DEFAULT 0 CHECK(started IN (0,1)),
        cancelled INTEGER NOT NULL DEFAULT 0 CHECK(cancelled IN (0,1)),
        archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)),
        notes TEXT NOT NULL DEFAULT '',
        estimate_method TEXT NOT NULL DEFAULT 'skip' CHECK(estimate_method IN ('manual','calculate','skip')),
        estimate_total INTEGER CHECK(estimate_total>=0),
        cost_method TEXT CHECK(cost_method IN ('legacy','manual','calculate','skip')),
        manual_total INTEGER CHECK(manual_total>=0),
        FOREIGN KEY(product_id,recipe_id) REFERENCES recipe(product_id,id),
        FOREIGN KEY(product_id,sheet_id) REFERENCES cost_sheet(product_id,id),
        CHECK((good IS NULL)=(rejected IS NULL)),
        CHECK(good IS NULL OR good=0 OR started=1),
        CHECK(estimate_method<>'manual' OR estimate_total IS NOT NULL),
        CHECK(estimate_method<>'skip' OR estimate_total IS NULL),
        CHECK((coalesce(cost_method,'')='manual')=(manual_total IS NOT NULL)),
        CHECK((posting_id IS NULL AND sheet_id IS NULL AND cost_method IS NULL) OR
              (posting_id IS NOT NULL AND good IS NOT NULL AND (good>0 OR rejected>0)
               AND cancelled=0 AND archived=0 AND started=1 AND cost_method IS NOT NULL
               AND (cost_method='skip')=(sheet_id IS NULL)))
    ) STRICT""")
    db(f"""CREATE TABLE job_step (
        {uid}, job_id TEXT NOT NULL REFERENCES production_job(id),
        step_id TEXT REFERENCES recipe_step(id), machine_id TEXT REFERENCES machine(id),
        duration_s INTEGER NOT NULL CHECK(duration_s>=0), settings TEXT,
        cost_line INTEGER CHECK(cost_line>0), UNIQUE(job_id,step_id), UNIQUE(job_id,cost_line),
        CHECK(cost_line IS NULL OR (machine_id IS NOT NULL AND duration_s>0))
    ) STRICT""")
    for table in tables:
        columns = ",".join(row[1] for row in db(f"PRAGMA table_info(saved_{table})"))
        extra = ",started,cost_method" if table == "production_job" else ""
        values = ",posting_id IS NOT NULL,CASE WHEN posting_id IS NOT NULL THEN 'legacy' END" if extra else ""
        db(f"INSERT INTO {table}({columns}{extra}) SELECT {columns}{values} FROM saved_{table} ORDER BY rowid")
        if db(f"SELECT * FROM saved_{table} EXCEPT SELECT {columns} FROM {table}").first():
            raise RuntimeError("Historical row mismatch during production upgrade.")
        db(f"DROP TABLE saved_{table}")
    db("CREATE INDEX job_date ON production_job(business_day,product_id)")
    db("CREATE INDEX job_product ON production_job(product_id,business_day)")
    for table, columns in (("production_job", "location_id"), ("production_job", "product_id,recipe_id"),
                           ("production_job", "product_id,sheet_id"), ("job_step", "step_id"),
                           ("job_step", "machine_id")):
        db(f"CREATE INDEX {table}_{columns.replace(',', '_')} ON {table}({columns})")
    db("CREATE UNIQUE INDEX quick_step ON job_step(job_id) WHERE step_id IS NULL")
    db("""CREATE TABLE job_output (
        posting_id TEXT PRIMARY KEY REFERENCES posting(id), job_id TEXT NOT NULL REFERENCES production_job(id),
        revision INTEGER NOT NULL CHECK(revision>0), accepted INTEGER NOT NULL CHECK(accepted>=0),
        rejected INTEGER NOT NULL CHECK(rejected>=0), UNIQUE(job_id,revision), CHECK(posting_id<>job_id)
    ) STRICT""")
    db(f"""CREATE TABLE job_cost (
        {uid}, job_id TEXT NOT NULL REFERENCES production_job(id), revision INTEGER NOT NULL CHECK(revision>0),
        business_day {day}, reason TEXT NOT NULL CHECK(length(trim(reason))>0),
        manual_total INTEGER CHECK(manual_total>=0), sheet_id TEXT UNIQUE REFERENCES cost_sheet(id),
        CHECK((manual_total IS NULL)<>(sheet_id IS NULL)), UNIQUE(job_id,revision)
    ) STRICT""")
    db("""CREATE TABLE production_settings (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        require_recipe INTEGER NOT NULL CHECK(require_recipe IN (0,1)),
        track_costs INTEGER NOT NULL CHECK(track_costs IN (0,1)),
        require_estimate INTEGER NOT NULL CHECK(require_estimate IN (0,1)),
        require_material INTEGER NOT NULL CHECK(require_material IN (0,1)),
        require_time INTEGER NOT NULL CHECK(require_time IN (0,1)),
        allow_direct INTEGER NOT NULL CHECK(allow_direct IN (0,1))
    ) STRICT""")
    db("INSERT INTO production_settings VALUES (1,0,1,0,0,0,1)")
    db("""CREATE TRIGGER job_final BEFORE UPDATE ON production_job
          WHEN OLD.posting_id IS NOT NULL OR OLD.id<>NEW.id OR NEW.revision<>OLD.revision+1
             OR (OLD.started AND (NOT NEW.started OR OLD.product_id<>NEW.product_id))
             OR (OLD.location_id<>NEW.location_id AND EXISTS (SELECT 1 FROM job_output WHERE job_id=OLD.id))
          BEGIN SELECT RAISE(ABORT,'Job is fixed'); END""")
    db("""CREATE TRIGGER job_keep BEFORE DELETE ON production_job
          WHEN OLD.posting_id IS NOT NULL OR EXISTS (SELECT 1 FROM job_output WHERE job_id=OLD.id)
          BEGIN SELECT RAISE(ABORT,'Keep job history'); END""")
    for table in ("recipe", "job_step", "job_output", "job_cost"):
        for action in ("update", "delete"):
            db(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'History is immutable'); END""")
    if db("PRAGMA foreign_key_check").first():
        raise RuntimeError("Invalid history after production upgrade.")


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
