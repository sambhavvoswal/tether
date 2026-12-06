"""Client timeline and personal insights.

Insights are descriptive and gentle — no scores, streaks or judgements. Mood
patterns use the client's own check-ins; themes and "connections" use journal
text only if the client has opted in (``insights_use_journals``).
"""

import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import DB, ClientPrincipal
from app.core.security import utcnow
from app.models import ClientProfile, JournalEntry, MoodCheckIn, TherapySession
from app.models.enums import JournalKind, SessionStatus
from app.services.text_analysis import keywords

router = APIRouter(tags=["timeline & insights"])


class TimelineItem(BaseModel):
    type: Literal["journal", "session_reflection", "voice_transcript", "milestone", "mood_checkin", "session"]
    id: uuid.UUID
    at: datetime
    title: str
    preview: str | None
    shared: bool
    is_draft: bool = False


@router.get("/timeline", response_model=list[TimelineItem])
def timeline(
    principal: ClientPrincipal,
    db: DB,
    days: int = Query(90, ge=1, le=3650),
    include: list[str] = Query(
        default=["journal", "session_reflection", "voice_transcript", "milestone", "mood_checkin", "session"]
    ),
):
    since = utcnow() - timedelta(days=days)
    items: list[TimelineItem] = []
    journal_kinds = [k for k in include if k in {j.value for j in JournalKind}]
    if journal_kinds:
        for e in db.scalars(
            select(JournalEntry).where(
                JournalEntry.client_id == principal.id,
                JournalEntry.created_at >= since,
                JournalEntry.kind.in_(journal_kinds),
            )
        ):
            items.append(
                TimelineItem(
                    type=e.kind,
                    id=e.id,
                    at=e.created_at,
                    title=e.title or "",
                    preview=e.body[:160],
                    shared=e.is_shared,
                    is_draft=e.is_draft,
                )
            )
    if "mood_checkin" in include:
        for m in db.scalars(
            select(MoodCheckIn).where(
                MoodCheckIn.client_id == principal.id,
                MoodCheckIn.created_at >= since,
            )
        ):
            items.append(
                TimelineItem(
                    type="mood_checkin",
                    id=m.id,
                    at=m.created_at,
                    title=m.mood,
                    preview=", ".join(m.emotions) if m.emotions else None,
                    shared=m.is_shared,
                )
            )
    if "session" in include:
        for s in db.scalars(
            select(TherapySession).where(
                TherapySession.client_id == principal.id,
                TherapySession.session_at >= since,
                TherapySession.status != SessionStatus.CANCELLED,
            )
        ):
            # Only the date is shown to the client; therapist notes are never exposed here.
            items.append(
                TimelineItem(type="session", id=s.id, at=s.session_at, title=s.status, preview=None, shared=True)
            )
    items.sort(key=lambda i: i.at, reverse=True)
    return items


class MoodWeek(BaseModel):
    week_start: str
    counts: dict[str, int]


class Theme(BaseModel):
    word: str
    entries: int


class Connection(BaseModel):
    theme: str
    recent_entries: int
    earlier_dates: list[str]


class InsightsOut(BaseModel):
    period_days: int
    checkins: int
    mood_distribution: dict[str, int]
    mood_by_week: list[MoodWeek]
    common_emotions: list[Theme]
    journals_written: int
    themes_enabled: bool
    themes: list[Theme]
    connections: list[Connection]


@router.get("/insights", response_model=InsightsOut)
def insights(principal: ClientPrincipal, db: DB, days: int = Query(30, ge=7, le=365)):
    profile = db.get(ClientProfile, principal.id)
    now = utcnow()
    since = now - timedelta(days=days)
    moods = list(
        db.scalars(
            select(MoodCheckIn)
            .where(MoodCheckIn.client_id == principal.id, MoodCheckIn.created_at >= since)
            .order_by(MoodCheckIn.created_at)
        )
    )
    dist = Counter(m.mood for m in moods)
    weeks: dict[str, Counter] = defaultdict(Counter)
    for m in moods:
        start = (m.created_at - timedelta(days=m.created_at.weekday())).date().isoformat()
        weeks[start][m.mood] += 1
    emotions = Counter(e for m in moods for e in (m.emotions or []))

    recent = list(
        db.scalars(
            select(JournalEntry).where(
                JournalEntry.client_id == principal.id,
                JournalEntry.created_at >= since,
                JournalEntry.is_draft.is_(False),
            )
        )
    )
    themes: list[Theme] = []
    connections: list[Connection] = []
    if profile.insights_use_journals and recent:
        themes = [Theme(word=w, entries=c) for w, c in keywords([e.body for e in recent], top=8)]
        earlier = list(
            db.scalars(
                select(JournalEntry)
                .where(
                    JournalEntry.client_id == principal.id,
                    JournalEntry.created_at < since,
                    JournalEntry.is_draft.is_(False),
                )
                .order_by(JournalEntry.created_at.desc())
                .limit(500)
            )
        )
        for theme in themes[:5]:
            dates = [e.created_at.date().isoformat() for e in earlier if theme.word in e.body.lower()]
            if dates:
                connections.append(
                    Connection(
                        theme=theme.word,
                        recent_entries=theme.entries,
                        earlier_dates=sorted(set(dates), reverse=True)[:3],
                    )
                )

    return InsightsOut(
        period_days=days,
        checkins=len(moods),
        mood_distribution=dict(dist),
        mood_by_week=[MoodWeek(week_start=k, counts=dict(v)) for k, v in sorted(weeks.items())],
        common_emotions=[Theme(word=e, entries=c) for e, c in emotions.most_common(6)],
        journals_written=len(recent),
        themes_enabled=profile.insights_use_journals,
        themes=themes,
        connections=connections,
    )
