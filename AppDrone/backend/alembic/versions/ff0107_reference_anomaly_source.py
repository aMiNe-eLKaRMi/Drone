"""Anomalies promoted from the pre-annotated simulation reference.

Revision ID: ff0107
Revises: ee0106

Anomalies confirmed from a reference lookup are stored with source
``ai_reference`` (Groq ones keep ``ai_groq``). The « one anomaly per finding »
unique index now covers both sources. No data is changed.
"""
from alembic import op
import sqlalchemy as sa

revision = "ff0107"
down_revision = "ee0106"
branch_labels = None
depends_on = None

PREDICATE = "source IN ('ai_groq', 'ai_reference') AND external_reference IS NOT NULL"
OLD_PREDICATE = "source = 'ai_groq' AND external_reference IS NOT NULL"


def upgrade():
    op.drop_index("uq_ai_finding_anomaly", table_name="anomalies")
    op.create_index("uq_ai_finding_anomaly", "anomalies", ["external_reference"], unique=True,
                    postgresql_where=sa.text(PREDICATE), sqlite_where=sa.text(PREDICATE))


def downgrade():
    op.drop_index("uq_ai_finding_anomaly", table_name="anomalies")
    op.create_index("uq_ai_finding_anomaly", "anomalies", ["external_reference"], unique=True,
                    postgresql_where=sa.text(OLD_PREDICATE), sqlite_where=sa.text(OLD_PREDICATE))
