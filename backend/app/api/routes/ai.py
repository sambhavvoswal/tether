"""Private AI companion. Only the owning client can reach these routes;
there is deliberately no therapist or admin path to conversation content."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.ai import companion, memory, safety
from app.api.deps import DB, ClientPrincipal
from app.core.config import settings
from app.core.errors import forbidden, not_found
from app.core.security import utcnow
from app.models import (
    AIConversation,
    AIMemory,
    AIMessage,
    ClientProfile,
    JournalEntry,
    MoodCheckIn,
    SafetyEvent,
    User,
)
from app.models.enums import AIMode, Language, NotificationKind, Role
from app.services.access import get_owned, is_minor
from app.services.audit import audit
from app.services.notifications import notify
from app.services.sharing import active_therapist_id

router = APIRouter(prefix="/ai", tags=["ai companion"])


class ConversationIn(BaseModel):
    mode: AIMode | None = None
    title: str | None = Field(default=None, max_length=120)


class ConversationOut(BaseModel):
    id: uuid.UUID
    title: str | None
    mode: str
    language: str
    do_not_remember: bool
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    mode: str | None
    attached_resource_type: str | None
    safety_flag: bool
    helpful: bool | None
    created_at: datetime


class ConversationDetail(ConversationOut):
    messages: list[MessageOut]


class Attachment(BaseModel):
    resource_type: Literal["journal_entry", "mood_checkin"]
    resource_id: uuid.UUID


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    mode: AIMode | None = None
    attach: Attachment | None = None


class ReplyOut(BaseModel):
    user_message: MessageOut
    reply: MessageOut
    mode_used: str
    mode_adapted: bool
    remembered: list[str]
    safety_support_shown: bool


def _conv_out(c: AIConversation) -> ConversationOut:
    return ConversationOut(
        id=c.id,
        title=c.title,
        mode=c.mode,
        language=c.language,
        do_not_remember=c.do_not_remember,
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _msg_out(m: AIMessage) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        mode=m.mode,
        attached_resource_type=m.attached_resource_type,
        safety_flag=m.safety_flag,
        helpful=m.helpful,
        created_at=m.created_at,
    )


def _profile(db, principal) -> ClientProfile:
    return db.get(ClientProfile, principal.id)


def _ensure_ai_available(profile: ClientProfile) -> None:
    if not profile.ai_enabled:
        raise forbidden("The AI companion is turned off. You can turn it on in settings.", code="ai_disabled")
    if profile.ai_paused_until and profile.ai_paused_until > utcnow():
        raise forbidden("The AI companion is paused.", code="ai_paused")


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(principal: ClientPrincipal, db: DB):
    rows = db.scalars(
        select(AIConversation)
        .where(AIConversation.client_id == principal.id)
        .order_by(AIConversation.updated_at.desc())
        .limit(100)
    )
    return [_conv_out(c) for c in rows]


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(body: ConversationIn, principal: ClientPrincipal, db: DB):
    profile = _profile(db, principal)
    _ensure_ai_available(profile)
    prefs = companion.merged_preferences(profile.ai_preferences)
    mode = body.mode.value if body.mode and body.mode.value in prefs["allowed_modes"] else prefs["default_mode"]
    c = AIConversation(
        client_id=principal.id, mode=mode, language=principal.user.language, title=(body.title or "").strip() or None
    )
    db.add(c)
    db.commit()
    return _conv_out(c)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    c = get_owned(db, AIConversation, conversation_id, principal.id)
    msgs = db.scalars(select(AIMessage).where(AIMessage.conversation_id == c.id).order_by(AIMessage.created_at))
    return ConversationDetail(**_conv_out(c).model_dump(), messages=[_msg_out(m) for m in msgs])


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    mode: AIMode | None = None
    language: Language | None = None


@router.patch("/conversations/{conversation_id}", response_model=ConversationOut)
def update_conversation(conversation_id: uuid.UUID, body: ConversationUpdate, principal: ClientPrincipal, db: DB):
    c = get_owned(db, AIConversation, conversation_id, principal.id)
    data = body.model_dump(exclude_unset=True)
    if "title" in data:
        c.title = (data["title"] or "").strip() or None
    if data.get("mode"):
        prefs = companion.merged_preferences(_profile(db, principal).ai_preferences)
        if data["mode"] in prefs["allowed_modes"]:
            c.mode = data["mode"]
    if data.get("language"):
        c.language = data["language"]
    db.commit()
    return _conv_out(c)


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    c = get_owned(db, AIConversation, conversation_id, principal.id)
    db.execute(delete(AIMemory).where(AIMemory.source_conversation_id == c.id))
    db.delete(c)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/conversations/{conversation_id}/forget", response_model=ConversationOut)
def forget_conversation(conversation_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    c = get_owned(db, AIConversation, conversation_id, principal.id)
    memory.forget_conversation(db, c)
    db.commit()
    return _conv_out(c)


def _attachment_text(db, principal, att: Attachment) -> str:
    """The client explicitly brings one of their own records into the conversation."""
    if att.resource_type == "journal_entry":
        e = get_owned(db, JournalEntry, att.resource_id, principal.id)
        title = f"{e.title}\n" if e.title else ""
        return f"[Shared from my journal, {e.created_at:%d %b %Y}]\n{title}{e.body[:6000]}"
    m = get_owned(db, MoodCheckIn, att.resource_id, principal.id)
    parts = [f"[Shared from my mood check-in, {m.created_at:%d %b %Y}] Mood: {m.mood}"]
    if m.emotions:
        parts.append("Emotions: " + ", ".join(m.emotions))
    if m.intensity:
        parts.append(f"Intensity: {m.intensity}/5")
    if m.context:
        parts.append(m.context)
    return "\n".join(parts)


def _raise_safety_event(db, principal, profile: ClientProfile, signal: safety.SafetySignal, request: Request) -> None:
    event = SafetyEvent(
        client_id=principal.id, source="ai_companion", signal=signal.category, client_is_minor=is_minor(profile)
    )
    db.add(event)
    db.flush()
    if settings.escalation_notify_platform_admins:
        for admin_id in db.scalars(select(User.id).where(User.role == Role.PLATFORM_ADMIN, User.is_active)):
            notify(db, admin_id, NotificationKind.SAFETY, "safety_admin", "/admin/safety")
    if settings.escalation_notify_therapist:
        therapist_id = active_therapist_id(db, principal.id)
        if therapist_id:
            notify(db, therapist_id, NotificationKind.SAFETY, "safety_alert", f"/therapist/clients/{principal.id}")
            event.therapist_notified = True
    audit(
        db,
        "safety.event_created",
        actor=principal,
        resource_type="safety_event",
        resource_id=event.id,
        subject_user_id=principal.id,
        request=request,
        signal=signal.category,
    )


@router.post("/conversations/{conversation_id}/messages", response_model=ReplyOut, status_code=201)
def send_message(conversation_id: uuid.UUID, body: MessageIn, principal: ClientPrincipal, request: Request, db: DB):
    c = get_owned(db, AIConversation, conversation_id, principal.id)
    profile = _profile(db, principal)
    _ensure_ai_available(profile)
    prefs = companion.merged_preferences(profile.ai_preferences)
    lang = c.language

    content = body.content.strip()
    if body.attach:
        content = f"{content}\n\n{_attachment_text(db, principal, body.attach)}"
    user_msg = AIMessage(
        conversation_id=c.id,
        role="user",
        content=content,
        attached_resource_type=body.attach.resource_type if body.attach else None,
        attached_resource_id=body.attach.resource_id if body.attach else None,
    )
    db.add(user_msg)
    db.flush()
    if c.title is None:
        c.title = body.content.strip()[:60]

    remembered: list[str] = []
    signal = safety.detect(content)
    mode_used, adapted = companion.select_mode(body.content, body.mode or c.mode, prefs)

    if signal is not None:
        user_msg.safety_flag = True
        _raise_safety_event(db, principal, profile, signal, request)
        reply_text = safety.supportive_response(
            lang,
            minor=is_minor(profile),
            escalation_enabled=settings.escalation_notify_platform_admins or settings.escalation_notify_therapist,
        )
        model = "safety-protocol"
        if memory.wants_forget(body.content):
            memory.forget_conversation(db, c)
    elif memory.wants_forget(body.content):
        memory.forget_conversation(db, c)
        reply_text, model = companion.FORGET_ACK.get(lang, companion.FORGET_ACK["en"]), "system"
    else:
        remembered = memory.remember_from(db, c, body.content)
        history_rows = list(
            db.scalars(
                select(AIMessage)
                .where(AIMessage.conversation_id == c.id)
                .order_by(AIMessage.created_at.desc())
                .limit(settings.ai_max_history_messages)
            )
        )[::-1]
        history = [{"role": m.role, "content": m.content} for m in history_rows if not m.safety_flag]
        memories = [(m.kind, m.value) for m in memory.load(db, principal.id)]
        name = next((v for k, v in memories if k == "name"), None) or profile.preferred_name
        reply_text, model = companion.generate_reply(
            history=history,
            mode=mode_used,
            lang=lang,
            prefs=prefs,
            memories=memories,
            minor=is_minor(profile),
            preferred_name=name,
        )

    reply = AIMessage(
        conversation_id=c.id, role="assistant", content=reply_text, mode=mode_used, safety_flag=signal is not None
    )
    db.add(reply)
    c.updated_at = utcnow()
    db.commit()
    return ReplyOut(
        user_message=_msg_out(user_msg),
        reply=_msg_out(reply),
        mode_used=mode_used,
        mode_adapted=adapted,
        remembered=remembered,
        safety_support_shown=signal is not None,
    )


class FeedbackIn(BaseModel):
    helpful: bool


@router.post("/messages/{message_id}/feedback", response_model=MessageOut)
def message_feedback(message_id: uuid.UUID, body: FeedbackIn, principal: ClientPrincipal, db: DB):
    m = db.get(AIMessage, message_id)
    if m is None or m.role != "assistant":
        raise not_found("Message")
    get_owned(db, AIConversation, m.conversation_id, principal.id)
    m.helpful = body.helpful
    db.commit()
    return _msg_out(m)


class MemoryOut(BaseModel):
    id: uuid.UUID
    kind: str
    value: str
    created_at: datetime


@router.get("/memory", response_model=list[MemoryOut])
def list_memory(principal: ClientPrincipal, db: DB):
    return [
        MemoryOut(id=m.id, kind=m.kind, value=m.value, created_at=m.created_at) for m in memory.load(db, principal.id)
    ]


@router.delete("/memory/{memory_id}", status_code=204)
def delete_memory(memory_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    m = get_owned(db, AIMemory, memory_id, principal.id)
    db.delete(m)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/memory", status_code=204)
def clear_memory(principal: ClientPrincipal, db: DB):
    db.execute(delete(AIMemory).where(AIMemory.client_id == principal.id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
