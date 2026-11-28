"""Persist idempotent AppDrone simulator missions.

Revision ID: cc0104
Revises: bb0103
"""
from alembic import op
import sqlalchemy as sa

revision = "cc0104"
down_revision = "bb0103"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "simulator_missions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False, unique=True),
        sa.Column("requested_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column("target_references", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("executor_status", sa.JSON(), nullable=False),
        sa.Column("plan", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("finished_at", sa.DateTime()),
    )
    op.create_index("ix_simulator_missions_requested_by_id", "simulator_missions", ["requested_by_id"])
    op.create_index("ix_simulator_missions_status", "simulator_missions", ["status"])
    op.create_index("ix_simulator_missions_idempotency_key", "simulator_missions", ["idempotency_key"], unique=True)


def downgrade():
    op.drop_index("ix_simulator_missions_idempotency_key", table_name="simulator_missions")
    op.drop_index("ix_simulator_missions_status", table_name="simulator_missions")
    op.drop_index("ix_simulator_missions_requested_by_id", table_name="simulator_missions")
    op.drop_table("simulator_missions")
