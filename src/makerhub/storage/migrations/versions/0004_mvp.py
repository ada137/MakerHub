"""Finished stock, immutable batch inputs and effective product costs."""

from uuid import uuid4

from alembic import op

revision = "0004_mvp"
down_revision = "0003_files"


def upgrade() -> None:
    db = op.get_bind().exec_driver_sql
    uid = """id TEXT PRIMARY KEY CONSTRAINT ck_uuid CHECK(
        length(id)=32 AND id NOT GLOB '*[^0-9a-f]*')"""
    ref = "ON UPDATE RESTRICT ON DELETE RESTRICT"
    label = "TEXT NOT NULL CHECK(length(trim(label)) BETWEEN 1 AND 200 AND instr(label,char(0))=0)"
    db(f"""CREATE TABLE location (
        {uid}, name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 200 AND instr(name,char(0))=0),
        name_key TEXT NOT NULL UNIQUE CHECK(length(name_key)>0), archived_at INTEGER CHECK(archived_at>=0)
    ) STRICT""")
    db("INSERT INTO location VALUES (?,'Default','default',NULL)", (uuid4().hex,))
    db(f"""CREATE TABLE product_stock (
        product_id TEXT PRIMARY KEY REFERENCES product(id) {ref},
        default_location_id TEXT NOT NULL REFERENCES location(id) {ref},
        reorder_threshold INTEGER CHECK(reorder_threshold>=0)
    ) STRICT""")
    db("CREATE INDEX stock_default ON product_stock(default_location_id)")
    db(f"""CREATE TABLE posting (
        {uid}, kind TEXT NOT NULL CHECK(kind IN ('manual','correction')),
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
    db("""CREATE TABLE library_currency (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1), code TEXT NOT NULL CHECK(code GLOB '[A-Z][A-Z][A-Z]'),
        minor_digits INTEGER NOT NULL CHECK(minor_digits BETWEEN 0 AND 4), locked_at INTEGER CHECK(locked_at>=0)
    ) STRICT""")
    db("INSERT INTO library_currency VALUES (1,'CZK',2,NULL)")
    db("""CREATE TRIGGER currency_lock BEFORE UPDATE ON library_currency WHEN OLD.locked_at IS NOT NULL
          BEGIN SELECT RAISE(ABORT,'Currency locked'); END""")
    db("""CREATE TRIGGER currency_keep BEFORE DELETE ON library_currency
          BEGIN SELECT RAISE(ABORT,'Currency required'); END""")
    db("""CREATE TABLE unit (
        code TEXT PRIMARY KEY, dimension TEXT NOT NULL CHECK(dimension IN ('mass','area','count')),
        base_factor INTEGER NOT NULL CHECK(base_factor>0)
    ) STRICT""")
    db("""INSERT INTO unit VALUES ('g','mass',1),('kg','mass',1000),('mm²','area',1),
          ('m²','area',1000000),('piece','count',1)""")
    db(f"""CREATE TABLE cost_sheet (
        {uid}, product_id TEXT NOT NULL REFERENCES product(id) {ref},
        currency TEXT NOT NULL CHECK(currency GLOB '[A-Z][A-Z][A-Z]'),
        good_units INTEGER NOT NULL CHECK(good_units>=0), labor INTEGER CHECK(labor>=0),
        consumables INTEGER CHECK(consumables>=0), other INTEGER CHECK(other>=0),
        batch_total INTEGER CHECK(batch_total>=0), unit_cost INTEGER CHECK(unit_cost>=0),
        created_at INTEGER NOT NULL CHECK(created_at>=0), UNIQUE(product_id,id),
        CHECK(unit_cost IS NULL OR (good_units>0 AND batch_total IS NOT NULL))
    ) STRICT""")
    db(f"""CREATE TABLE cost_material (
        sheet_id TEXT NOT NULL REFERENCES cost_sheet(id) {ref}, line_no INTEGER NOT NULL CHECK(line_no>0),
        label {label}, quantity INTEGER NOT NULL CHECK(quantity>0), price_unit TEXT NOT NULL REFERENCES unit(code) {ref},
        price_rate INTEGER CHECK(price_rate>=0), PRIMARY KEY(sheet_id,line_no)
    ) STRICT""")
    db("CREATE INDEX material_price_unit ON cost_material(price_unit)")
    db(f"""CREATE TABLE cost_machine (
        sheet_id TEXT NOT NULL REFERENCES cost_sheet(id) {ref}, line_no INTEGER NOT NULL CHECK(line_no>0),
        label {label}, duration_s INTEGER NOT NULL CHECK(duration_s>0), hourly INTEGER CHECK(hourly>=0),
        includes_energy INTEGER NOT NULL CHECK(includes_energy IN (0,1)), power_w INTEGER CHECK(power_w>=0),
        kwh_rate INTEGER CHECK(kwh_rate>=0), CHECK(includes_energy=0 OR (power_w IS NULL AND kwh_rate IS NULL)),
        PRIMARY KEY(sheet_id,line_no)
    ) STRICT""")
    db(f"""CREATE TABLE product_cost (
        product_id TEXT PRIMARY KEY REFERENCES product(id) {ref},
        mode TEXT NOT NULL CHECK(mode IN ('manual','estimate')), manual INTEGER CHECK(manual>=0),
        sale_price INTEGER CHECK(sale_price>=0), sheet_id TEXT, updated_at INTEGER NOT NULL CHECK(updated_at>=0),
        CHECK(mode='manual' OR sheet_id IS NOT NULL),
        FOREIGN KEY(product_id,sheet_id) REFERENCES cost_sheet(product_id,id) {ref}
    ) STRICT""")
    for table in ("posting", "stock_movement", "cost_sheet", "cost_material", "cost_machine", "unit"):
        for action in ("update", "delete"):
            db(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'History is immutable'); END""")
    # Expand the accepted sort keys without changing stored view choices.
    db("ALTER TABLE catalog_view RENAME TO previous_view")
    db("""CREATE TABLE catalog_view (
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        mode TEXT NOT NULL CHECK(mode IN ('grid','table')),
        sort_key TEXT NOT NULL CHECK(sort_key IN ('name','number','updated_at','status','stock','cost')),
        descending INTEGER NOT NULL CHECK(descending IN (0,1)), column_widths TEXT NOT NULL
    ) STRICT""")
    db("INSERT INTO catalog_view SELECT * FROM previous_view")
    db("DROP TABLE previous_view")


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
