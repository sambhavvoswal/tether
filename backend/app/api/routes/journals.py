import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import DB, ClientPrincipal
from app.models import JournalEntry, SharingEvent, VoiceRecording
from app.models.enums import JournalKind, Visibility
from app.schemas.common import ORM
from app.services.access import get_owned
from app.services.sharing import apply_sharing

router = APIRouter(prefix="/journals", tags=["journals"])

EditableKind = Literal["journal", "session_reflection", "milestone"]


class JournalIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=50_000)
    kind: EditableKind = "journal"
    visibility: Visibility = Visibility.INHERIT
    is_draft: bool = False


class JournalUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=50_000)
    visibility: Visibility | None = None
    is_draft: bool | None = None


class JournalOut(ORM):
    id: uuid.UUID
    kind: str
    title: str | None
    body: str
    is_draft: bool
    visibility: str
    is_shared: bool
    shared_at: datetime | None
    created_at: datetime
    updated_at: datetime
    from_voice: bool = False


def _out(entry: JournalEntry) -> JournalOut:
    out = JournalOut.model_validate(entry)
    out.from_voice = entry.voice_recording_id is not None
    return out


@router.get("", response_model=list[JournalOut])
def list_entries(
    principal: ClientPrincipal,
    db: DB,
    kind: JournalKind | None = None,
    shared: bool | None = None,
    drafts: bool | None = None,
    order: Literal["newest", "oldest"] = "newest",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    stmt = select(JournalEntry).where(JournalEntry.client_id == principal.id)
    if kind is not None:
        stmt = stmt.where(JournalEntry.kind == kind)
    if shared is not None:
        stmt = stmt.where(JournalEntry.is_shared == shared)
    if drafts is not None:
        stmt = stmt.where(JournalEntry.is_draft == drafts)
    sort = JournalEntry.created_at.desc() if order == "newest" else JournalEntry.created_at.asc()
    stmt = stmt.order_by(sort).limit(limit).offset(offset)
    return [_out(e) for e in db.scalars(stmt)]


@router.post("", response_model=JournalOut, status_code=status.HTTP_201_CREATED)
def create_entry(body: JournalIn, principal: ClientPrincipal, db: DB):
    entry = JournalEntry(
        client_id=principal.id,
        kind=body.kind,
        title=(body.title or "").strip() or None,
        body=body.body,
        visibility=body.visibility,
        is_draft=body.is_draft,
    )
    db.add(entry)
    db.flush()
    apply_sharing(db, entry)
    db.commit()
    return _out(entry)


@router.get("/{entry_id}", response_model=JournalOut)
def get_entry(entry_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    return _out(get_owned(db, JournalEntry, entry_id, principal.id))


@router.patch("/{entry_id}", response_model=JournalOut)
def update_entry(entry_id: uuid.UUID, body: JournalUpdate, principal: ClientPrincipal, db: DB):
    entry = get_owned(db, JournalEntry, entry_id, principal.id)
    data = body.model_dump(exclude_unset=True)
    if "title" in data:
        entry.title = (data["title"] or "").strip() or None
    if data.get("body") is not None:
        entry.body = data["body"]
    if data.get("visibility") is not None:
        entry.visibility = data["visibility"]
    if data.get("is_draft") is not None:
        entry.is_draft = data["is_draft"]
    apply_sharing(db, entry, reason="entry_update")
    db.commit()
    return _out(entry)


@router.delete("/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_entry(entry_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    entry = get_owned(db, JournalEntry, entry_id, principal.id)
    if entry.is_shared:
        db.add(
            SharingEvent(
                client_id=principal.id,
                action="deleted",
                resource_type="journal_entry",
                resource_id=entry.id,
            )
        )
    for rec in db.scalars(select(VoiceRecording).where(VoiceRecording.journal_entry_id == entry.id)):
        rec.journal_entry_id = None
    db.delete(entry)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
