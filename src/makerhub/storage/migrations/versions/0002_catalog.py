"""Catalog metadata, view preferences and managed product photos."""

from uuid import uuid4

from alembic import op

revision = "0002_catalog"
down_revision = "0001_library"


def upgrade() -> None:
    db = op.get_bind().exec_driver_sql
    identity = """id TEXT PRIMARY KEY CONSTRAINT ck_uuid CHECK(
        length(id) = 32 AND id NOT GLOB '*[^0-9a-f]*')"""
    named = """name TEXT NOT NULL CONSTRAINT ck_name CHECK(
        name = trim(name) AND length(name) BETWEEN 1 AND 200 AND instr(name, char(0)) = 0),
        name_key TEXT NOT NULL CONSTRAINT ck_name_key CHECK(length(name_key) > 0)"""
    archived = "archived_at INTEGER CONSTRAINT ck_archive_time CHECK(archived_at >= 0)"
    reference = "ON UPDATE RESTRICT ON DELETE RESTRICT"
    dimensions = ("technology", "collection", "tag", "material")
    for table in ("category", *dimensions):
        db(f"CREATE TABLE {table} ({identity}, {named}, {archived}, UNIQUE(name_key)) STRICT")
    for technology in ("3D printing", "Laser engraving", "Laser cutting", "CNC"):
        db("INSERT INTO technology(id, name, name_key) VALUES (?, ?, ?)",
           (uuid4().hex, technology, technology.casefold()))

    db(f"""CREATE TABLE product (
        {identity}, number INTEGER NOT NULL UNIQUE CONSTRAINT ck_product_number CHECK(number > 0), {named},
        description TEXT, category_id TEXT REFERENCES category(id) {reference},
        status TEXT NOT NULL CONSTRAINT ck_product_status CHECK(status IN ('draft','active','retired')),
        favorite INTEGER NOT NULL DEFAULT 0 CONSTRAINT ck_favorite CHECK(favorite IN (0,1)),
        source_url TEXT, author TEXT, license TEXT, notes TEXT,
        created_at INTEGER NOT NULL CONSTRAINT ck_created_at CHECK(created_at >= 0),
        updated_at INTEGER NOT NULL CONSTRAINT ck_updated_at CHECK(updated_at >= created_at), {archived}
    ) STRICT""")
    db("""CREATE TRIGGER product_identity BEFORE UPDATE OF number, id ON product
          WHEN OLD.number != NEW.number OR OLD.id != NEW.id
          BEGIN SELECT RAISE(ABORT, 'Product identity is permanent'); END""")
    db("CREATE INDEX product_name ON product(archived_at, name_key, id)")
    db("CREATE INDEX product_status ON product(status, favorite, id)")
    db("CREATE INDEX product_changed ON product(updated_at, id)")
    db("CREATE INDEX product_category ON product(category_id)")
    for table in dimensions:
        db(f"""CREATE TABLE product_{table} (
            product_id TEXT REFERENCES product(id) ON UPDATE RESTRICT ON DELETE CASCADE,
            {table}_id TEXT REFERENCES {table}(id) {reference},
            PRIMARY KEY(product_id, {table}_id)
        ) STRICT""")
        db(f"CREATE INDEX {table}_products ON product_{table}({table}_id, product_id)")

    db("""CREATE TABLE catalog_view (
        singleton INTEGER PRIMARY KEY CONSTRAINT ck_view_singleton CHECK(singleton = 1),
        mode TEXT NOT NULL CONSTRAINT ck_view_mode CHECK(mode IN ('grid','table')),
        sort_key TEXT NOT NULL
            CONSTRAINT ck_view_sort CHECK(sort_key IN ('name','number','updated_at','status')),
        descending INTEGER NOT NULL CONSTRAINT ck_view_descending CHECK(descending IN (0,1)),
        column_widths TEXT NOT NULL
    ) STRICT""")
    db(f"""CREATE TABLE file_commit (
        {identity}, kind TEXT NOT NULL CONSTRAINT ck_commit_kind CHECK(kind IN ('image','asset')),
        item_count INTEGER NOT NULL CONSTRAINT ck_commit_items CHECK(item_count > 0),
        committed_at INTEGER NOT NULL CONSTRAINT ck_committed_at CHECK(committed_at >= 0)
    ) STRICT""")
    db("CREATE INDEX file_commit_time ON file_commit(committed_at)")
    db(f"""CREATE TABLE product_image (
        {identity}, product_id TEXT NOT NULL REFERENCES product(id) {reference},
        commit_id TEXT NOT NULL REFERENCES file_commit(id) {reference},
        original_name TEXT NOT NULL CONSTRAINT ck_photo_name CHECK(length(original_name) > 0),
        relative_path TEXT UNIQUE NOT NULL CONSTRAINT ck_photo_path CHECK(
            relative_path = 'images/' || product_id || '/' || id || '/original'),
        bytes INTEGER NOT NULL CONSTRAINT ck_photo_size CHECK(bytes > 0),
        sha256 BLOB NOT NULL CONSTRAINT ck_photo_hash CHECK(length(sha256) = 32),
        position INTEGER NOT NULL CONSTRAINT ck_photo_position CHECK(position >= 0),
        is_cover INTEGER NOT NULL DEFAULT 0 CONSTRAINT ck_photo_cover CHECK(is_cover IN (0,1)),
        created_at INTEGER NOT NULL CONSTRAINT ck_created_at CHECK(created_at >= 0),
        removed_at INTEGER CONSTRAINT ck_photo_removal CHECK(removed_at >= created_at),
        CONSTRAINT ck_removed_cover CHECK(removed_at IS NULL OR is_cover = 0)
    ) STRICT""")
    db("CREATE INDEX image_product ON product_image(product_id)")
    db("CREATE INDEX image_commit ON product_image(commit_id)")
    db("CREATE INDEX image_content ON product_image(sha256)")
    db("CREATE UNIQUE INDEX image_position ON product_image(product_id, position) WHERE removed_at IS NULL")
    db("CREATE UNIQUE INDEX image_cover ON product_image(product_id) WHERE is_cover = 1")
    db("""CREATE TRIGGER image_identity BEFORE UPDATE OF
          id, product_id, commit_id, original_name, relative_path, bytes, sha256, created_at
          ON product_image BEGIN SELECT RAISE(ABORT, 'Photo originals are immutable'); END""")


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
