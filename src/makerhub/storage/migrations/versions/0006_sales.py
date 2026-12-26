"""Immutable sale and return lines sharing the finished stock ledger."""

from alembic import op

revision = "0006_sales"
down_revision = "0005_production"


def upgrade() -> None:
    db = op.get_bind().exec_driver_sql
    uid = "id TEXT PRIMARY KEY CHECK(length(id)=32 AND id NOT GLOB '*[^0-9a-f]*')"
    ref = "ON UPDATE RESTRICT ON DELETE RESTRICT"
    # On the guarded upgrade copy, widen the CHECK while preserving every posting ID.
    # Defer references from the existing stock, material and job tables until commit.
    db("PRAGMA defer_foreign_keys=ON")
    db("CREATE TEMP TABLE saved_posting AS SELECT * FROM posting")
    db("DROP TABLE posting")
    db(f"""CREATE TABLE posting (
        {uid}, kind TEXT NOT NULL CHECK(kind IN ('manual','correction','material','job','sale','sale_return')),
        business_day TEXT NOT NULL CHECK(length(business_day)=10 AND date(business_day) IS business_day),
        posted_at INTEGER NOT NULL CHECK(posted_at>=0), reference TEXT, note TEXT,
        reverses TEXT UNIQUE REFERENCES posting(id) {ref},
        CONSTRAINT ck_correction CHECK((kind='correction')=(reverses IS NOT NULL) AND reverses IS NOT id)
    ) STRICT""")
    db("CREATE INDEX posting_day ON posting(business_day,id)")
    db("CREATE INDEX posting_sequence ON posting(posted_at,id)")
    db("INSERT INTO posting SELECT * FROM saved_posting")
    if db("SELECT * FROM saved_posting EXCEPT SELECT * FROM posting").first():
        raise RuntimeError("Historical posting mismatch during upgrade.")
    db("DROP TABLE saved_posting")
    db(f"""CREATE TABLE sale (
        {uid}, posting_id TEXT NOT NULL UNIQUE REFERENCES posting(id) {ref} CHECK(posting_id=id),
        currency TEXT NOT NULL CHECK(currency GLOB '[A-Z][A-Z][A-Z]')
    ) STRICT""")
    db(f"""CREATE TABLE sale_line (
        {uid}, sale_id TEXT NOT NULL REFERENCES sale(id) {ref}, line_no INTEGER NOT NULL CHECK(line_no>0),
        product_id TEXT NOT NULL REFERENCES product(id) {ref}, location_id TEXT NOT NULL REFERENCES location(id) {ref},
        product_name TEXT NOT NULL CHECK(length(trim(product_name)) BETWEEN 1 AND 200),
        quantity INTEGER NOT NULL CHECK(quantity>0), unit_price INTEGER NOT NULL CHECK(unit_price>=0),
        discount INTEGER NOT NULL CHECK(discount BETWEEN 0 AND quantity*unit_price),
        cost_source TEXT NOT NULL CHECK(cost_source IN ('manual','estimate','unknown')),
        unit_cost INTEGER CHECK(unit_cost>=0), movement_id TEXT NOT NULL UNIQUE REFERENCES stock_movement(id) {ref},
        CHECK((cost_source='unknown')=(unit_cost IS NULL)), UNIQUE(sale_id,line_no)
    ) STRICT""")
    db("CREATE INDEX sale_product ON sale_line(product_id,sale_id)")
    db("CREATE INDEX sale_location ON sale_line(location_id)")
    db(f"""CREATE TABLE sale_return (
        {uid}, sale_id TEXT NOT NULL REFERENCES sale(id) {ref},
        posting_id TEXT NOT NULL UNIQUE REFERENCES posting(id) {ref} CHECK(posting_id=id)
    ) STRICT""")
    db("CREATE INDEX returns_by_sale ON sale_return(sale_id)")
    db(f"""CREATE TABLE sale_return_line (
        return_id TEXT NOT NULL REFERENCES sale_return(id) {ref},
        sale_line_id TEXT NOT NULL REFERENCES sale_line(id) {ref},
        quantity INTEGER NOT NULL CHECK(quantity>0), refund INTEGER NOT NULL CHECK(refund>=0),
        movement_id TEXT NOT NULL UNIQUE REFERENCES stock_movement(id) {ref},
        PRIMARY KEY(return_id,sale_line_id)
    ) STRICT""")
    db("CREATE INDEX returns_by_line ON sale_return_line(sale_line_id)")
    db(f"""CREATE TABLE label_preset (
        {uid}, name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 200),
        name_key TEXT NOT NULL UNIQUE CHECK(length(name_key)>0),
        width_um INTEGER NOT NULL CHECK(width_um BETWEEN 25000 AND 150000),
        height_um INTEGER NOT NULL CHECK(height_um BETWEEN 20000 AND 150000),
        show_price INTEGER NOT NULL CHECK(show_price IN (0,1))
    ) STRICT""")
    for table in ("posting", "sale", "sale_line", "sale_return", "sale_return_line"):
        for action in ("update", "delete"):
            db(f"""CREATE TRIGGER {table}_{action} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'History is immutable'); END""")
    if db("PRAGMA foreign_key_check").first():
        raise RuntimeError("Invalid history after sales upgrade.")


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
