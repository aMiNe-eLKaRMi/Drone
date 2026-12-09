"""Report status: generated automatically at validation, published separately.

Existing reports were all published: they keep ``status = 'published'`` and
their generation date is their publication date. Nothing is deleted.

Revision ID: hh0109
Revises: gg0108
"""
from alembic import op
import sqlalchemy as sa

revision = "hh0109"
down_revision = "gg0108"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("reports") as batch:
        batch.add_column(sa.Column("status", sa.String(20), nullable=False, server_default="published"))
        batch.add_column(sa.Column("generated_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("published_by_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_reports_published_by", "users", ["published_by_id"], ["id"])
        batch.create_check_constraint("report_status", "status in ('generated','published')")
    op.execute("UPDATE reports SET generated_at = published_at, published_by_id = generated_by WHERE generated_at IS NULL")


def downgrade() -> None:
    # Generated (never published) reports are kept as rows; the old schema has
    # no way to hide them, so they become ordinary report versions.
    with op.batch_alter_table("reports") as batch:
        batch.drop_constraint("report_status", type_="check")
        batch.drop_constraint("fk_reports_published_by", type_="foreignkey")
        batch.drop_column("published_by_id")
        batch.drop_column("generated_at")
        batch.drop_column("status")
