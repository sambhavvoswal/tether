"""Clinics, therapist-client connections, sessions, notes and AI insights."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, EncryptedText, IdMixin, TimestampMixin, UTCDateTime
from app.models.enums import (
    AssignmentStatus,
    InsightStatus,
    MembershipStatus,
    NoteStatus,
    SessionStatus,
)

_OPEN = "status IN ('pending', 'active', 'disconnect_requested')"


class Clinic(IdMixin, TimestampMixin, Base):
    __tablename__ = "clinics"

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str | None] = mapped_column(String(100))
    contact_email: Mapped[str | None] = mapped_column(String(320))
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)


class ClinicMembership(IdMixin, TimestampMixin, Base):
    __tablename__ = "clinic_memberships"

    clinic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("clinics.id", ondelete="CASCADE"), index=True, nullable=False
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    invited_email: Mapped[str | None] = mapped_column(String(320), index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=MembershipStatus.INVITED, nullable=False)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))

    __table_args__ = (UniqueConstraint("clinic_id", "user_id", name="uq_clinic_member"),)


class ClientAssignment(IdMixin, TimestampMixin, Base):
    """The connection between a client and their (single) primary therapist."""

    __tablename__ = "client_assignments"

    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    therapist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    clinic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("clinics.id"))
    # Set when a therapist invites someone who has no account yet.
    invited_email: Mapped[str | None] = mapped_column(String(320), index=True)
    status: Mapped[str] = mapped_column(String(24), default=AssignmentStatus.PENDING, nullable=False)
    initiated_by: Mapped[str] = mapped_column(String(16), nullable=False)
    client_confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    therapist_confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    activated_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    disconnect_requested_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    disconnect_reason: Mapped[str | None] = mapped_column(EncryptedText())
    ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    ended_reason: Mapped[str | None] = mapped_column(String(40))

    __table_args__ = (
        # MVP rule: one open (pending/active/disconnecting) primary therapist per client.
        Index(
            "uq_client_assignments_one_open_per_client",
            "client_id",
            unique=True,
            postgresql_where=text(_OPEN),
            sqlite_where=text(_OPEN),
        ),
    )


class TherapySession(IdMixin, TimestampMixin, Base):
    __tablename__ = "therapy_sessions"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("client_assignments.id", ondelete="CASCADE"), index=True, nullable=False
    )
    therapist_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    session_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False, index=True)
    duration_minutes: Mapped[int | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(16), default=SessionStatus.UPCOMING, nullable=False)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class SessionNote(IdMixin, TimestampMixin, Base):
    """Therapist-authored clinical note. Only APPROVED notes are official records."""

    __tablename__ = "session_notes"

    session_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("therapy_sessions.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    therapist_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    notes: Mapped[str | None] = mapped_column(EncryptedText())
    key_points: Mapped[str | None] = mapped_column(EncryptedText())
    follow_ups: Mapped[str | None] = mapped_column(EncryptedText())
    goals: Mapped[str | None] = mapped_column(EncryptedText())
    status: Mapped[str] = mapped_column(String(16), default=NoteStatus.DRAFT, nullable=False)
    ai_assisted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class AIInsight(IdMixin, TimestampMixin, Base):
    """AI-generated output for therapists. Never an official clinical record."""

    __tablename__ = "ai_insights"

    therapist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("client_assignments.id", ondelete="CASCADE"), index=True, nullable=False
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("therapy_sessions.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=InsightStatus.NEW, nullable=False)
    content: Mapped[str] = mapped_column(EncryptedText(), nullable=False)  # JSON document
    # References (type + id) to the authorised records the insight was built from.
    source_refs: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    period_start: Mapped[datetime | None] = mapped_column(UTCDateTime())
    period_end: Mapped[datetime | None] = mapped_column(UTCDateTime())


class SharedItemReview(IdMixin, Base):
    """Records that a therapist reviewed a shared item (continuity metric)."""

    __tablename__ = "shared_item_reviews"

    therapist_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)

    __table_args__ = (UniqueConstraint("therapist_id", "resource_type", "resource_id", name="uq_shared_review"),)
