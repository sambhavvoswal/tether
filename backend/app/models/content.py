"""Client-owned content: journals, mood check-ins, voice notes and sharing consent."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, EncryptedText, IdMixin, TimestampMixin, UTCDateTime, utcnow
from app.models.enums import JournalKind, Visibility, VoiceStatus


class JournalEntry(IdMixin, TimestampMixin, Base):
    __tablename__ = "journal_entries"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), default=JournalKind.JOURNAL, nullable=False)
    title: Mapped[str | None] = mapped_column(EncryptedText())
    body: Mapped[str] = mapped_column(EncryptedText(), nullable=False)
    is_draft: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The client's choice for this entry; INHERIT follows the category default.
    visibility: Mapped[str] = mapped_column(String(8), default=Visibility.INHERIT, nullable=False)
    # Materialised effective sharing state, recomputed whenever the client's
    # choice or category default changes. Therapist queries filter on it.
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shared_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    voice_recording_id: Mapped[uuid.UUID | None] = mapped_column()

    __table_args__ = (Index("ix_journal_entries_client_shared", "client_id", "is_shared"),)


class MoodCheckIn(IdMixin, TimestampMixin, Base):
    __tablename__ = "mood_checkins"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    mood: Mapped[str] = mapped_column(String(16), nullable=False)
    emotions: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    intensity: Mapped[int | None] = mapped_column(Integer)  # 1-5, optional, self-reported
    context: Mapped[str | None] = mapped_column(EncryptedText())
    visibility: Mapped[str] = mapped_column(String(8), default=Visibility.INHERIT, nullable=False)
    is_shared: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    shared_at: Mapped[datetime | None] = mapped_column(UTCDateTime())

    __table_args__ = (Index("ix_mood_checkins_client_shared", "client_id", "is_shared"),)


class SharingPreference(IdMixin, TimestampMixin, Base):
    """Category-level sharing default. Absence of a row means private."""

    __tablename__ = "sharing_preferences"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    share_by_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (UniqueConstraint("client_id", "category", name="uq_sharing_pref"),)


class SharingEvent(IdMixin, Base):
    """Append-only sharing history shown to the client."""

    __tablename__ = "sharing_events"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)  # shared / unshared / default_*
    category: Mapped[str | None] = mapped_column(String(24))
    resource_type: Mapped[str | None] = mapped_column(String(24))
    resource_id: Mapped[uuid.UUID | None] = mapped_column()
    detail: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class VoiceRecording(IdMixin, TimestampMixin, Base):
    """Temporary audio awaiting transcription. Audio is removed once the
    transcript is saved (or the client discards the recording); it is kept
    when transcription fails so it can be retried."""

    __tablename__ = "voice_recordings"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=VoiceStatus.UPLOADED, nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str | None] = mapped_column(String(200))
    transcript: Mapped[str | None] = mapped_column(EncryptedText())
    error: Mapped[str | None] = mapped_column(String(300))
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    journal_entry_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("journal_entries.id", ondelete="SET NULL"))
    audio_deleted_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
