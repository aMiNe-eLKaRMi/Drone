"""Saada source references, nullable mapped apartment facts and client links.

Revision ID: aa9012
Revises: 7f007663d731
"""
from alembic import op
import sqlalchemy as sa

revision = "aa9012"
down_revision = "7f007663d731"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("apartments") as batch:
        batch.drop_constraint("apartment_dimensions", type_="check")
        batch.alter_column("surface", existing_type=sa.Float(), nullable=True)
        batch.alter_column("rooms", existing_type=sa.Integer(), nullable=True)
        batch.create_check_constraint("apartment_surface_positive", "surface IS NULL OR surface > 0")
        batch.create_check_constraint("apartment_rooms_positive", "rooms IS NULL OR rooms > 0")
    op.create_table(
        "client_apartments",
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("apartment_id", sa.Integer(), sa.ForeignKey("apartments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
    )
    op.create_table(
        "report_apartment_recipients",
        sa.Column("report_id", sa.Integer(), sa.ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("apartment_id", sa.Integer(), sa.ForeignKey("apartments.id"), primary_key=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True),
    )
    op.create_index("ix_report_apartment_recipients_client_id", "report_apartment_recipients", ["client_id"])
    op.add_column("attachments", sa.Column("source_metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'")))


def downgrade():
    op.drop_column("attachments", "source_metadata")
    op.drop_index("ix_report_apartment_recipients_client_id", table_name="report_apartment_recipients")
    op.drop_table("report_apartment_recipients")
    op.drop_table("client_apartments")
    # Legacy schemas required non-null physical dimensions; use explicit migration
    # placeholders only on downgrade, never during the Saada import.
    op.execute("UPDATE apartments SET surface=1 WHERE surface IS NULL")
    op.execute("UPDATE apartments SET rooms=1 WHERE rooms IS NULL")
    with op.batch_alter_table("apartments") as batch:
        batch.drop_constraint("apartment_surface_positive", type_="check")
        batch.drop_constraint("apartment_rooms_positive", type_="check")
        batch.alter_column("surface", existing_type=sa.Float(), nullable=False)
        batch.alter_column("rooms", existing_type=sa.Integer(), nullable=False)
        batch.create_check_constraint("apartment_dimensions", "surface > 0 AND rooms > 0")
