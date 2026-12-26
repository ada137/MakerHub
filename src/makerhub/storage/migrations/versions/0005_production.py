"""Production ledger, resource profiles, versioned recipes and immutable actuals."""

from alembic import op

revision = "0005_production"
down_revision = "0004_mvp"


def upgrade() -> None:
    db = op.get_bind().exec_driver_sql
    uid = """id TEXT PRIMARY KEY CHECK(length(id)=32 AND id NOT GLOB '*[^0-9a-f]*')"""
    ref = "ON UPDATE RESTRICT ON DELETE RESTRICT"
    label = "TEXT NOT NULL CHECK(length(trim(label)) BETWEEN 1 AND 200 AND instr(label,char(0))=0)"
    name = "TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 200 AND instr(name,char(0))=0)"
    # Widen the two CHECK domains together with their dependants on the migration copy.
    # Defer self references until the end of this transaction. Foreign keys stay enabled.
    db("PRAGMA defer_foreign_keys=ON")
    for table in ("stock_movement", "posting", "cost_material", "unit"):
        db(f"CREATE TEMP TABLE saved_{table} AS SELECT * FROM {table}")
        db(f"DROP TABLE {table}")
    db(f"""CREATE TABLE posting (
        {uid}, kind TEXT NOT NULL CHECK(kind IN ('manual','correction','material','job')),
        business_day TEXT NOT NULL CHECK(length(business_day)=10 AND date(business_day) IS business_day),
        posted_at INTEGER NOT NULL CHECK(posted_at>=0), reference TEXT, note TEXT,
        reverses TEXT UNIQUE REFERENCES posting(id) {ref},
        CONSTRAINT ck_correction CHECK((kind='correction')=(reverses IS NOT NULL) AND reverses IS NOT id)
    ) STRICT""")
    db("CREATE INDEX posting_day ON posting(business_day,id)")
    db("CREATE INDEX posting_sequence ON posting(posted_at,id)")
    db(f"""CREATE TABLE stock_movement (
        {uid}, posting_id TEXT NOT NULL REFERENCES posting(id) {ref},
        line_no INTEGER NOT NULL CHECK(line_no>0), product_id TEXT NOT NULL REFERENCES product(id) {ref},
        location_id TEXT NOT NULL REFERENCES location(id) {ref}, delta INTEGER NOT NULL,
        reason TEXT NOT NULL, reversal_of TEXT UNIQUE REFERENCES stock_movement(id) {ref},
        UNIQUE(posting_id,line_no),
        CONSTRAINT ck_sign CHECK(
            (delta>0 AND reason IN ('opening','production','return')) OR
            (delta<0 AND reason IN ('use','gift','damage','sale')) OR
            (delta<>0 AND reason IN ('adjustment','reversal'))),
        CONSTRAINT ck_reversal CHECK((reason='reversal')=(reversal_of IS NOT NULL) AND reversal_of IS NOT id)
    ) STRICT""")
    db("CREATE UNIQUE INDEX one_opening ON stock_movement(product_id,location_id) WHERE reason='opening'")
    db("CREATE INDEX stock_place ON stock_movement(product_id,location_id,posting_id)")
    db("CREATE INDEX stock_location ON stock_movement(location_id)")
    db("CREATE INDEX stock_product ON stock_movement(product_id)")
    db("""CREATE TABLE unit (
        code TEXT PRIMARY KEY, dimension TEXT NOT NULL CHECK(dimension IN ('mass','area','count','volume')),
        base_factor INTEGER NOT NULL CHECK(base_factor>0)
    ) STRICT""")
    db(f"""CREATE TABLE cost_material (
        sheet_id TEXT NOT NULL REFERENCES cost_sheet(id) {ref}, line_no INTEGER NOT NULL CHECK(line_no>0),
        label {label}, quantity INTEGER NOT NULL CHECK(quantity>0), price_unit TEXT NOT NULL REFERENCES unit(code) {ref},
        price_rate INTEGER CHECK(price_rate>=0), PRIMARY KEY(sheet_id,line_no)
    ) STRICT""")
    db("CREATE INDEX material_price_unit ON cost_material(price_unit)")
    for table in ("posting", "stock_movement", "unit", "cost_material"):
        db(f"INSERT INTO {table} SELECT * FROM saved_{table}")
        if db(f"SELECT * FROM saved_{table} EXCEPT SELECT * FROM {table}").first():
            raise RuntimeError("Historical row mismatch during upgrade.")
        db(f"DROP TABLE saved_{table}")
    db("INSERT INTO unit VALUES ('mL','volume',1),('L','volume',1000)")

    db(f"""CREATE TABLE material_profile (
        material_id TEXT PRIMARY KEY REFERENCES material(id) {ref},
        type TEXT NOT NULL CHECK(length(trim(type)) BETWEEN 1 AND 200), unit_code TEXT NOT NULL REFERENCES unit(code) {ref},
        supplier TEXT, price_rate INTEGER CHECK(price_rate>=0), threshold INTEGER CHECK(threshold>=0),
        location_id TEXT NOT NULL REFERENCES location(id) {ref}
    ) STRICT""")
    db(f"""CREATE TABLE material_movement (
        {uid}, posting_id TEXT NOT NULL REFERENCES posting(id) {ref}, line_no INTEGER NOT NULL CHECK(line_no>0),
        material_id TEXT NOT NULL REFERENCES material_profile(material_id) {ref},
        location_id TEXT NOT NULL REFERENCES location(id) {ref}, delta INTEGER NOT NULL CHECK(delta<>0),
        reason TEXT NOT NULL, reversal_of TEXT UNIQUE REFERENCES material_movement(id) {ref},
        UNIQUE(posting_id,line_no),
        CHECK((delta>0 AND reason IN ('opening','receipt')) OR (delta<0 AND reason IN ('use','job'))
              OR reason IN ('adjustment','reversal')),
        CHECK((reason='reversal')=(reversal_of IS NOT NULL) AND reversal_of IS NOT id)
    ) STRICT""")
    db("CREATE UNIQUE INDEX material_open ON material_movement(material_id,location_id) WHERE reason='opening'")
    db("CREATE INDEX material_place ON material_movement(material_id,location_id,posting_id)")
    db("CREATE INDEX material_location ON material_movement(location_id)")
    db(f"""CREATE TABLE machine (
        {uid}, name {name}, name_key TEXT NOT NULL UNIQUE CHECK(length(name_key)>0),
        technology_id TEXT NOT NULL REFERENCES technology(id) {ref}, model TEXT,
        power_w INTEGER CHECK(power_w>=0), hourly INTEGER CHECK(hourly>=0),
        includes_energy INTEGER NOT NULL CHECK(includes_energy IN (0,1)),
        notes TEXT, archived_at INTEGER CHECK(archived_at>=0)
    ) STRICT""")
    db(f"""CREATE TABLE recipe (
        {uid}, product_id TEXT NOT NULL REFERENCES product(id) {ref}, name {name},
        version INTEGER NOT NULL CHECK(version>0), created_at INTEGER NOT NULL CHECK(created_at>=0),
        UNIQUE(product_id,name,version), UNIQUE(product_id,id)
    ) STRICT""")
    db(f"""CREATE TABLE recipe_step (
        {uid}, recipe_id TEXT NOT NULL REFERENCES recipe(id) {ref}, ordinal INTEGER NOT NULL CHECK(ordinal>0),
        name {name}, machine_id TEXT REFERENCES machine(id) {ref}, duration_s INTEGER NOT NULL CHECK(duration_s>=0),
        settings TEXT, UNIQUE(recipe_id,ordinal)
    ) STRICT""")
    db(f"""CREATE TABLE recipe_material (
        step_id TEXT NOT NULL REFERENCES recipe_step(id) {ref},
        material_id TEXT NOT NULL REFERENCES material_profile(material_id) {ref},
        quantity INTEGER NOT NULL CHECK(quantity>0), PRIMARY KEY(step_id,material_id)
    ) STRICT""")
    db(f"""CREATE TABLE recipe_asset_revision (
        step_id TEXT NOT NULL REFERENCES recipe_step(id) {ref},
        revision_id TEXT NOT NULL REFERENCES asset_revision(id) {ref}, PRIMARY KEY(step_id,revision_id)
    ) STRICT""")
    db(f"""CREATE TABLE production_job (
        {uid}, product_id TEXT NOT NULL, recipe_id TEXT NOT NULL, business_day TEXT NOT NULL
            CHECK(length(business_day)=10 AND date(business_day) IS business_day),
        planned INTEGER NOT NULL CHECK(planned>0), good INTEGER CHECK(good>=0), rejected INTEGER CHECK(rejected>=0),
        location_id TEXT NOT NULL REFERENCES location(id) {ref},
        sheet_id TEXT UNIQUE, posting_id TEXT UNIQUE REFERENCES posting(id) {ref},
        FOREIGN KEY(product_id,recipe_id) REFERENCES recipe(product_id,id) {ref},
        FOREIGN KEY(product_id,sheet_id) REFERENCES cost_sheet(product_id,id) {ref},
        CHECK((good IS NULL AND rejected IS NULL AND sheet_id IS NULL AND posting_id IS NULL)
           OR (good IS NOT NULL AND rejected IS NOT NULL AND (good>0 OR rejected>0)
               AND sheet_id IS NOT NULL AND posting_id IS NOT NULL AND posting_id=id))
    ) STRICT""")
    db("CREATE INDEX job_date ON production_job(business_day,product_id)")
    db("CREATE INDEX job_product ON production_job(product_id,business_day)")
    db(f"""CREATE TABLE job_step (
        {uid}, job_id TEXT NOT NULL REFERENCES production_job(id) {ref},
        step_id TEXT NOT NULL REFERENCES recipe_step(id) {ref}, machine_id TEXT REFERENCES machine(id) {ref},
        duration_s INTEGER NOT NULL CHECK(duration_s>=0), settings TEXT,
        cost_line INTEGER CHECK(cost_line>0), UNIQUE(job_id,step_id), UNIQUE(job_id,cost_line),
        CHECK((machine_id IS NULL AND cost_line IS NULL)
           OR (machine_id IS NOT NULL AND duration_s>0 AND cost_line IS NOT NULL))
    ) STRICT""")
    db(f"""CREATE TABLE job_consumption (
        job_step_id TEXT NOT NULL REFERENCES job_step(id) {ref}, line_no INTEGER NOT NULL CHECK(line_no>0),
        material_id TEXT NOT NULL REFERENCES material_profile(material_id) {ref},
        location_id TEXT NOT NULL REFERENCES location(id) {ref}, quantity INTEGER NOT NULL CHECK(quantity>0),
        cost_line INTEGER NOT NULL CHECK(cost_line>0), movement_id TEXT NOT NULL UNIQUE REFERENCES material_movement(id) {ref},
        PRIMARY KEY(job_step_id,line_no)
    ) STRICT""")
    # Other references are covered by primary keys, unique constraints or ledger indexes.
    for table, columns in (
        ("material_profile", "unit_code"), ("material_profile", "location_id"),
        ("machine", "technology_id"), ("recipe_step", "machine_id"),
        ("recipe_material", "material_id"), ("recipe_asset_revision", "revision_id"),
        ("production_job", "location_id"), ("production_job", "product_id,recipe_id"),
        ("production_job", "product_id,sheet_id"), ("job_step", "step_id"),
        ("job_step", "machine_id"), ("job_consumption", "material_id"), ("job_consumption", "location_id"),
    ):
        index = f"{table}_{columns.replace(',', '_')}"
        db(f"CREATE INDEX {index} ON {table}({columns})")
    db("""CREATE TRIGGER job_final BEFORE UPDATE ON production_job
          WHEN OLD.posting_id IS NOT NULL OR NEW.posting_id IS NULL OR OLD.id<>NEW.id
               OR OLD.product_id<>NEW.product_id OR OLD.recipe_id<>NEW.recipe_id
               OR OLD.planned<>NEW.planned OR OLD.business_day<>NEW.business_day OR OLD.location_id<>NEW.location_id
          BEGIN SELECT RAISE(ABORT,'Job is fixed'); END""")
    db("""CREATE TRIGGER job_keep BEFORE DELETE ON production_job
          BEGIN SELECT RAISE(ABORT,'Keep job history'); END""")
    for table in ("posting", "stock_movement", "unit", "cost_material", "material_movement",
                  "recipe", "recipe_step", "recipe_material", "recipe_asset_revision", "job_step", "job_consumption"):
        for action in ("update", "delete"):
            db(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'History is immutable'); END""")
    if db("PRAGMA foreign_key_check").first():
        raise RuntimeError("Invalid history after upgrade.")


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
