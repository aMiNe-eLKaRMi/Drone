"""Post-flight vision analysis (Groq): jobs, tasks, results, findings, usage.

Additive only: no existing table or row is modified. Historical YOLO anomalies
(source ``simulator_yolo``) keep their provenance; new confirmed findings are
created with source ``ai_groq``.
"""
import sqlalchemy as sa
from alembic import op

revision = "ee0106"
down_revision = "dd0105"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_analysis_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("idempotency_key", sa.String(100), unique=True),
        sa.Column("created_by_id", sa.Integer, sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("scope", sa.String(20), nullable=False),
        sa.Column("selection", sa.JSON, nullable=False),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("total", sa.Integer, nullable=False),
        sa.Column("force", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.Column("finished_at", sa.DateTime),
        sa.CheckConstraint("mode in ('standard','detailed','adaptive')", name="ai_job_mode"),
        sa.CheckConstraint("status in ('queued','processing','completed','cancelled','failed')", name="ai_job_status"),
    )
    op.create_table(
        "ai_analysis_results",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("photo_key", sa.String(300), nullable=False, index=True),
        sa.Column("image_sha256", sa.String(64), nullable=False, index=True),
        sa.Column("cache_key", sa.String(64), nullable=False, index=True),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(100), nullable=False),
        sa.Column("prompt_version", sa.String(30), nullable=False),
        sa.Column("preprocess_version", sa.String(30), nullable=False),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("image_quality", sa.JSON, nullable=False),
        sa.Column("overall_uncertainty", sa.String(10), nullable=False),
        sa.Column("needs_human_review", sa.Boolean, nullable=False),
        sa.Column("summary_fr", sa.Text, nullable=False),
        sa.Column("requests_count", sa.Integer, nullable=False),
        sa.Column("prompt_tokens", sa.Integer, nullable=False),
        sa.Column("completion_tokens", sa.Integer, nullable=False),
        sa.Column("processing_ms", sa.Integer, nullable=False),
        sa.Column("current", sa.Boolean, nullable=False, index=True),
        sa.Column("analyzed_at", sa.DateTime, nullable=False),
        sa.CheckConstraint("status in ('defects_found','no_defect','needs_review','insufficient_quality')",
                           name="ai_result_status"),
    )
    op.create_table(
        "ai_analysis_tasks",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("ai_analysis_jobs.id"), nullable=False, index=True),
        sa.Column("photo_key", sa.String(300), nullable=False, index=True),
        sa.Column("mode", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, index=True),
        sa.Column("attempts", sa.Integer, nullable=False),
        sa.Column("next_attempt_at", sa.DateTime, nullable=False),
        sa.Column("locked_at", sa.DateTime),
        sa.Column("error_code", sa.String(40), nullable=False),
        sa.Column("error", sa.String(500), nullable=False),
        sa.Column("result_id", sa.Integer, sa.ForeignKey("ai_analysis_results.id")),
        sa.Column("from_cache", sa.Boolean, nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("updated_at", sa.DateTime, nullable=False),
        sa.CheckConstraint(
            "status in ('pending','queued','processing','completed','failed','cancelled','rate_limited','needs_review')",
            name="ai_task_status"),
    )
    op.create_index("ix_ai_tasks_claim", "ai_analysis_tasks", ["status", "next_attempt_at"])
    op.create_table(
        "ai_findings",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("result_id", sa.Integer, sa.ForeignKey("ai_analysis_results.id"), nullable=False, index=True),
        sa.Column("class_name", sa.String(20), nullable=False),
        sa.Column("original_class_name", sa.String(20)),
        sa.Column("description_fr", sa.Text, nullable=False),
        sa.Column("visual_location_fr", sa.String(200), nullable=False),
        sa.Column("bbox", sa.JSON),
        sa.Column("original_bbox", sa.JSON),
        sa.Column("visual_cues", sa.JSON, nullable=False),
        sa.Column("uncertainty", sa.String(10)),
        sa.Column("origin", sa.String(10), nullable=False),
        sa.Column("review_status", sa.String(20), nullable=False, index=True),
        sa.Column("reviewer_note", sa.String(500), nullable=False),
        sa.Column("reviewed_by_id", sa.Integer, sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime),
        sa.Column("anomaly_id", sa.Integer, sa.ForeignKey("anomalies.id")),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.CheckConstraint("class_name in ('crack','leakage','abscission','corrosion','bulge')", name="ai_finding_class"),
        sa.CheckConstraint("review_status in ('pending','confirmed','rejected')", name="ai_finding_review"),
        sa.CheckConstraint("origin in ('model','manual')", name="ai_finding_origin"),
    )
    op.create_table(
        "ai_provider_usage",
        sa.Column("provider", sa.String(30), primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("requests", sa.Integer, nullable=False),
        sa.Column("prompt_tokens", sa.Integer, nullable=False),
        sa.Column("completion_tokens", sa.Integer, nullable=False),
        sa.Column("rate_limited", sa.Integer, nullable=False),
        sa.Column("errors", sa.Integer, nullable=False),
        sa.Column("blocked_until", sa.DateTime),
        sa.Column("last_rate", sa.JSON, nullable=False),
        sa.Column("paused_reason", sa.String(200), nullable=False),
    )
    op.create_index("uq_ai_finding_anomaly", "anomalies", ["external_reference"], unique=True,
                    postgresql_where=sa.text("source = 'ai_groq' AND external_reference IS NOT NULL"),
                    sqlite_where=sa.text("source = 'ai_groq' AND external_reference IS NOT NULL"))


def downgrade():
    op.drop_index("uq_ai_finding_anomaly", table_name="anomalies")
    for table in ("ai_findings", "ai_analysis_tasks", "ai_analysis_results", "ai_analysis_jobs", "ai_provider_usage"):
        op.drop_table(table)
