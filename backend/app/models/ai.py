"""Private AI companion data. No therapist-facing code path reads these tables."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, EncryptedText, IdMixin, TimestampMixin, UTCDateTime, utcnow
from app.models.enums import SafetyStatus


class AIConversation(IdMixin, TimestampMixin, Base):
    __tablename__ = "ai_conversations"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    title: Mapped[str | None] = mapped_column(EncryptedText())
    mode: Mapped[str] = mapped_column(String(16), nullable=False)
    language: Mapped[str] = mapped_column(String(8), nullable=False)
    # When set, nothing from this conversation is written to AI memory.
    do_not_remember: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AIMessage(IdMixin, Base):
    __tablename__ = "ai_messages"

    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user / assistant
    content: Mapped[str] = mapped_column(EncryptedText(), nullable=False)
    mode: Mapped[str | None] = mapped_column(String(16))
    # Set on user messages the client brought in from their own records.
    attached_resource_type: Mapped[str | None] = mapped_column(String(24))
    attached_resource_id: Mapped[uuid.UUID | None] = mapped_column()
    safety_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    helpful: Mapped[bool | None] = mapped_column(Boolean)  # client rating (AI quality metric)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, nullable=False)


class AIMemory(IdMixin, TimestampMixin, Base):
    """Lightweight interaction preferences — never a psychological profile."""

    __tablename__ = "ai_memory"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)  # preference / interest / name
    value: Mapped[str] = mapped_column(EncryptedText(), nullable=False)
    source_conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ai_conversations.id", ondelete="SET NULL")
    )


class SafetyEvent(IdMixin, TimestampMixin, Base):
    """A human-reviewed escalation record. It holds no conversation content."""

    __tablename__ = "safety_events"

    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)  # ai_companion
    signal: Mapped[str] = mapped_column(String(32), nullable=False)  # matched category, no text
    client_is_minor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=SafetyStatus.OPEN, nullable=False)
    therapist_notified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    handled_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    handled_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    resolution_note: Mapped[str | None] = mapped_column(EncryptedText())
