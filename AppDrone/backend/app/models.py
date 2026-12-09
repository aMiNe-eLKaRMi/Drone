from datetime import date, datetime, timezone
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Record:
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class CaseTracking:
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    hold_reason: Mapped[str | None] = mapped_column(String(40))
    hold_explanation: Mapped[str] = mapped_column(Text, default="")
    next_actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    next_action: Mapped[str] = mapped_column(String(500), default="")
    follow_up_at: Mapped[datetime | None] = mapped_column(DateTime)


class ProblemTracking(CaseTracking):
    resolution_status: Mapped[str] = mapped_column(String(40), default="open")
    confirmation_due_at: Mapped[datetime | None] = mapped_column(DateTime)
    control_inspection_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspections.id"), use_existing_column=True
    )
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class User(Record, Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role in ('admin','client','technician')", name="user_role"),
    )
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20))
    phone: Mapped[str] = mapped_column(String(30), default="")
    specialty: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str | None] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    activated: Mapped[bool] = mapped_column(Boolean, default=False)


class AuthSession(Record, Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class ActionToken(Record, Base):
    __tablename__ = "action_tokens"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(20))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[datetime | None] = mapped_column(DateTime)
    development_token: Mapped[str | None] = mapped_column(String(128))


class Residence(Record, Base):
    __tablename__ = "residences"
    name: Mapped[str] = mapped_column(String(120), unique=True)
    address: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    address_line: Mapped[str] = mapped_column(String(300), default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    postal_code: Mapped[str] = mapped_column(String(30), default="")
    region: Mapped[str] = mapped_column(String(120), default="")
    country: Mapped[str] = mapped_column(String(100), default="")
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)


class Building(Record, Base):
    __tablename__ = "buildings"
    __table_args__ = (UniqueConstraint("residence_id", "name"),
                      UniqueConstraint("residence_id", "code", name="uq_buildings_residence_code"))
    residence_id: Mapped[int] = mapped_column(ForeignKey("residences.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    # Short display code (A, B, …), unique per residence; see app.nomenclature.
    code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    residence: Mapped[Residence] = relationship()
    reference: Mapped[str | None] = mapped_column(String(80), unique=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)


class Zone(Record, Base):
    __tablename__ = "zones"
    __table_args__ = (UniqueConstraint("building_id", "name"),)
    reference: Mapped[str] = mapped_column(String(80), unique=True)
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str] = mapped_column(String(30))
    floor: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, default="")
    building: Mapped[Building] = relationship()


class Apartment(Record, Base):
    __tablename__ = "apartments"
    __table_args__ = (CheckConstraint("surface IS NULL OR surface > 0", name="apartment_surface_positive"), CheckConstraint("rooms IS NULL OR rooms > 0", name="apartment_rooms_positive"),
                      UniqueConstraint("building_id", "code", name="uq_apartments_building_code"))
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"), index=True)
    reference: Mapped[str] = mapped_column(String(80), unique=True)
    # Short display code (A1, A2, …), unique per building; see app.nomenclature.
    code: Mapped[str | None] = mapped_column(String(12), nullable=True)
    floor: Mapped[int] = mapped_column(Integer, default=0)
    surface: Mapped[float | None] = mapped_column(Float, nullable=True)
    rooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    description: Mapped[str] = mapped_column(Text, default="")
    building: Mapped[Building] = relationship()


class Purchase(Record, Base):
    __tablename__ = "purchases"
    __table_args__ = (
        Index(
            "uq_current_owner",
            "apartment_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
            sqlite_where=text("ended_at IS NULL"),
        ),
    )
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), index=True)
    reference: Mapped[str] = mapped_column(String(80), unique=True)
    purchase_date: Mapped[date] = mapped_column(Date)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)
    client: Mapped[User] = relationship()
    apartment: Mapped[Apartment] = relationship()


class ClientApartment(Base):
    """Explicit access association; ownership and purchase history stay separate."""
    __tablename__ = "client_apartments"
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id", ondelete="CASCADE"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


inspection_apartments = Table(
    "inspection_apartments",
    Base.metadata,
    Column(
        "inspection_id",
        ForeignKey("inspections.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("apartment_id", ForeignKey("apartments.id"), primary_key=True),
)
anomaly_apartments = Table(
    "anomaly_apartments",
    Base.metadata,
    Column(
        "anomaly_id", ForeignKey("anomalies.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("apartment_id", ForeignKey("apartments.id"), primary_key=True),
)
anomaly_recipients = Table(
    "anomaly_recipients",
    Base.metadata,
    Column(
        "anomaly_id", ForeignKey("anomalies.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("apartment_id", ForeignKey("apartments.id"), primary_key=True),
)
intervention_recipients = Table(
    "intervention_recipients",
    Base.metadata,
    Column(
        "intervention_id",
        ForeignKey("interventions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("apartment_id", ForeignKey("apartments.id"), primary_key=True),
)


class Inspection(CaseTracking, Record, Base):
    __tablename__ = "inspections"
    __table_args__ = (
        Index("uq_simulator_inspection_run", "external_reference", unique=True,
              postgresql_where=text("source = 'simulator' AND external_reference IS NOT NULL"),
              sqlite_where=text("source = 'simulator' AND external_reference IS NOT NULL")),
        CheckConstraint(
            "status in ('planned','in_progress','completed','cancelled')",
            name="inspection_status",
        ),
    )
    reference: Mapped[str] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"), index=True)
    target_type: Mapped[str] = mapped_column(String(20))
    location: Mapped[str] = mapped_column(String(200), default="")
    responsible_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    scheduled_date: Mapped[date] = mapped_column(Date)
    completed_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="planned", index=True)
    observations: Mapped[str] = mapped_column(Text, default="")
    conclusion: Mapped[str] = mapped_column(Text, default="")
    published: Mapped[bool] = mapped_column(Boolean, default=False)
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"), index=True)
    review_status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    review_reason: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(40), default="manual")
    external_reference: Mapped[str | None] = mapped_column(String(200))
    source_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    # One business inspection per drone mission (gg0108); the former
    # per-sortie/per-building rows point to it and are hidden from lists.
    mission_key: Mapped[str | None] = mapped_column(String(120))
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("inspections.id"), index=True)
    apartments: Mapped[list[Apartment]] = relationship(secondary=inspection_apartments)
    building: Mapped[Building] = relationship()
    responsible: Mapped[User] = relationship(foreign_keys=[responsible_id])
    zone: Mapped[Zone | None] = relationship()


class Anomaly(ProblemTracking, Record, Base):
    __tablename__ = "anomalies"
    __table_args__ = (
        Index("uq_simulator_detection_reference", "external_reference", unique=True,
              postgresql_where=text("source = 'simulator_yolo' AND external_reference IS NOT NULL"),
              sqlite_where=text("source = 'simulator_yolo' AND external_reference IS NOT NULL")),
        Index("uq_ai_finding_anomaly", "external_reference", unique=True,
              postgresql_where=text("source IN ('ai_groq', 'ai_reference') AND external_reference IS NOT NULL"),
              sqlite_where=text("source IN ('ai_groq', 'ai_reference') AND external_reference IS NOT NULL")),
        CheckConstraint(
            "severity in ('low','medium','high','critical')", name="anomaly_severity"
        ),
        CheckConstraint(
            "status in ('to_review','confirmed','in_progress','resolved','on_hold')",
            name="anomaly_status",
        ),
    )
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20))
    location: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="to_review")
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"), index=True)
    source: Mapped[str] = mapped_column(String(40), default="manual")
    external_reference: Mapped[str | None] = mapped_column(String(200))
    source_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    apartments: Mapped[list[Apartment]] = relationship(secondary=anomaly_apartments)
    inspection: Mapped[Inspection] = relationship(foreign_keys=[inspection_id])
    recipients: Mapped[list[Apartment]] = relationship(secondary=anomaly_recipients)
    zone: Mapped[Zone | None] = relationship()


class Ticket(ProblemTracking, Record, Base):
    __tablename__ = "tickets"
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    apartment_id: Mapped[int | None] = mapped_column(
        ForeignKey("apartments.id"), index=True
    )
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"), index=True)
    reference: Mapped[str | None] = mapped_column(String(80), unique=True)
    submission_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(Text)
    availability: Mapped[str] = mapped_column(String(400), default="")
    status: Mapped[str] = mapped_column(String(20), default="new")
    client: Mapped[User] = relationship(foreign_keys=[client_id])
    apartment: Mapped[Apartment | None] = relationship()
    zone: Mapped[Zone | None] = relationship()


class Intervention(CaseTracking, Record, Base):
    __tablename__ = "interventions"
    __table_args__ = (
        CheckConstraint(
            "status in ('to_schedule','pending_confirmation','postpone_requested','planned','in_progress','on_hold','completed','closed','cancelled')",
            name="intervention_status",
        ),
        CheckConstraint(
            "priority in ('low','medium','high','critical')",
            name="intervention_priority",
        ),
    )
    reference: Mapped[str] = mapped_column(String(80), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    apartment_id: Mapped[int | None] = mapped_column(
        ForeignKey("apartments.id"), index=True
    )
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"), index=True)
    location: Mapped[str] = mapped_column(String(200), default="")
    zone_id: Mapped[int | None] = mapped_column(ForeignKey("zones.id"), index=True)
    reopen_request_id: Mapped[int | None] = mapped_column(
        ForeignKey("reopen_requests.id"), index=True
    )
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    anomaly_id: Mapped[int | None] = mapped_column(
        ForeignKey("anomalies.id"), index=True
    )
    technician_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id"), index=True
    )
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    scheduled_date: Mapped[date | None] = mapped_column(Date)
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime)
    due_at: Mapped[datetime | None] = mapped_column(DateTime, index=True)
    appointment_status: Mapped[str] = mapped_column(String(30), default="not_proposed")
    client_availability: Mapped[str] = mapped_column(String(1000), default="")
    access_instructions: Mapped[str] = mapped_column(Text, default="")
    appointment_reason: Mapped[str] = mapped_column(Text, default="")
    cancellation_reason: Mapped[str] = mapped_column(Text, default="")
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="to_schedule", index=True)
    completion_report: Mapped[str] = mapped_column(Text, default="")
    inspection_id: Mapped[int | None] = mapped_column(ForeignKey("inspections.id"), index=True)
    lock_version: Mapped[int] = mapped_column(Integer, default=0)
    technician: Mapped[User | None] = relationship(foreign_keys=[technician_id])
    apartment: Mapped[Apartment | None] = relationship()
    building: Mapped[Building] = relationship()
    anomaly: Mapped[Anomaly | None] = relationship()
    ticket: Mapped[Ticket | None] = relationship()
    zone: Mapped[Zone | None] = relationship()
    recipients: Mapped[list[Apartment]] = relationship(
        secondary=intervention_recipients
    )


class StatusChange(Record, Base):
    __tablename__ = "status_changes"
    intervention_id: Mapped[int] = mapped_column(
        ForeignKey("interventions.id"), index=True
    )
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    previous_status: Mapped[str | None] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[User] = relationship()


class Attachment(Record, Base):
    __tablename__ = "attachments"
    # Explicit optional foreign keys retain referential integrity for private files.
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN apartment_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN inspection_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN anomaly_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN ticket_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN intervention_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN reopen_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="attachment_one_parent",
        ),
    )
    apartment_id: Mapped[int | None] = mapped_column(
        ForeignKey("apartments.id"), index=True
    )
    inspection_id: Mapped[int | None] = mapped_column(
        ForeignKey("inspections.id"), index=True
    )
    anomaly_id: Mapped[int | None] = mapped_column(
        ForeignKey("anomalies.id"), index=True
    )
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    intervention_id: Mapped[int | None] = mapped_column(
        ForeignKey("interventions.id"), index=True
    )
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reopen_id: Mapped[int | None] = mapped_column(
        ForeignKey("reopen_requests.id"), index=True
    )
    comment_id: Mapped[int | None] = mapped_column(ForeignKey("comments.id"))
    visibility: Mapped[str] = mapped_column(String(20), default="public")
    filename: Mapped[str] = mapped_column(String(200))
    storage_key: Mapped[str] = mapped_column(String(100), unique=True)
    content_type: Mapped[str] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    phase: Mapped[str] = mapped_column(String(20), default="general")
    include_in_report: Mapped[bool] = mapped_column(Boolean, default=False)
    source_metadata: Mapped[dict] = mapped_column(JSON, default=dict)


class Comment(Record, Base):
    __tablename__ = "comments"
    __table_args__ = (
        CheckConstraint(
            "(ticket_id IS NOT NULL AND intervention_id IS NULL) OR (ticket_id IS NULL AND intervention_id IS NOT NULL)",
            name="comment_one_parent",
        ),
    )
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    intervention_id: Mapped[int | None] = mapped_column(
        ForeignKey("interventions.id"), index=True
    )
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    visibility: Mapped[str] = mapped_column(String(20), default="public")
    author: Mapped[User] = relationship()


class Report(Record, Base):
    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("inspection_id", "version", name="uq_report_version"),
        CheckConstraint("status in ('generated','published')", name="report_status"),
    )
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id"), index=True)
    generated_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    inspection: Mapped[Inspection] = relationship()
    version: Mapped[int] = mapped_column(Integer, default=1)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    # generated: produced automatically when the inspection is validated, not yet
    # visible to clients; published: released to the clients concerned.
    status: Mapped[str] = mapped_column(String(20), default="published", server_default="published")
    generated_at: Mapped[datetime | None] = mapped_column(DateTime, default=now)
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    recipients: Mapped[list["ReportRecipient"]] = relationship(
        cascade="all, delete-orphan"
    )


class ReportRecipient(Base):
    __tablename__ = "report_recipients"
    report_id: Mapped[int] = mapped_column(
        ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True
    )
    purchase_id: Mapped[int] = mapped_column(
        ForeignKey("purchases.id"), primary_key=True
    )
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"))
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)


class ReportApartmentRecipient(Base):
    """Immutable report-to-association snapshot, checked against current links."""
    __tablename__ = "report_apartment_recipients"
    report_id: Mapped[int] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), primary_key=True)
    apartment_id: Mapped[int] = mapped_column(ForeignKey("apartments.id"), primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)


class Notification(Record, Base):
    __tablename__ = "notifications"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    resource_type: Mapped[str | None] = mapped_column(String(30))
    resource_id: Mapped[int | None] = mapped_column(Integer)
    apartment_id: Mapped[int | None] = mapped_column(ForeignKey("apartments.id"))
    building_id: Mapped[int | None] = mapped_column(ForeignKey("buildings.id"))
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    category: Mapped[str] = mapped_column(String(40), default="")
    link: Mapped[str] = mapped_column(String(300), default="")


class AuditLog(Record, Base):
    __tablename__ = "audit_logs"
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(200))
    resource_type: Mapped[str] = mapped_column(String(30))
    resource_id: Mapped[int] = mapped_column(Integer)
    detail: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[User | None] = relationship()


class LoginAttempt(Record, Base):
    __tablename__ = "login_attempts"
    key: Mapped[str] = mapped_column(String(64), index=True)


class ReopenRequest(Record, Base):
    __tablename__ = "reopen_requests"
    __table_args__ = (
        CheckConstraint(
            "(CASE WHEN ticket_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN anomaly_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN intervention_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="reopen_one_parent",
        ),
    )
    reference: Mapped[str] = mapped_column(String(80), unique=True)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    anomaly_id: Mapped[int | None] = mapped_column(
        ForeignKey("anomalies.id"), index=True
    )
    intervention_id: Mapped[int | None] = mapped_column(
        ForeignKey("interventions.id", use_alter=True, name="fk_reopen_intervention"),
        index=True,
    )
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    decision_reason: Mapped[str] = mapped_column(Text, default="")
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    client: Mapped[User] = relationship(foreign_keys=[client_id])


class CaseEvent(Record, Base):
    __tablename__ = "case_events"
    resource_type: Mapped[str] = mapped_column(String(30), index=True)
    resource_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(100))
    visibility: Mapped[str] = mapped_column(String(20), default="public")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    actor: Mapped[User | None] = relationship()


class ResolutionDecision(Record, Base):
    __tablename__ = "resolution_decisions"
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("tickets.id"), index=True)
    anomaly_id: Mapped[int | None] = mapped_column(
        ForeignKey("anomalies.id"), index=True
    )
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    decision: Mapped[str] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(Text)
    actor: Mapped[User] = relationship()


class EmailDelivery(Record, Base):
    __tablename__ = "email_deliveries"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    action_token_id: Mapped[int | None] = mapped_column(ForeignKey("action_tokens.id"))
    encrypted_link: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error_code: Mapped[str] = mapped_column(String(80), default="")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime)
    user: Mapped[User] = relationship()


class SimulatorMission(Base):
    __tablename__ = "simulator_missions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    scope: Mapped[str] = mapped_column(String(20))
    target_references: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="planned", index=True)
    executor_status: Mapped[dict] = mapped_column(JSON, default=dict)
    plan: Mapped[dict] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)
    requested_by: Mapped[User] = relationship()


# ---------------------------------------------------------------------------
# Post-flight vision analysis (Groq). Candidates only: an AI finding becomes an
# anomaly exclusively through an administrator's confirmation.
# ---------------------------------------------------------------------------
class AiAnalysisJob(Base):
    __tablename__ = "ai_analysis_jobs"
    __table_args__ = (
        CheckConstraint("mode in ('standard','detailed','adaptive')", name="ai_job_mode"),
        CheckConstraint("status in ('queued','processing','completed','cancelled','failed')", name="ai_job_status"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(100), unique=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    scope: Mapped[str] = mapped_column(String(20))
    selection: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    total: Mapped[int] = mapped_column(Integer, default=0)
    force: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)


class AiAnalysisTask(Base):
    __tablename__ = "ai_analysis_tasks"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending','queued','processing','completed','failed','cancelled','rate_limited','needs_review')",
            name="ai_task_status"),
        Index("ix_ai_tasks_claim", "status", "next_attempt_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("ai_analysis_jobs.id"), index=True)
    photo_key: Mapped[str] = mapped_column(String(300), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime)
    error_code: Mapped[str] = mapped_column(String(40), default="")
    error: Mapped[str] = mapped_column(String(500), default="")
    result_id: Mapped[int | None] = mapped_column(ForeignKey("ai_analysis_results.id"))
    from_cache: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class AiAnalysisResult(Base):
    __tablename__ = "ai_analysis_results"
    __table_args__ = (
        CheckConstraint("status in ('defects_found','no_defect','needs_review','insufficient_quality')",
                        name="ai_result_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    photo_key: Mapped[str] = mapped_column(String(300), index=True)
    image_sha256: Mapped[str] = mapped_column(String(64), index=True)
    cache_key: Mapped[str] = mapped_column(String(64), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(30))
    preprocess_version: Mapped[str] = mapped_column(String(30))
    mode: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(30))
    image_quality: Mapped[dict] = mapped_column(JSON, default=dict)
    overall_uncertainty: Mapped[str] = mapped_column(String(10))
    needs_human_review: Mapped[bool] = mapped_column(Boolean, default=True)
    summary_fr: Mapped[str] = mapped_column(Text, default="")
    requests_count: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    processing_ms: Mapped[int] = mapped_column(Integer, default=0)
    current: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    analyzed_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    findings: Mapped[list["AiFinding"]] = relationship(back_populates="result", order_by="AiFinding.id")


class AiFinding(Base):
    __tablename__ = "ai_findings"
    __table_args__ = (
        CheckConstraint("class_name in ('crack','leakage','abscission','corrosion','bulge')", name="ai_finding_class"),
        CheckConstraint("review_status in ('pending','confirmed','rejected')", name="ai_finding_review"),
        CheckConstraint("origin in ('model','manual')", name="ai_finding_origin"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    result_id: Mapped[int] = mapped_column(ForeignKey("ai_analysis_results.id"), index=True)
    class_name: Mapped[str] = mapped_column(String(20))
    original_class_name: Mapped[str | None] = mapped_column(String(20))
    description_fr: Mapped[str] = mapped_column(Text)
    visual_location_fr: Mapped[str] = mapped_column(String(200), default="")
    bbox: Mapped[dict | None] = mapped_column(JSON)
    original_bbox: Mapped[dict | None] = mapped_column(JSON)
    visual_cues: Mapped[list] = mapped_column(JSON, default=list)
    uncertainty: Mapped[str | None] = mapped_column(String(10))
    origin: Mapped[str] = mapped_column(String(10), default="model")
    review_status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    reviewer_note: Mapped[str] = mapped_column(String(500), default="")
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    anomaly_id: Mapped[int | None] = mapped_column(ForeignKey("anomalies.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    result: Mapped[AiAnalysisResult] = relationship(back_populates="findings")


class AiProviderUsage(Base):
    """Requests and tokens actually sent, per provider and UTC day (quota and cost evidence)."""

    __tablename__ = "ai_provider_usage"
    provider: Mapped[str] = mapped_column(String(30), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    requests: Mapped[int] = mapped_column(Integer, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    rate_limited: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)
    blocked_until: Mapped[datetime | None] = mapped_column(DateTime)
    last_rate: Mapped[dict] = mapped_column(JSON, default=dict)
    paused_reason: Mapped[str] = mapped_column(String(200), default="")


# ---------------------------------------------------------------------------
# Business inspections (gg0108): photos with a business name, the classification
# proposed by the reference and the one decided by an administrator, kept apart.
# ---------------------------------------------------------------------------
class InspectionPhoto(Base):
    __tablename__ = "inspection_photos"
    __table_args__ = (
        UniqueConstraint("inspection_id", "business_name", name="uq_inspection_photo_name"),
        CheckConstraint("proposed_status in ('defect','no_defect','to_review')", name="photo_proposed_status"),
        CheckConstraint("final_status IS NULL OR final_status in ('defect','no_defect','to_review')",
                        name="photo_final_status"),
        CheckConstraint("validation_status in ('not_validated','validated')", name="photo_validation_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    inspection_id: Mapped[int] = mapped_column(ForeignKey("inspections.id"), index=True)
    attachment_id: Mapped[int] = mapped_column(ForeignKey("attachments.id"), unique=True)
    run_id: Mapped[str] = mapped_column(String(80), default="")
    sortie_index: Mapped[int] = mapped_column(Integer, default=1)
    capture_order: Mapped[int] = mapped_column(Integer, default=0)
    business_name: Mapped[str] = mapped_column(String(60))
    building_id: Mapped[int] = mapped_column(ForeignKey("buildings.id"), index=True)
    apartment_id: Mapped[int | None] = mapped_column(ForeignKey("apartments.id"), index=True)
    facade_ref: Mapped[str | None] = mapped_column(String(120))
    floor_ref: Mapped[str | None] = mapped_column(String(120))
    facade_code: Mapped[str | None] = mapped_column(String(8))
    floor_code: Mapped[str | None] = mapped_column(String(8))
    association_status: Mapped[str] = mapped_column(String(20), default="uncertain")
    apartment_candidates: Mapped[list] = mapped_column(JSON, default=list)
    proposed_status: Mapped[str] = mapped_column(String(20), default="to_review")
    proposed_types: Mapped[list] = mapped_column(JSON, default=list)
    proposed_source: Mapped[str] = mapped_column(String(40), default="reference")
    proposed_detail: Mapped[dict] = mapped_column(JSON, default=dict)
    final_status: Mapped[str | None] = mapped_column(String(20))
    final_types: Mapped[list] = mapped_column(JSON, default=list)
    validation_status: Mapped[str] = mapped_column(String(20), default="not_validated", index=True)
    validated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime)
    note: Mapped[str] = mapped_column(Text, default="")
    image_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    attachment: Mapped[Attachment] = relationship()
    building: Mapped[Building] = relationship()
    apartment: Mapped[Apartment | None] = relationship()
    validated_by: Mapped[User | None] = relationship()

    @property
    def effective_status(self) -> str:
        return self.final_status or self.proposed_status

    @property
    def effective_types(self) -> list:
        return list(self.final_types or []) if self.final_status else list(self.proposed_types or [])


class PhotoClassificationEvent(Base):
    __tablename__ = "photo_classification_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("inspection_photos.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))
    previous: Mapped[dict] = mapped_column(JSON, default=dict)
    new: Mapped[dict] = mapped_column(JSON, default=dict)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    actor: Mapped[User | None] = relationship()


intervention_technicians = Table(
    "intervention_technicians",
    Base.metadata,
    Column("intervention_id", ForeignKey("interventions.id", ondelete="CASCADE"), primary_key=True),
    Column("technician_id", ForeignKey("users.id"), primary_key=True, index=True),
)
intervention_photos = Table(
    "intervention_photos",
    Base.metadata,
    Column("intervention_id", ForeignKey("interventions.id", ondelete="CASCADE"), primary_key=True),
    Column("photo_id", ForeignKey("inspection_photos.id"), primary_key=True),
)


class AppointmentSlot(Base):
    __tablename__ = "appointment_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    intervention_id: Mapped[int] = mapped_column(ForeignKey("interventions.id", ondelete="CASCADE"), index=True)
    start_at: Mapped[datetime] = mapped_column(DateTime)
    end_at: Mapped[datetime] = mapped_column(DateTime)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime)
    responses: Mapped[list["AppointmentResponse"]] = relationship(order_by="AppointmentResponse.id")


class AppointmentResponse(Base):
    __tablename__ = "appointment_responses"
    __table_args__ = (
        UniqueConstraint("slot_id", "client_id", name="uq_appointment_response_client"),
        CheckConstraint("response in ('pending','accepted','postpone_requested')", name="appointment_response"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    slot_id: Mapped[int] = mapped_column(ForeignKey("appointment_slots.id", ondelete="CASCADE"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    apartment_ids: Mapped[list] = mapped_column(JSON, default=list)
    response: Mapped[str] = mapped_column(String(20), default="pending")
    reason: Mapped[str] = mapped_column(Text, default="")
    proposed_start: Mapped[datetime | None] = mapped_column(DateTime)
    proposed_end: Mapped[datetime | None] = mapped_column(DateTime)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime)
    client: Mapped[User] = relationship()
