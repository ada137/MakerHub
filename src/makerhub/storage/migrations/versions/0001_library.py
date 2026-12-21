"""Create the single identity row container. No product tables in Phase 1."""

import sqlalchemy as sa
from alembic import op

revision = "0001_library"
down_revision = None


def upgrade() -> None:
    op.create_table(
        "library",
        sa.Column("singleton", sa.Integer, primary_key=True),
        sa.Column("library_id", sa.Text, nullable=False),
        sa.Column("created_at", sa.Integer, nullable=False),
        sa.UniqueConstraint("library_id", name="uq_library_id"),
        sa.CheckConstraint("singleton = 1", name="ck_singleton"),
        sa.CheckConstraint(
            "length(library_id) = 32 AND library_id NOT GLOB '*[^0-9a-f]*'",
            name="ck_library_uuid",
        ),
        sa.CheckConstraint("created_at >= 0", name="ck_created_at"),
        sqlite_strict=True,
    )


def downgrade() -> None:
    raise RuntimeError("Downgrades are not supported")
