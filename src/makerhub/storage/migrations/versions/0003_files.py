"""Managed revisions, external file observations and current revision pointers."""

from alembic import op

revision = "0003_files"
down_revision = "0002_catalog"


def upgrade() -> None:
    db = op.get_bind().exec_driver_sql
    identity = """id TEXT PRIMARY KEY CONSTRAINT ck_uuid CHECK(
        length(id) = 32 AND id NOT GLOB '*[^0-9a-f]*')"""
    ref = "ON UPDATE RESTRICT ON DELETE RESTRICT"
    db(f"""CREATE TABLE asset (
        {identity},
        product_id TEXT NOT NULL REFERENCES product(id) {ref},
        commit_id TEXT NOT NULL REFERENCES file_commit(id) {ref},
        role TEXT NOT NULL CONSTRAINT ck_asset_role
            CHECK(role IN ('source','production_ready','documentation','other')),
        mode TEXT NOT NULL CONSTRAINT ck_asset_mode CHECK(mode IN ('managed','link')),
        group_path TEXT, external_path TEXT, observed_bytes INTEGER, observed_sha256 BLOB, observed_at INTEGER,
        snapshot_of TEXT REFERENCES asset(id) {ref},
        created_at INTEGER NOT NULL CONSTRAINT ck_asset_created CHECK(created_at>=0),
        archived_at INTEGER CONSTRAINT ck_asset_archived CHECK(archived_at>=created_at),
        CONSTRAINT ck_asset_source CHECK(
            (mode='managed' AND external_path IS NULL AND observed_bytes IS NULL
                AND observed_sha256 IS NULL AND observed_at IS NULL)
            OR (mode='link' AND snapshot_of IS NULL AND external_path IS NOT NULL
                AND length(external_path)>0 AND observed_bytes IS NOT NULL AND observed_bytes>=0
                AND observed_sha256 IS NOT NULL AND length(observed_sha256)=32
                AND observed_at IS NOT NULL AND observed_at>=0))
    ) STRICT""")
    db("CREATE INDEX asset_product ON asset(product_id, archived_at, role)")
    db("CREATE INDEX asset_content ON asset(observed_sha256)")
    db("CREATE INDEX asset_batch ON asset(commit_id)")
    db("CREATE INDEX asset_snapshot ON asset(snapshot_of)")
    db(f"""CREATE TABLE asset_revision (
        {identity}, asset_id TEXT NOT NULL REFERENCES asset(id) {ref},
        commit_id TEXT NOT NULL REFERENCES file_commit(id) {ref},
        revision_no INTEGER NOT NULL CONSTRAINT ck_revision_number CHECK(revision_no>0),
        original_name TEXT NOT NULL CONSTRAINT ck_revision_name CHECK(length(original_name)>0),
        relative_path TEXT UNIQUE NOT NULL,
        bytes INTEGER NOT NULL CONSTRAINT ck_revision_size CHECK(bytes>=0),
        sha256 BLOB NOT NULL CONSTRAINT ck_revision_hash CHECK(length(sha256)=32),
        note TEXT, created_at INTEGER NOT NULL CONSTRAINT ck_revision_created CHECK(created_at>=0),
        UNIQUE(asset_id,revision_no), UNIQUE(asset_id,id)
    ) STRICT""")
    db("CREATE INDEX revision_content ON asset_revision(sha256)")
    db("CREATE INDEX revision_batch ON asset_revision(commit_id)")
    db(f"""CREATE TABLE asset_current (
        asset_id TEXT PRIMARY KEY REFERENCES asset(id) {ref},
        revision_id TEXT NOT NULL,
        FOREIGN KEY(asset_id,revision_id) REFERENCES asset_revision(asset_id,id) {ref}
    ) STRICT""")
    db("""CREATE TRIGGER asset_source BEFORE INSERT ON asset
        WHEN NOT EXISTS (SELECT 1 FROM file_commit WHERE id=NEW.commit_id AND kind='asset')
          OR (NEW.snapshot_of IS NOT NULL AND NOT EXISTS (
              SELECT 1 FROM asset WHERE id=NEW.snapshot_of AND product_id=NEW.product_id AND mode='link'))
        BEGIN SELECT RAISE(ABORT,'Invalid file origin'); END""")
    db("""CREATE TRIGGER asset_identity BEFORE UPDATE OF
        id,product_id,commit_id,mode,group_path,snapshot_of,created_at ON asset
        BEGIN SELECT RAISE(ABORT,'File ownership is immutable'); END""")
    db("""CREATE TRIGGER revision_source BEFORE INSERT ON asset_revision
        WHEN NOT EXISTS (SELECT 1 FROM asset a JOIN file_commit c ON c.id=NEW.commit_id
            WHERE a.id=NEW.asset_id AND a.mode='managed' AND c.kind='asset'
            AND (NEW.revision_no<>1 OR a.commit_id=NEW.commit_id)
            AND NEW.relative_path='assets/'||a.product_id||'/'||a.id||'/'||NEW.id||'/original')
        BEGIN SELECT RAISE(ABORT,'Invalid revision owner or path'); END""")
    db("""CREATE TRIGGER revision_identity BEFORE UPDATE ON asset_revision
        BEGIN SELECT RAISE(ABORT,'Revisions are immutable'); END""")
    db("""CREATE TRIGGER revision_history BEFORE DELETE ON asset_revision
        BEGIN SELECT RAISE(ABORT,'Revisions are retained'); END""")


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
