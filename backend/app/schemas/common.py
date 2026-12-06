import re
import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

_PHONE = re.compile(r"^\+[1-9]\d{7,14}$")


def normalise_phone(value: str) -> str:
    raw = re.sub(r"[\s\-()]", "", value or "")
    if re.fullmatch(r"[6-9]\d{9}", raw):  # Indian mobile without country code
        raw = "+91" + raw
    elif re.fullmatch(r"0[6-9]\d{9}", raw):
        raw = "+91" + raw[1:]
    elif re.fullmatch(r"91[6-9]\d{9}", raw):
        raw = "+" + raw
    if not _PHONE.match(raw):
        raise ValueError("Enter a valid mobile number, e.g. +91 98765 43210")
    return raw


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    message: str


class ClientProfileOut(ORM):
    preferred_name: str | None
    date_of_birth: date | None
    is_minor: bool = False
    privacy_reviewed_at: datetime | None
    safety_info_acknowledged_at: datetime | None
    onboarding_completed_at: datetime | None
    ai_enabled: bool
    ai_paused_until: datetime | None
    ai_preferences: dict
    insights_use_journals: bool


class TherapistProfileOut(ORM):
    professional_title: str | None
    qualifications: str | None
    registration_body: str | None
    registration_number: str | None
    years_experience: int | None
    specialisations: list[str]
    languages: list[str]
    bio: str | None
    verification_status: str
    submitted_at: datetime | None
    reviewed_at: datetime | None
    review_notes: str | None
    connect_code: str


class UserOut(ORM):
    id: uuid.UUID
    email: str | None
    phone: str | None
    role: str
    full_name: str
    language: str
    email_verified: bool
    phone_verified: bool
    totp_enabled: bool
    created_at: datetime


class MeOut(UserOut):
    client_profile: ClientProfileOut | None = None
    therapist_profile: TherapistProfileOut | None = None
    mfa_required: bool = False
