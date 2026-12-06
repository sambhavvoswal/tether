import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.api.deps import DB, ClientPrincipal
from app.models import MoodCheckIn, SharingEvent
from app.models.enums import Mood, Visibility
from app.schemas.common import ORM
from app.services.access import get_owned
from app.services.sharing import apply_sharing

router = APIRouter(prefix="/moods", tags=["moods"])

# Suggested emotion words offered when the client chooses to explore further.
EMOTION_SUGGESTIONS = [
    "calm",
    "hopeful",
    "grateful",
    "content",
    "proud",
    "relieved",
    "tired",
    "lonely",
    "overwhelmed",
    "worried",
    "restless",
    "irritated",
    "sad",
    "frustrated",
    "confused",
    "disconnected",
    "hurt",
    "ashamed",
    "guilty",
    "scared",
    "excited",
    "loved",
]


def _clean_emotions(v: list[str]) -> list[str]:
    seen: list[str] = []
    for e in v:
        e = " ".join(e.split()).lower()[:30]
        if e and e not in seen:
            seen.append(e)
    return seen[:10]


class MoodIn(BaseModel):
    mood: Mood
    emotions: list[str] = Field(default_factory=list, max_length=10)
    intensity: int | None = Field(default=None, ge=1, le=5)
    context: str | None = Field(default=None, max_length=2000)
    visibility: Visibility = Visibility.INHERIT

    @field_validator("emotions")
    @classmethod
    def _emotions(cls, v: list[str]) -> list[str]:
        return _clean_emotions(v)


class MoodUpdate(BaseModel):
    emotions: list[str] | None = Field(default=None, max_length=10)
    intensity: int | None = Field(default=None, ge=1, le=5)
    context: str | None = Field(default=None, max_length=2000)
    visibility: Visibility | None = None


class MoodOut(ORM):
    id: uuid.UUID
    mood: str
    emotions: list[str]
    intensity: int | None
    context: str | None
    visibility: str
    is_shared: bool
    shared_at: datetime | None
    created_at: datetime


class MoodOptions(BaseModel):
    moods: list[str]
    emotions: list[str]


@router.get("/options", response_model=MoodOptions)
def options(principal: ClientPrincipal):
    return {"moods": [m.value for m in Mood], "emotions": EMOTION_SUGGESTIONS}


@router.get("", response_model=list[MoodOut])
def list_moods(
    principal: ClientPrincipal,
    db: DB,
    since: datetime | None = None,
    until: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    stmt = select(MoodCheckIn).where(MoodCheckIn.client_id == principal.id)
    if since:
        stmt = stmt.where(MoodCheckIn.created_at >= since)
    if until:
        stmt = stmt.where(MoodCheckIn.created_at <= until)
    stmt = stmt.order_by(MoodCheckIn.created_at.desc()).limit(limit).offset(offset)
    return list(db.scalars(stmt))


@router.post("", response_model=MoodOut, status_code=status.HTTP_201_CREATED)
def create_mood(body: MoodIn, principal: ClientPrincipal, db: DB):
    item = MoodCheckIn(
        client_id=principal.id,
        mood=body.mood,
        emotions=body.emotions,
        intensity=body.intensity,
        context=(body.context or "").strip() or None,
        visibility=body.visibility,
    )
    db.add(item)
    db.flush()
    apply_sharing(db, item)
    db.commit()
    return item


@router.patch("/{mood_id}", response_model=MoodOut)
def update_mood(mood_id: uuid.UUID, body: MoodUpdate, principal: ClientPrincipal, db: DB):
    item = get_owned(db, MoodCheckIn, mood_id, principal.id)
    data = body.model_dump(exclude_unset=True)
    if "emotions" in data and data["emotions"] is not None:
        item.emotions = _clean_emotions(data["emotions"])
    if "intensity" in data:
        item.intensity = data["intensity"]
    if "context" in data:
        item.context = (data["context"] or "").strip() or None
    if data.get("visibility") is not None:
        item.visibility = data["visibility"]
    apply_sharing(db, item, reason="entry_update")
    db.commit()
    return item


@router.delete("/{mood_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_mood(mood_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    item = get_owned(db, MoodCheckIn, mood_id, principal.id)
    if item.is_shared:
        db.add(
            SharingEvent(client_id=principal.id, action="deleted", resource_type="mood_checkin", resource_id=item.id)
        )
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
