"""Permission-checked, audited data exports (PDF / CSV / DOCX)."""

import json
import uuid
from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select

from app.ai.therapist_ai import AI_LABEL
from app.api.deps import DB, RecentAuth, check_staff_mfa, require_verified_therapist
from app.core.errors import forbidden
from app.core.security import utcnow
from app.models import AIInsight, ClientProfile, JournalEntry, MoodCheckIn, SessionNote, TherapySession, User
from app.models.enums import AssignmentStatus, InsightKind, InsightStatus, JournalKind, NoteStatus, Role
from app.services.access import any_assignment_for_therapist
from app.services.audit import audit
from app.services.export import RENDERERS, ExportDoc, Row, Section

router = APIRouter(tags=["exports"])

Format = Literal["pdf", "csv", "docx"]


def _send(doc: ExportDoc, fmt: str, filename: str) -> Response:
    render, mime = RENDERERS[fmt]
    return Response(
        content=render(doc),
        media_type=mime,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}.{fmt}"',
            "Cache-Control": "no-store",
        },
    )


def _shared_label(item) -> str:
    return "shared with therapist" if item.is_shared else "private"


@router.get("/exports/me")
def export_client(
    principal: RecentAuth,
    request: Request,
    db: DB,
    format: Format = "pdf",
    include: list[Literal["journals", "reflections", "transcripts", "moods"]] = Query(
        default=["journals", "reflections", "transcripts", "moods"]
    ),
):
    if principal.role != Role.CLIENT:
        raise forbidden()
    sections: list[Section] = []
    kinds = {
        "journals": ("Journal entries", [JournalKind.JOURNAL, JournalKind.MILESTONE]),
        "reflections": ("Personal and session reflections", [JournalKind.SESSION_REFLECTION]),
        "transcripts": ("Voice transcripts", [JournalKind.VOICE_TRANSCRIPT]),
    }
    for key, (heading, ks) in kinds.items():
        if key in include:
            rows = db.scalars(
                select(JournalEntry)
                .where(JournalEntry.client_id == principal.id, JournalEntry.kind.in_(ks))
                .order_by(JournalEntry.created_at)
            )
            sections.append(
                Section(
                    heading,
                    [
                        Row(
                            e.created_at,
                            e.kind + (" (draft)" if e.is_draft else ""),
                            e.title or "",
                            e.body,
                            _shared_label(e),
                        )
                        for e in rows
                    ],
                )
            )
    if "moods" in include:
        rows = db.scalars(
            select(MoodCheckIn).where(MoodCheckIn.client_id == principal.id).order_by(MoodCheckIn.created_at)
        )
        sections.append(
            Section(
                "Mood check-ins",
                [
                    Row(
                        m.created_at,
                        "mood",
                        m.mood,
                        "; ".join(
                            filter(
                                None,
                                [
                                    ", ".join(m.emotions or []),
                                    f"intensity {m.intensity}/5" if m.intensity else None,
                                    m.context,
                                ],
                            )
                        ),
                        _shared_label(m),
                    )
                    for m in rows
                ],
            )
        )
    doc = ExportDoc(
        title="My Tether records",
        subtitle=principal.user.full_name,
        generated_at=utcnow(),
        sections=sections,
        footer="Personal and confidential",
    )
    audit(
        db,
        "export.client",
        actor=principal,
        subject_user_id=principal.id,
        request=request,
        format=format,
        include=list(include),
    )
    db.commit()
    return _send(doc, format, f"tether-export-{utcnow():%Y%m%d}")


@router.get("/therapist/clients/{client_id}/export")
def export_for_therapist(client_id: uuid.UUID, principal: RecentAuth, request: Request, db: DB, format: Format = "pdf"):
    if principal.role != Role.THERAPIST:
        raise forbidden()
    check_staff_mfa(principal)
    require_verified_therapist(principal, db)
    a = any_assignment_for_therapist(db, principal.id, client_id)
    client = db.get(User, client_id)
    profile = db.get(ClientProfile, client_id)
    sections: list[Section] = []

    sessions = list(
        db.scalars(
            select(TherapySession)
            .where(
                TherapySession.therapist_id == principal.id,
                TherapySession.client_id == client_id,
            )
            .order_by(TherapySession.session_at)
        )
    )
    session_rows = []
    for s in sessions:
        note = db.scalar(
            select(SessionNote).where(SessionNote.session_id == s.id, SessionNote.status == NoteStatus.APPROVED)
        )
        parts = []
        if note:
            for label, value in (
                ("Notes", note.notes),
                ("Key points", note.key_points),
                ("Follow-ups", note.follow_ups),
                ("Goals", note.goals),
            ):
                if value:
                    parts.append(f"{label}:\n{value}")
        session_rows.append(Row(s.session_at, s.status, "Session", "\n\n".join(parts) or "No approved notes."))
    sections.append(Section("Sessions and approved clinical notes", session_rows))

    if a.status == AssignmentStatus.ACTIVE:
        journals = db.scalars(
            select(JournalEntry)
            .where(
                JournalEntry.client_id == client_id,
                JournalEntry.is_shared,
                JournalEntry.is_draft.is_(False),
            )
            .order_by(JournalEntry.created_at)
        )
        sections.append(
            Section(
                "Entries shared by the client",
                [Row(e.created_at, e.kind, e.title or "", e.body, "shared") for e in journals],
            )
        )
        moods = db.scalars(
            select(MoodCheckIn)
            .where(MoodCheckIn.client_id == client_id, MoodCheckIn.is_shared)
            .order_by(MoodCheckIn.created_at)
        )
        sections.append(
            Section(
                "Mood check-ins shared by the client",
                [
                    Row(
                        m.created_at,
                        "mood",
                        m.mood,
                        "; ".join(filter(None, [", ".join(m.emotions or []), m.context])),
                        "shared",
                    )
                    for m in moods
                ],
            )
        )
        insights = db.scalars(
            select(AIInsight)
            .where(
                AIInsight.therapist_id == principal.id,
                AIInsight.assignment_id == a.id,
                AIInsight.kind == InsightKind.PRE_SESSION_SUMMARY,
                AIInsight.status == InsightStatus.REVIEWED,
            )
            .order_by(AIInsight.created_at)
        )
        sections.append(
            Section(
                "Reviewed AI summaries",
                [
                    Row(
                        i.created_at,
                        "AI-generated",
                        "Pre-session summary",
                        "\n".join(
                            f"{k.replace('_', ' ').capitalize()}: {v if isinstance(v, str) else '; '.join(v)}"
                            for k, v in json.loads(i.content).items()
                        ),
                    )
                    for i in insights
                ],
                note=AI_LABEL,
            )
        )
    else:
        sections.append(
            Section(
                "Shared records",
                [],
                note="This connection has ended. Client-shared records are "
                "no longer available; only your own clinical records are included.",
            )
        )

    name = (profile.preferred_name if profile and profile.preferred_name else None) or client.full_name
    doc = ExportDoc(
        title="Client record export",
        subtitle=f"Client: {name} · Therapist: {principal.user.full_name}",
        generated_at=utcnow(),
        sections=sections,
        footer="Confidential clinical information — handle according to your retention obligations",
    )
    audit(
        db,
        "export.therapist_client",
        actor=principal,
        resource_type="client",
        resource_id=client_id,
        subject_user_id=client_id,
        request=request,
        format=format,
    )
    db.commit()
    return _send(doc, format, f"client-export-{utcnow():%Y%m%d}")
