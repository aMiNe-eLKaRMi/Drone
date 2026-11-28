"""Serialize repeated simulator imports by stable run/detection reference.

Revision ID: bb0103
Revises: aa9012
"""
from alembic import op
import sqlalchemy as sa

revision = "bb0103"
down_revision = "aa9012"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("uq_simulator_inspection_run", "inspections", ["external_reference"], unique=True,
        postgresql_where=sa.text("source = 'simulator' AND external_reference IS NOT NULL"),
        sqlite_where=sa.text("source = 'simulator' AND external_reference IS NOT NULL"))
    op.create_index("uq_simulator_detection_reference", "anomalies", ["external_reference"], unique=True,
        postgresql_where=sa.text("source = 'simulator_yolo' AND external_reference IS NOT NULL"),
        sqlite_where=sa.text("source = 'simulator_yolo' AND external_reference IS NOT NULL"))


def downgrade():
    op.drop_index("uq_simulator_detection_reference", table_name="anomalies")
    op.drop_index("uq_simulator_inspection_run", table_name="inspections")
