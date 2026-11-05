from datetime import date, datetime, timezone
from typing import Literal
from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

Severity = Literal["low", "medium", "high", "critical"]
Category = Literal["crack", "humidity", "corrosion", "detachment", "erosion", "other"]
InspectionStatus = Literal["planned", "in_progress", "completed", "cancelled"]
InterventionStatus = Literal[
    "to_schedule",
    "planned",
    "in_progress",
    "on_hold",
    "completed",
    "closed",
    "cancelled",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CredentialInput(Input):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class Login(CredentialInput):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class EmailInput(Input):
    email: EmailStr


class Activate(CredentialInput):
    token: str = Field(min_length=20, max_length=128)
    password: str = Field(min_length=12, max_length=128)


class ProfileInput(Input):
    name: str = Field(min_length=2, max_length=120)
    phone: str = Field(default="", max_length=30)


class PasswordInput(CredentialInput):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class UserInput(ProfileInput):
    email: EmailStr
    role: Literal["client", "technician"] = "client"
    specialty: str = Field(default="", max_length=120)

    @field_validator("email", mode="after")
    @classmethod
    def normalized_email(cls, value):
        return str(value).lower()


class UserUpdate(ProfileInput):
    specialty: str = Field(default="", max_length=120)
    active: bool = True


class GeographicInput(Input):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError(
                "Renseignez ensemble latitude et longitude, ou laissez les deux vides."
            )
        return self


class ResidenceInput(GeographicInput):
    name: str = Field(min_length=2, max_length=120)
    address: str = Field(min_length=5, max_length=300)
    description: str = Field(default="", max_length=10000)

    address_line: str = Field(default="", max_length=300)
    city: str = Field(default="", max_length=120)
    postal_code: str = Field(default="", max_length=30)
    region: str = Field(default="", max_length=120)
    country: str = Field(default="", max_length=100)


class BuildingInput(GeographicInput):
    residence_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=10000)

    reference: str | None = Field(default=None, min_length=2, max_length=80)


class ZoneInput(Input):
    building_id: int = Field(gt=0)
    name: str = Field(min_length=2, max_length=160)
    kind: Literal[
        "facade", "roof", "stairs", "parking", "elevator", "technical", "other"
    ]
    floor: int | None = Field(default=None, ge=-5, le=200)
    description: str = Field(default="", max_length=10000)


class ApartmentInput(Input):
    building_id: int = Field(gt=0)
    reference: str = Field(min_length=2, max_length=80)
    floor: int = Field(default=0, ge=-5, le=200)
    surface: float = Field(gt=0, le=100000)
    rooms: int = Field(gt=0, le=100)
    description: str = Field(default="", max_length=10000)


class PurchaseInput(Input):
    apartment_id: int = Field(gt=0)
    client_id: int | None = Field(default=None, gt=0)
    client_email: EmailStr | None = None
    client_name: str | None = Field(default=None, min_length=2, max_length=120)
    reference: str = Field(min_length=2, max_length=80)
    purchase_date: date
    transfer: bool = False

    @field_validator("purchase_date")
    @classmethod
    def not_future(cls, value):
        if value > date.today():
            raise ValueError("La date d’achat ne peut pas être future.")
        return value


class InspectionInput(Input):
    title: str = Field(min_length=3, max_length=200)
    building_id: int = Field(gt=0)
    target_type: Literal["apartment", "building", "facade", "common"]
    location: str = Field(default="", max_length=200)
    apartment_ids: list[int] = Field(default_factory=list, max_length=500)
    responsible_id: int = Field(gt=0)
    scheduled_date: date
    completed_date: date | None = None
    status: InspectionStatus = "planned"
    observations: str = Field(default="", max_length=20000)
    conclusion: str = Field(default="", max_length=20000)

    zone_id: int | None = Field(default=None, gt=0)


class AnomalyInput(Input):
    inspection_id: int = Field(gt=0)
    title: str = Field(min_length=3, max_length=200)
    category: Category
    description: str = Field(min_length=5, max_length=20000)
    severity: Severity = "medium"
    location: str = Field(min_length=2, max_length=200)
    status: Literal["to_review", "confirmed", "in_progress", "resolved"] = "to_review"
    apartment_ids: list[int] = Field(default_factory=list, max_length=500)
    recipient_apartment_ids: list[int] | None = Field(default=None, max_length=500)
    zone_id: int | None = Field(default=None, gt=0)


class TicketInput(Input):
    apartment_id: int | None = Field(default=None, gt=0)
    zone_id: int | None = Field(default=None, gt=0)
    submission_key: str | None = Field(default=None, min_length=16, max_length=100)
    title: str = Field(min_length=3, max_length=200)
    category: Category
    description: str = Field(min_length=10, max_length=20000)
    availability: str = Field(default="", max_length=400)


class TicketStatus(Input):
    status: Literal["new", "reviewed", "in_progress", "resolved", "rejected"]

    reason: str = Field(default="", max_length=5000)


class InterventionInput(Input):
    title: str = Field(min_length=3, max_length=200)
    apartment_id: int | None = Field(default=None, gt=0)
    building_id: int = Field(gt=0)
    location: str = Field(default="", max_length=200)
    ticket_id: int | None = Field(default=None, gt=0)
    anomaly_id: int | None = Field(default=None, gt=0)
    technician_id: int | None = Field(default=None, gt=0)
    description: str = Field(min_length=5, max_length=20000)
    priority: Severity = "medium"
    scheduled_date: date | None = None

    zone_id: int | None = Field(default=None, gt=0)
    reopen_request_id: int | None = Field(default=None, gt=0)
    recipient_apartment_ids: list[int] | None = Field(default=None, max_length=500)
    due_at: datetime | None = None
    priority_reason: str = Field(default="", max_length=2000)


class ProgressInput(Input):
    status: InterventionStatus
    completion_report: str = Field(default="", max_length=20000)

    hold_reason: (
        Literal[
            "missing_material",
            "access",
            "client_response",
            "internal_decision",
            "other",
        ]
        | None
    ) = None
    hold_explanation: str = Field(default="", max_length=2000)
    next_actor_id: int | None = Field(default=None, gt=0)
    next_action: str = Field(default="", max_length=500)
    follow_up_at: datetime | None = None


class CommentInput(Input):
    body: str = Field(min_length=1, max_length=5000)

    visibility: Literal["public", "internal"] = "public"


class InspectionWork(Input):
    observations: str = Field(default="", max_length=20000)
    conclusion: str = Field(default="", max_length=20000)
    status: InspectionStatus = "in_progress"
    completed_date: date | None = None


class ReviewInput(Input):
    decision: Literal["approve", "request_changes"]
    reason: str = Field(default="", max_length=5000)


class ReopenInput(Input):
    reason: str = Field(min_length=10, max_length=5000)


class ReopenDecision(Input):
    status: Literal["accepted", "rejected", "completed"]
    reason: str = Field(min_length=10, max_length=5000)


class ResolutionInput(Input):
    decision: Literal[
        "request_confirmation", "confirm", "persists", "resolve", "control_required"
    ]
    reason: str = Field(default="", max_length=5000)
    override_client: bool = False
    control_inspection_id: int | None = Field(default=None, gt=0)


class AppointmentInput(Input):
    start: datetime
    end: datetime
    technician_id: int = Field(gt=0)
    client_availability: str = Field(default="", max_length=1000)
    access_instructions: str = Field(default="", max_length=5000)
    reason: str = Field(default="", max_length=2000)
    allow_conflict: bool = False

    @field_validator("start", "end")
    @classmethod
    def aware_time(cls, value):
        if value.tzinfo is None:
            raise ValueError("Un fuseau horaire est obligatoire.")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    @model_validator(mode="after")
    def valid_window(self):
        if self.end <= self.start:
            raise ValueError("La fin du créneau doit suivre son début.")
        return self


class AppointmentReply(Input):
    decision: Literal["confirm", "request_change"]
    reason: str = Field(default="", max_length=2000)


class ReasonInput(Input):
    reason: str = Field(min_length=10, max_length=5000)


class HoldInput(Input):
    hold_reason: Literal[
        "missing_material", "access", "client_response", "internal_decision", "other"
    ]
    hold_explanation: str = Field(min_length=5, max_length=2000)
    next_actor_id: int = Field(gt=0)
    next_action: str = Field(min_length=5, max_length=500)
    follow_up_at: datetime


class TriageInput(Input):
    assignee_id: int = Field(gt=0)


class ControlVisitInput(Input):
    responsible_id: int = Field(gt=0)
    scheduled_date: date
    reason: str = Field(min_length=10, max_length=5000)
