"""Business inspections per drone mission, photo validation and intervention workflow.

Revision ID: gg0108
Revises: ff0107

Additive only: no existing row or column is removed.

* ``inspections.mission_key``: one business inspection per mission (or per
  legacy run without mission); ``merged_into_id`` points the former
  per-sortie/per-building inspections to it (they stay in the database).
* ``inspection_photos``: business name (BA_A01_I001.jpg), location, proposed
  classification (reference) and final classification (administrator), kept
  apart; ``photo_classification_events`` keeps every previous result.
* Interventions: inspection link, several technicians, selected photos,
  appointment slots with one response per client and slot, status reason,
  optimistic lock and two new statuses (pending_confirmation, postpone_requested).
* Notifications: category and link.
"""
from alembic import op
import sqlalchemy as sa

revision = "gg0108"
down_revision = "ff0107"
branch_labels = None
depends_on = None

OLD_STATUSES = "status in ('to_schedule','planned','in_progress','on_hold','completed','closed','cancelled')"
NEW_STATUSES = ("status in ('to_schedule','pending_confirmation','postpone_requested','planned','in_progress',"
                "'on_hold','completed','closed','cancelled')")


def upgrade():
    with op.batch_alter_table("inspections") as batch:
        batch.add_column(sa.Column("mission_key", sa.String(120), nullable=True))
        batch.add_column(sa.Column("merged_into_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_inspections_merged_into", "inspections", ["merged_into_id"], ["id"])
    op.create_index("uq_inspections_mission_key", "inspections", ["mission_key"], unique=True)
    op.create_index("ix_inspections_merged_into_id", "inspections", ["merged_into_id"])

    op.create_table(
        "inspection_photos",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inspection_id", sa.Integer(), sa.ForeignKey("inspections.id"), nullable=False, index=True),
        sa.Column("attachment_id", sa.Integer(), sa.ForeignKey("attachments.id"), nullable=False, unique=True),
        sa.Column("run_id", sa.String(80), nullable=False, server_default=""),
        sa.Column("sortie_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("capture_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("business_name", sa.String(60), nullable=False),
        sa.Column("building_id", sa.Integer(), sa.ForeignKey("buildings.id"), nullable=False, index=True),
        sa.Column("apartment_id", sa.Integer(), sa.ForeignKey("apartments.id"), nullable=True, index=True),
        sa.Column("facade_ref", sa.String(120), nullable=True),
        sa.Column("floor_ref", sa.String(120), nullable=True),
        sa.Column("facade_code", sa.String(8), nullable=True),
        sa.Column("floor_code", sa.String(8), nullable=True),
        sa.Column("association_status", sa.String(20), nullable=False, server_default="uncertain"),
        sa.Column("apartment_candidates", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("proposed_status", sa.String(20), nullable=False, server_default="to_review"),
        sa.Column("proposed_types", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("proposed_source", sa.String(40), nullable=False, server_default="reference"),
        sa.Column("proposed_detail", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("final_status", sa.String(20), nullable=True),
        sa.Column("final_types", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("validation_status", sa.String(20), nullable=False, server_default="not_validated", index=True),
        sa.Column("validated_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("validated_at", sa.DateTime(), nullable=True),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("image_sha256", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("inspection_id", "business_name", name="uq_inspection_photo_name"),
        sa.CheckConstraint("proposed_status in ('defect','no_defect','to_review')", name="photo_proposed_status"),
        sa.CheckConstraint("final_status IS NULL OR final_status in ('defect','no_defect','to_review')",
                           name="photo_final_status"),
        sa.CheckConstraint("validation_status in ('not_validated','validated')", name="photo_validation_status"),
    )
    op.create_table(
        "photo_classification_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("photo_id", sa.Integer(), sa.ForeignKey("inspection_photos.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("actor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(40), nullable=False),
        sa.Column("previous", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("new", sa.JSON(), nullable=False, server_default="{}"),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )

    with op.batch_alter_table("interventions") as batch:
        batch.add_column(sa.Column("inspection_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("lock_version", sa.Integer(), nullable=False, server_default="0"))
        batch.create_foreign_key("fk_interventions_inspection", "inspections", ["inspection_id"], ["id"])
        batch.drop_constraint("intervention_status", type_="check")
        batch.create_check_constraint("intervention_status", NEW_STATUSES)
    op.create_index("ix_interventions_inspection_id", "interventions", ["inspection_id"])
    op.create_table(
        "intervention_technicians",
        sa.Column("intervention_id", sa.Integer(), sa.ForeignKey("interventions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("technician_id", sa.Integer(), sa.ForeignKey("users.id"), primary_key=True, index=True),
    )
    op.create_table(
        "intervention_photos",
        sa.Column("intervention_id", sa.Integer(), sa.ForeignKey("interventions.id", ondelete="CASCADE"),
                  primary_key=True),
        sa.Column("photo_id", sa.Integer(), sa.ForeignKey("inspection_photos.id"), primary_key=True),
    )
    op.create_table(
        "appointment_slots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("intervention_id", sa.Integer(), sa.ForeignKey("interventions.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("start_at", sa.DateTime(), nullable=False),
        sa.Column("end_at", sa.DateTime(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("superseded_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "appointment_responses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("slot_id", sa.Integer(), sa.ForeignKey("appointment_slots.id", ondelete="CASCADE"),
                  nullable=False, index=True),
        sa.Column("client_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False, index=True),
        sa.Column("apartment_ids", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("response", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("proposed_start", sa.DateTime(), nullable=True),
        sa.Column("proposed_end", sa.DateTime(), nullable=True),
        sa.Column("responded_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("slot_id", "client_id", name="uq_appointment_response_client"),
        sa.CheckConstraint("response in ('pending','accepted','postpone_requested')", name="appointment_response"),
    )
    with op.batch_alter_table("status_changes") as batch:
        batch.add_column(sa.Column("reason", sa.Text(), nullable=False, server_default=""))
    with op.batch_alter_table("notifications") as batch:
        batch.add_column(sa.Column("category", sa.String(40), nullable=False, server_default=""))
        batch.add_column(sa.Column("link", sa.String(300), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("notifications") as batch:
        batch.drop_column("link")
        batch.drop_column("category")
    with op.batch_alter_table("status_changes") as batch:
        batch.drop_column("reason")
    op.drop_table("appointment_responses")
    op.drop_table("appointment_slots")
    op.drop_table("intervention_photos")
    op.drop_table("intervention_technicians")
    op.drop_index("ix_interventions_inspection_id", table_name="interventions")
    op.execute("UPDATE interventions SET status='to_schedule' WHERE status IN ('pending_confirmation','postpone_requested')")
    with op.batch_alter_table("interventions") as batch:
        batch.drop_constraint("intervention_status", type_="check")
        batch.create_check_constraint("intervention_status", OLD_STATUSES)
        batch.drop_constraint("fk_interventions_inspection", type_="foreignkey")
        batch.drop_column("lock_version")
        batch.drop_column("inspection_id")
    op.drop_table("photo_classification_events")
    op.drop_table("inspection_photos")
    op.drop_index("ix_inspections_merged_into_id", table_name="inspections")
    op.drop_index("uq_inspections_mission_key", table_name="inspections")
    with op.batch_alter_table("inspections") as batch:
        batch.drop_constraint("fk_inspections_merged_into", type_="foreignkey")
        batch.drop_column("merged_into_id")
        batch.drop_column("mission_key")
