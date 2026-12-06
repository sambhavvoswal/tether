"""Lightweight AI memory: communication preferences and general interests only.

Memory is written only from explicit statements ("call me Asha", "please keep
replies short", "I enjoy painting") — never inferred feelings, symptoms or
assessments. "Don't remember this" switches memory off for the conversation
and removes anything saved from it.
"""

import re
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models import AIConversation, AIMemory

MAX_ITEMS = 25

_FORGET = re.compile(
    r"(don'?t|do not|please don'?t) (remember|save|store|keep) (this|that|it|anything)|"
    r"forget (this|that|what i (just )?said)|keep this off the record|"
    r"(इसे|यह|ये|यह बात) (याद मत रखना|याद न रखें|याद मत रखो|भूल जाओ|भूल जाइए)|"
    r"\b(ise|ye|yeh) yaad (mat|na) rakh",
    re.IGNORECASE,
)

_NAME = [
    # Name must be capitalised ("call me Asha"), so "call me later" is ignored.
    re.compile(r"(?<!n't )(?<!not )\b[Cc]all me ([A-Z][a-zA-Z\-]{1,29}|[ऀ-ॿ]{1,20})(?![\wऀ-ॿ])"),
    re.compile(r"मुझे ([ऀ-ॿ]{1,20}) (?:कहकर|बुलाओ|बुलाइए|कहो)"),
]
_PREFERENCES = [
    (re.compile(r"\b(keep (it|replies|answers|responses) (short|brief))\b", re.IGNORECASE), "Prefers short replies"),
    (
        re.compile(r"\b(longer|more detailed) (replies|answers|responses)\b", re.IGNORECASE),
        "Prefers more detailed replies",
    ),
    (
        re.compile(r"\b(no|don'?t give( me)?|without) advice\b|\bjust (want to|need to) vent\b", re.IGNORECASE),
        "Prefers being listened to without advice",
    ),
    (re.compile(r"\b(ask me|more) questions\b", re.IGNORECASE), "Appreciates gentle questions"),
    (re.compile(r"\b(talk|reply|respond) (to me )?in hindi\b|हिंदी में (बात|जवाब)", re.IGNORECASE), "Prefers Hindi"),
    (re.compile(r"\b(talk|reply|respond) (to me )?in english\b|अंग्रेज़ी में (बात|जवाब)", re.IGNORECASE), "Prefers English"),
    (re.compile(r"छोटे जवाब|संक्षेप में"), "Prefers short replies"),
]
_INTEREST = re.compile(
    r"\bi (?:really )?(?:love|enjoy|like) ((?:to )?[a-z][a-z \-]{2,40}?)(?:[.!,]|$| when| because| and)",
    re.IGNORECASE,
)
# Interests that are really emotional or clinical disclosures are not stored.
_INTEREST_BLOCKLIST = re.compile(
    r"(die|dying|dead|hurt|cry|crying|sleep all|drink|drinking|alcohol|pills|alone|myself|nobody|no one|sad|"
    r"anxious|depress|panic|self|him|her|them|you)",
    re.IGNORECASE,
)


def wants_forget(text: str) -> bool:
    return bool(_FORGET.search(text))


def extract(text: str) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    for pattern in _NAME:
        m = pattern.search(text)
        if m:
            name = m.group(1).strip()
            if 0 < len(name) <= 30:
                items.append(("name", name))
            break
    for pattern, label in _PREFERENCES:
        if pattern.search(text):
            items.append(("preference", label))
    m = _INTEREST.search(text)
    if m:
        interest = m.group(1).strip()
        if not _INTEREST_BLOCKLIST.search(interest):
            items.append(("interest", interest[:60]))
    return items


def remember_from(db: Session, conversation: AIConversation, text: str) -> list[str]:
    """Store explicit preferences from a user message. Returns what was saved."""
    if conversation.do_not_remember:
        return []
    saved: list[str] = []
    for kind, value in extract(text):
        existing = list(
            db.scalars(select(AIMemory).where(AIMemory.client_id == conversation.client_id, AIMemory.kind == kind))
        )
        if kind == "name":
            for row in existing:
                db.delete(row)
        elif any(row.value.lower() == value.lower() for row in existing):
            continue
        db.add(
            AIMemory(
                client_id=conversation.client_id,
                kind=kind,
                value=value,
                source_conversation_id=conversation.id,
            )
        )
        saved.append(value)
    db.flush()
    _trim(db, conversation.client_id)
    return saved


def _trim(db: Session, client_id: uuid.UUID) -> None:
    count = db.scalar(select(func.count()).select_from(AIMemory).where(AIMemory.client_id == client_id))
    if count and count > MAX_ITEMS:
        oldest = list(
            db.scalars(
                select(AIMemory)
                .where(AIMemory.client_id == client_id)
                .order_by(AIMemory.created_at.asc())
                .limit(count - MAX_ITEMS)
            )
        )
        for row in oldest:
            db.delete(row)


def forget_conversation(db: Session, conversation: AIConversation) -> None:
    conversation.do_not_remember = True
    db.execute(delete(AIMemory).where(AIMemory.source_conversation_id == conversation.id))


def load(db: Session, client_id: uuid.UUID) -> list[AIMemory]:
    return list(db.scalars(select(AIMemory).where(AIMemory.client_id == client_id).order_by(AIMemory.created_at)))
