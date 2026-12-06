"""Voice journaling.

Lifecycle: upload (encrypted temp storage) -> transcribe -> client edits the
transcript -> client saves it as a private-by-default journal entry -> the
audio is deleted only after the entry has been committed. Failed or
interrupted transcription never deletes audio; the client can retry or
discard the recording.
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.ai.transcription import TranscriptionError, transcribe
from app.api.deps import DB, ClientPrincipal
from app.core.config import settings
from app.core.errors import bad_request
from app.core.rate_limit import limiter
from app.core.security import utcnow
from app.models import JournalEntry, VoiceRecording
from app.models.enums import JournalKind, Language, Visibility, VoiceStatus
from app.services import storage
from app.services.access import get_owned
from app.services.sharing import apply_sharing

router = APIRouter(prefix="/voice", tags=["voice journaling"])

ALLOWED_MIME = {"audio/webm", "audio/ogg", "audio/mpeg", "audio/mp4", "audio/x-m4a", "audio/wav", "audio/x-wav"}


class VoiceOut(BaseModel):
    id: uuid.UUID
    status: str
    language: str
    transcript: str | None
    error: str | None
    attempts: int
    audio_available: bool
    journal_entry_id: uuid.UUID | None
    created_at: datetime


def _out(r: VoiceRecording) -> VoiceOut:
    return VoiceOut(
        id=r.id,
        status=r.status,
        language=r.language,
        transcript=r.transcript,
        error=r.error,
        attempts=r.attempts,
        audio_available=bool(r.storage_key) and r.audio_deleted_at is None,
        journal_entry_id=r.journal_entry_id,
        created_at=r.created_at,
    )


def _run_transcription(db, rec: VoiceRecording) -> None:
    rec.attempts += 1
    try:
        audio = storage.get(rec.storage_key)
        rec.transcript = transcribe(audio, rec.mime_type, rec.language)
        rec.status = VoiceStatus.TRANSCRIBED
        rec.error = None
    except (TranscriptionError, FileNotFoundError) as exc:
        rec.status = VoiceStatus.FAILED
        rec.error = str(exc)[:300]


@router.get("", response_model=list[VoiceOut])
def list_pending(principal: ClientPrincipal, db: DB):
    rows = db.scalars(
        select(VoiceRecording)
        .where(
            VoiceRecording.client_id == principal.id,
            VoiceRecording.status.in_([VoiceStatus.UPLOADED, VoiceStatus.TRANSCRIBED, VoiceStatus.FAILED]),
        )
        .order_by(VoiceRecording.created_at.desc())
    )
    return [_out(r) for r in rows]


@router.post("", response_model=VoiceOut, status_code=201)
async def upload(
    principal: ClientPrincipal,
    db: DB,
    file: UploadFile = File(...),
    language: Language = Form(Language.EN),
):
    limiter.hit(f"voice:{principal.id}", 20, 3600)
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_MIME:
        raise bad_request("Unsupported audio format.", code="unsupported_audio")
    data = await file.read(settings.max_audio_bytes + 1)
    if len(data) > settings.max_audio_bytes:
        raise bad_request("This recording is too long. Please keep voice notes under 15 MB.", code="audio_too_large")
    if not data:
        raise bad_request("The recording is empty.", code="audio_empty")
    key = storage.put(data)
    rec = VoiceRecording(
        client_id=principal.id, language=language, mime_type=mime, size_bytes=len(data), storage_key=key
    )
    db.add(rec)
    db.commit()  # the audio is safely recorded before we try to transcribe
    _run_transcription(db, rec)
    db.commit()
    return _out(rec)


@router.post("/{recording_id}/retry", response_model=VoiceOut)
def retry(recording_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    rec = get_owned(db, VoiceRecording, recording_id, principal.id)
    if rec.status not in (VoiceStatus.FAILED, VoiceStatus.UPLOADED) or not rec.storage_key:
        raise bad_request("This recording can't be transcribed again.")
    limiter.hit(f"voice-retry:{principal.id}", 20, 3600)
    _run_transcription(db, rec)
    db.commit()
    return _out(rec)


class SaveIn(BaseModel):
    transcript: str = Field(min_length=1, max_length=50_000)
    title: str | None = Field(default=None, max_length=200)
    visibility: Visibility = Visibility.INHERIT


@router.post("/{recording_id}/save", response_model=VoiceOut)
def save(recording_id: uuid.UUID, body: SaveIn, principal: ClientPrincipal, db: DB):
    rec = get_owned(db, VoiceRecording, recording_id, principal.id)
    if rec.status != VoiceStatus.TRANSCRIBED:
        raise bad_request("Transcribe the recording before saving it.", code="not_transcribed")
    entry = JournalEntry(
        client_id=principal.id,
        kind=JournalKind.VOICE_TRANSCRIPT,
        title=(body.title or "").strip() or None,
        body=body.transcript,
        visibility=body.visibility,
        voice_recording_id=rec.id,
    )
    db.add(entry)
    db.flush()
    apply_sharing(db, entry)
    rec.journal_entry_id = entry.id
    rec.transcript = None  # the journal entry is now the single copy
    rec.status = VoiceStatus.SAVED
    db.commit()  # transcript confirmed saved...
    # ...so the original audio can now be removed.
    if rec.storage_key:
        storage.delete(rec.storage_key)
        rec.storage_key = None
        rec.audio_deleted_at = utcnow()
        db.commit()
    return _out(rec)


@router.delete("/{recording_id}", status_code=204)
def discard(recording_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    rec = get_owned(db, VoiceRecording, recording_id, principal.id)
    if rec.storage_key:
        storage.delete(rec.storage_key)
    rec.storage_key = None
    rec.transcript = None
    rec.audio_deleted_at = rec.audio_deleted_at or utcnow()
    if rec.status != VoiceStatus.SAVED:
        rec.status = VoiceStatus.DISCARDED
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
