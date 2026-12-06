"""Therapist portal. Every client-data route resolves access through
``app.services.access`` (assignment-based, 404 on mismatch) and only ever
reads items with ``is_shared = true``."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select

from app.ai import therapist_ai
from app.api.deps import DB, TherapistPrincipal, VerifiedTherapist
from app.core.errors import bad_request, forbidden, not_found
from app.core.security import utcnow
from app.models import (
    AIInsight,
    ClientAssignment,
    ClientProfile,
    JournalEntry,
    MoodCheckIn,
    SessionNote,
    SharedItemReview,
    TherapistProfile,
    TherapySession,
    User,
)
from app.models.enums import (
    AssignmentStatus,
    InsightKind,
    InsightStatus,
    NoteStatus,
    NotificationKind,
    Role,
    SessionStatus,
    VerificationStatus,
)
from app.schemas.common import ORM, TherapistProfileOut
from app.services.access import active_assignment_for_therapist, any_assignment_for_therapist, is_minor
from app.services.audit import audit
from app.services.notifications import notify

router = APIRouter(prefix="/therapist", tags=["therapist"])


# ------------------------------------------------------------------ profile


class ProfileIn(BaseModel):
    professional_title: str | None = Field(default=None, max_length=120)
    qualifications: str | None = Field(default=None, max_length=5000)
    registration_body: str | None = Field(default=None, max_length=200)
    registration_number: str | None = Field(default=None, max_length=100)
    years_experience: int | None = Field(default=None, ge=0, le=70)
    specialisations: list[str] | None = Field(default=None, max_length=20)
    languages: list[str] | None = Field(default=None, max_length=20)
    bio: str | None = Field(default=None, max_length=3000)


_CREDENTIAL_FIELDS = {"professional_title", "qualifications", "registration_body", "registration_number"}


@router.get("/profile", response_model=TherapistProfileOut)
def get_profile(principal: TherapistPrincipal, db: DB):
    return db.get(TherapistProfile, principal.id)


@router.put("/profile", response_model=TherapistProfileOut)
def update_profile(body: ProfileIn, principal: TherapistPrincipal, request: Request, db: DB):
    profile = db.get(TherapistProfile, principal.id)
    data = body.model_dump(exclude_unset=True)
    locked = profile.verification_status in (VerificationStatus.PENDING, VerificationStatus.APPROVED)
    changed_credentials = {k for k in _CREDENTIAL_FIELDS & data.keys() if (data[k] or None) != getattr(profile, k)}
    if locked and changed_credentials:
        raise bad_request(
            "Professional credentials can't be changed while verification is pending or approved. "
            "Contact support to update them.",
            code="credentials_locked",
        )
    for key, value in data.items():
        if isinstance(value, list):
            value = [" ".join(str(v).split())[:60] for v in value if str(v).strip()]
        elif isinstance(value, str):
            value = value.strip() or None
        setattr(profile, key, value)
    audit(db, "therapist.profile_updated", actor=principal, request=request, fields=sorted(data))
    db.commit()
    return profile


@router.post("/profile/submit", response_model=TherapistProfileOut)
def submit_for_verification(principal: TherapistPrincipal, request: Request, db: DB):
    profile = db.get(TherapistProfile, principal.id)
    if profile.verification_status not in (VerificationStatus.DRAFT, VerificationStatus.REJECTED):
        raise bad_request("Your profile has already been submitted.")
    if principal.user.email_verified_at is None:
        raise forbidden("Please confirm your email address first.", code="contact_unverified")
    missing = [
        f
        for f in ("professional_title", "qualifications", "registration_body", "registration_number")
        if not getattr(profile, f)
    ]
    if missing:
        raise bad_request(
            "Please complete your professional details before submitting.", code="profile_incomplete", missing=missing
        )
    profile.verification_status = VerificationStatus.PENDING
    profile.submitted_at = utcnow()
    for admin_id in db.scalars(select(User.id).where(User.role == Role.PLATFORM_ADMIN, User.is_active)):
        notify(db, admin_id, NotificationKind.VERIFICATION, "verification_submitted", "/admin/verifications")
    audit(db, "therapist.verification_submitted", actor=principal, request=request)
    db.commit()
    return profile


# ------------------------------------------------------------------ dashboard


class SharedUpdate(BaseModel):
    client_id: uuid.UUID
    client_name: str
    resource_type: str
    resource_id: uuid.UUID
    label: str
    shared_at: datetime | None
    reviewed: bool


class UpcomingSession(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID | None
    client_name: str
    session_at: datetime


class Dashboard(BaseModel):
    active_clients: int
    pending_requests: int
    disconnect_requests: int
    unreviewed_shared_items: int
    new_insights: int
    draft_notes: int
    recent_shared: list[SharedUpdate]
    upcoming_sessions: list[UpcomingSession]


def _active_client_ids(db, therapist_id) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(ClientAssignment.client_id).where(
                ClientAssignment.therapist_id == therapist_id,
                ClientAssignment.status == AssignmentStatus.ACTIVE,
            )
        )
    )


def _shared_updates(db, therapist_id, client_ids, limit=20) -> list[SharedUpdate]:
    if not client_ids:
        return []
    names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(client_ids))).all())
    reviewed = set(
        db.execute(
            select(SharedItemReview.resource_type, SharedItemReview.resource_id).where(
                SharedItemReview.therapist_id == therapist_id
            )
        ).all()
    )
    out: list[SharedUpdate] = []
    for e in db.scalars(
        select(JournalEntry)
        .where(JournalEntry.client_id.in_(client_ids), JournalEntry.is_shared, JournalEntry.is_draft.is_(False))
        .order_by(JournalEntry.shared_at.desc())
        .limit(limit)
    ):
        out.append(
            SharedUpdate(
                client_id=e.client_id,
                client_name=names.get(e.client_id, ""),
                resource_type="journal_entry",
                resource_id=e.id,
                label=e.title or e.kind.replace("_", " ").capitalize(),
                shared_at=e.shared_at,
                reviewed=("journal_entry", e.id) in reviewed,
            )
        )
    for m in db.scalars(
        select(MoodCheckIn)
        .where(MoodCheckIn.client_id.in_(client_ids), MoodCheckIn.is_shared)
        .order_by(MoodCheckIn.shared_at.desc())
        .limit(limit)
    ):
        out.append(
            SharedUpdate(
                client_id=m.client_id,
                client_name=names.get(m.client_id, ""),
                resource_type="mood_checkin",
                resource_id=m.id,
                label=f"Mood check-in: {m.mood}",
                shared_at=m.shared_at,
                reviewed=("mood_checkin", m.id) in reviewed,
            )
        )
    out.sort(key=lambda u: u.shared_at or datetime.min.replace(tzinfo=UTC), reverse=True)
    return out[:limit]


@router.get("/dashboard", response_model=Dashboard)
def dashboard(principal: VerifiedTherapist, db: DB):
    tid = principal.id
    client_ids = _active_client_ids(db, tid)

    def count(stmt):
        return db.scalar(stmt) or 0

    pending = count(
        select(func.count())
        .select_from(ClientAssignment)
        .where(
            ClientAssignment.therapist_id == tid,
            ClientAssignment.status == AssignmentStatus.PENDING,
            ClientAssignment.initiated_by == "client",
        )
    )
    disconnects = count(
        select(func.count())
        .select_from(ClientAssignment)
        .where(ClientAssignment.therapist_id == tid, ClientAssignment.status == AssignmentStatus.DISCONNECT_REQUESTED)
    )
    unreviewed = 0
    if client_ids:
        for model, rtype in ((JournalEntry, "journal_entry"), (MoodCheckIn, "mood_checkin")):
            conds = [model.client_id.in_(client_ids), model.is_shared]
            if model is JournalEntry:
                conds.append(JournalEntry.is_draft.is_(False))
            unreviewed += count(
                select(func.count())
                .select_from(model)
                .outerjoin(
                    SharedItemReview,
                    and_(
                        SharedItemReview.therapist_id == tid,
                        SharedItemReview.resource_type == rtype,
                        SharedItemReview.resource_id == model.id,
                    ),
                )
                .where(*conds, SharedItemReview.id.is_(None))
            )
    new_insights = count(
        select(func.count())
        .select_from(AIInsight)
        .where(
            AIInsight.therapist_id == tid,
            AIInsight.status == InsightStatus.NEW,
            AIInsight.kind == InsightKind.PRE_SESSION_SUMMARY,
        )
    )
    drafts = count(
        select(func.count())
        .select_from(SessionNote)
        .where(SessionNote.therapist_id == tid, SessionNote.status == NoteStatus.DRAFT)
    )
    now = utcnow()
    upcoming = []
    for s, name in db.execute(
        select(TherapySession, User.full_name)
        .join(User, User.id == TherapySession.client_id, isouter=True)
        .where(
            TherapySession.therapist_id == tid,
            TherapySession.status == SessionStatus.UPCOMING,
            TherapySession.session_at >= now - timedelta(hours=2),
            TherapySession.session_at <= now + timedelta(days=14),
        )
        .order_by(TherapySession.session_at)
        .limit(20)
    ):
        upcoming.append(
            UpcomingSession(id=s.id, client_id=s.client_id, client_name=name or "", session_at=s.session_at)
        )
    return Dashboard(
        active_clients=len(client_ids),
        pending_requests=pending,
        disconnect_requests=disconnects,
        unreviewed_shared_items=unreviewed,
        new_insights=new_insights,
        draft_notes=drafts,
        recent_shared=_shared_updates(db, tid, client_ids, 15),
        upcoming_sessions=upcoming,
    )


# ------------------------------------------------------------------ clients


class ClientListItem(BaseModel):
    client_id: uuid.UUID
    full_name: str
    preferred_name: str | None
    is_minor: bool
    status: str
    connected_since: datetime | None
    last_shared_at: datetime | None
    next_session_at: datetime | None


@router.get("/clients", response_model=list[ClientListItem])
def list_clients(
    principal: VerifiedTherapist,
    db: DB,
    q: str | None = Query(default=None, max_length=100),
    scope: Literal["current", "past", "all"] = "current",
):
    statuses = {
        "current": [AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED],
        "past": [AssignmentStatus.ENDED],
        "all": [AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED, AssignmentStatus.ENDED],
    }[scope]
    stmt = (
        select(ClientAssignment, User, ClientProfile)
        .join(User, User.id == ClientAssignment.client_id)
        .join(ClientProfile, ClientProfile.user_id == User.id, isouter=True)
        .where(ClientAssignment.therapist_id == principal.id, ClientAssignment.status.in_(statuses))
    )
    if q:
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(
            or_(func.lower(User.full_name).like(like), func.lower(ClientProfile.preferred_name).like(like))
        )
    rows = db.execute(stmt.order_by(User.full_name)).all()
    out, seen = [], set()
    now = utcnow()
    for a, u, p in rows:
        if u.id in seen:
            continue
        seen.add(u.id)
        active = a.status == AssignmentStatus.ACTIVE
        last_shared = None
        if active:
            last_shared = max(
                filter(
                    None,
                    [
                        db.scalar(
                            select(func.max(JournalEntry.shared_at)).where(
                                JournalEntry.client_id == u.id, JournalEntry.is_shared
                            )
                        ),
                        db.scalar(
                            select(func.max(MoodCheckIn.shared_at)).where(
                                MoodCheckIn.client_id == u.id, MoodCheckIn.is_shared
                            )
                        ),
                    ],
                ),
                default=None,
            )
        next_session = db.scalar(
            select(func.min(TherapySession.session_at)).where(
                TherapySession.assignment_id == a.id,
                TherapySession.status == SessionStatus.UPCOMING,
                TherapySession.session_at >= now,
            )
        )
        out.append(
            ClientListItem(
                client_id=u.id,
                full_name=u.full_name,
                preferred_name=p.preferred_name if p else None,
                is_minor=is_minor(p),
                status=a.status,
                connected_since=a.activated_at,
                last_shared_at=last_shared,
                next_session_at=next_session,
            )
        )
    return out


class ClientDetail(BaseModel):
    client_id: uuid.UUID
    full_name: str
    preferred_name: str | None
    is_minor: bool
    language: str
    connection_id: uuid.UUID
    status: str
    connected_since: datetime | None
    disconnect_requested_at: datetime | None
    shared_journal_count: int
    shared_mood_count: int
    can_view_shared: bool


@router.get("/clients/{client_id}", response_model=ClientDetail)
def client_detail(client_id: uuid.UUID, principal: VerifiedTherapist, request: Request, db: DB):
    a = any_assignment_for_therapist(db, principal.id, client_id)
    u = db.get(User, client_id)
    p = db.get(ClientProfile, client_id)
    active = a.status == AssignmentStatus.ACTIVE
    jcount = mcount = 0
    if active:
        jcount = (
            db.scalar(
                select(func.count())
                .select_from(JournalEntry)
                .where(JournalEntry.client_id == client_id, JournalEntry.is_shared, JournalEntry.is_draft.is_(False))
            )
            or 0
        )
        mcount = (
            db.scalar(
                select(func.count())
                .select_from(MoodCheckIn)
                .where(MoodCheckIn.client_id == client_id, MoodCheckIn.is_shared)
            )
            or 0
        )
    audit(
        db,
        "clinical.view_client",
        actor=principal,
        resource_type="client",
        resource_id=client_id,
        subject_user_id=client_id,
        request=request,
    )
    db.commit()
    return ClientDetail(
        client_id=u.id,
        full_name=u.full_name,
        preferred_name=p.preferred_name if p else None,
        is_minor=is_minor(p),
        language=u.language,
        connection_id=a.id,
        status=a.status,
        connected_since=a.activated_at,
        disconnect_requested_at=a.disconnect_requested_at,
        shared_journal_count=jcount,
        shared_mood_count=mcount,
        can_view_shared=active,
    )


class SharedJournalOut(ORM):
    id: uuid.UUID
    kind: str
    title: str | None
    body: str
    created_at: datetime
    shared_at: datetime | None
    reviewed: bool = False


class SharedMoodOut(ORM):
    id: uuid.UUID
    mood: str
    emotions: list[str]
    intensity: int | None
    context: str | None
    created_at: datetime
    shared_at: datetime | None
    reviewed: bool = False


def _reviewed_ids(db, therapist_id, rtype) -> set:
    return set(
        db.scalars(
            select(SharedItemReview.resource_id).where(
                SharedItemReview.therapist_id == therapist_id, SharedItemReview.resource_type == rtype
            )
        )
    )


@router.get("/clients/{client_id}/journals", response_model=list[SharedJournalOut])
def client_shared_journals(
    client_id: uuid.UUID,
    principal: VerifiedTherapist,
    request: Request,
    db: DB,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    active_assignment_for_therapist(db, principal.id, client_id)
    rows = list(
        db.scalars(
            select(JournalEntry)
            .where(JournalEntry.client_id == client_id, JournalEntry.is_shared, JournalEntry.is_draft.is_(False))
            .order_by(JournalEntry.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    reviewed = _reviewed_ids(db, principal.id, "journal_entry")
    audit(
        db,
        "clinical.view_shared_journals",
        actor=principal,
        resource_type="client",
        resource_id=client_id,
        subject_user_id=client_id,
        request=request,
        count=len(rows),
    )
    db.commit()
    out = []
    for e in rows:
        item = SharedJournalOut.model_validate(e)
        item.reviewed = e.id in reviewed
        out.append(item)
    return out


@router.get("/clients/{client_id}/moods", response_model=list[SharedMoodOut])
def client_shared_moods(
    client_id: uuid.UUID, principal: VerifiedTherapist, request: Request, db: DB, limit: int = Query(200, ge=1, le=500)
):
    active_assignment_for_therapist(db, principal.id, client_id)
    rows = list(
        db.scalars(
            select(MoodCheckIn)
            .where(MoodCheckIn.client_id == client_id, MoodCheckIn.is_shared)
            .order_by(MoodCheckIn.created_at.desc())
            .limit(limit)
        )
    )
    reviewed = _reviewed_ids(db, principal.id, "mood_checkin")
    audit(
        db,
        "clinical.view_shared_moods",
        actor=principal,
        resource_type="client",
        resource_id=client_id,
        subject_user_id=client_id,
        request=request,
        count=len(rows),
    )
    db.commit()
    out = []
    for m in rows:
        item = SharedMoodOut.model_validate(m)
        item.reviewed = m.id in reviewed
        out.append(item)
    return out


class ReviewIn(BaseModel):
    resource_type: Literal["journal_entry", "mood_checkin"]
    resource_id: uuid.UUID


@router.post("/clients/{client_id}/reviewed", status_code=204)
def mark_reviewed(client_id: uuid.UUID, body: ReviewIn, principal: VerifiedTherapist, db: DB):
    active_assignment_for_therapist(db, principal.id, client_id)
    model = JournalEntry if body.resource_type == "journal_entry" else MoodCheckIn
    item = db.get(model, body.resource_id)
    if item is None or item.client_id != client_id or not item.is_shared:
        raise not_found()
    exists = db.scalar(
        select(SharedItemReview.id).where(
            SharedItemReview.therapist_id == principal.id,
            SharedItemReview.resource_type == body.resource_type,
            SharedItemReview.resource_id == body.resource_id,
        )
    )
    if not exists:
        db.add(
            SharedItemReview(
                therapist_id=principal.id,
                resource_type=body.resource_type,
                resource_id=body.resource_id,
                reviewed_at=utcnow(),
            )
        )
        db.commit()


# ------------------------------------------------------------------ sessions & notes


class SessionIn(BaseModel):
    session_at: datetime
    duration_minutes: int | None = Field(default=None, ge=5, le=600)
    status: SessionStatus = SessionStatus.UPCOMING


class SessionUpdate(BaseModel):
    session_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=600)
    status: SessionStatus | None = None


class NoteOut(ORM):
    notes: str | None
    key_points: str | None
    follow_ups: str | None
    goals: str | None
    status: str
    ai_assisted: bool
    approved_at: datetime | None
    updated_at: datetime


class SessionOut(ORM):
    id: uuid.UUID
    client_id: uuid.UUID | None
    session_at: datetime
    duration_minutes: int | None
    status: str
    note: NoteOut | None = None


def _session_out(db, s: TherapySession) -> SessionOut:
    out = SessionOut.model_validate(s)
    note = db.scalar(select(SessionNote).where(SessionNote.session_id == s.id))
    out.note = NoteOut.model_validate(note) if note else None
    return out


@router.get("/clients/{client_id}/sessions", response_model=list[SessionOut])
def list_sessions(client_id: uuid.UUID, principal: VerifiedTherapist, request: Request, db: DB):
    any_assignment_for_therapist(db, principal.id, client_id)
    rows = db.scalars(
        select(TherapySession)
        .where(
            TherapySession.therapist_id == principal.id,
            TherapySession.client_id == client_id,
        )
        .order_by(TherapySession.session_at.desc())
    )
    out = [_session_out(db, s) for s in rows]
    audit(
        db,
        "clinical.view_sessions",
        actor=principal,
        resource_type="client",
        resource_id=client_id,
        subject_user_id=client_id,
        request=request,
    )
    db.commit()
    return out


@router.post("/clients/{client_id}/sessions", response_model=SessionOut, status_code=201)
def create_session(client_id: uuid.UUID, body: SessionIn, principal: VerifiedTherapist, db: DB):
    a = active_assignment_for_therapist(db, principal.id, client_id)
    s = TherapySession(
        assignment_id=a.id,
        therapist_id=principal.id,
        client_id=client_id,
        session_at=body.session_at,
        duration_minutes=body.duration_minutes,
        status=body.status,
    )
    db.add(s)
    db.commit()
    return _session_out(db, s)


def _own_session(db, principal, session_id) -> TherapySession:
    s = db.get(TherapySession, session_id)
    if s is None or s.therapist_id != principal.id:
        raise not_found("Session")
    return s


def _require_active_for(db, principal, s: TherapySession) -> None:
    a = db.get(ClientAssignment, s.assignment_id)
    if a is None or a.status != AssignmentStatus.ACTIVE:
        raise forbidden("This connection has ended; its records are read-only.", code="read_only")


@router.patch("/sessions/{session_id}", response_model=SessionOut)
def update_session(session_id: uuid.UUID, body: SessionUpdate, principal: VerifiedTherapist, db: DB):
    s = _own_session(db, principal, session_id)
    _require_active_for(db, principal, s)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(s, k, v)
    db.commit()
    return _session_out(db, s)


class NoteIn(BaseModel):
    notes: str | None = Field(default=None, max_length=50_000)
    key_points: str | None = Field(default=None, max_length=20_000)
    follow_ups: str | None = Field(default=None, max_length=20_000)
    goals: str | None = Field(default=None, max_length=20_000)
    approve: bool = False
    from_insight_id: uuid.UUID | None = None


@router.put("/sessions/{session_id}/note", response_model=SessionOut)
def save_note(session_id: uuid.UUID, body: NoteIn, principal: VerifiedTherapist, request: Request, db: DB):
    s = _own_session(db, principal, session_id)
    _require_active_for(db, principal, s)
    note = db.scalar(select(SessionNote).where(SessionNote.session_id == s.id))
    if note is None:
        note = SessionNote(session_id=s.id, therapist_id=principal.id)
        db.add(note)
    note.notes = body.notes
    note.key_points = body.key_points
    note.follow_ups = body.follow_ups
    note.goals = body.goals
    if body.from_insight_id:
        insight = db.get(AIInsight, body.from_insight_id)
        if insight is None or insight.therapist_id != principal.id or insight.session_id != s.id:
            raise not_found("Insight")
        insight.status = InsightStatus.ACCEPTED
        note.ai_assisted = True
    if body.approve:
        note.status = NoteStatus.APPROVED
        note.approved_at = utcnow()
    else:
        # Any edit to an approved note returns it to draft until re-approved.
        note.status = NoteStatus.DRAFT
        note.approved_at = None
    if s.status == SessionStatus.UPCOMING and s.session_at <= utcnow():
        s.status = SessionStatus.COMPLETED
    audit(
        db,
        "clinical.note_saved",
        actor=principal,
        resource_type="session_note",
        resource_id=s.id,
        subject_user_id=s.client_id,
        request=request,
        approved=body.approve,
        ai_assisted=note.ai_assisted,
    )
    db.commit()
    return _session_out(db, s)


class OrganiseIn(BaseModel):
    raw_notes: str = Field(min_length=1, max_length=20_000)


class InsightOut(ORM):
    id: uuid.UUID
    kind: str
    status: str
    content: dict
    model: str
    session_id: uuid.UUID | None
    period_start: datetime | None
    period_end: datetime | None
    created_at: datetime
    label: str = therapist_ai.AI_LABEL
    source_count: int = 0


def _insight_out(i: AIInsight) -> InsightOut:
    return InsightOut(
        id=i.id,
        kind=i.kind,
        status=i.status,
        content=json.loads(i.content),
        model=i.model,
        session_id=i.session_id,
        period_start=i.period_start,
        period_end=i.period_end,
        created_at=i.created_at,
        source_count=len(i.source_refs or []),
    )


@router.post("/sessions/{session_id}/note/organise", response_model=InsightOut, status_code=201)
def organise_note(session_id: uuid.UUID, body: OrganiseIn, principal: VerifiedTherapist, request: Request, db: DB):
    """AI-assisted organisation of the therapist's own notes. The result is a
    proposal only; it becomes a record when the therapist saves and approves it."""
    s = _own_session(db, principal, session_id)
    _require_active_for(db, principal, s)
    content, model = therapist_ai.organise_notes(body.raw_notes)
    insight = AIInsight(
        therapist_id=principal.id,
        client_id=s.client_id,
        assignment_id=s.assignment_id,
        session_id=s.id,
        kind=InsightKind.NOTE_ORGANISATION,
        content=json.dumps(content, ensure_ascii=False),
        source_refs=[{"type": "therapist_raw_notes"}],
        model=model,
    )
    db.add(insight)
    audit(
        db,
        "ai.note_organised",
        actor=principal,
        resource_type="therapy_session",
        resource_id=s.id,
        subject_user_id=s.client_id,
        request=request,
        model=model,
    )
    db.commit()
    return _insight_out(insight)


# ------------------------------------------------------------------ AI insights


class SummaryIn(BaseModel):
    session_id: uuid.UUID | None = None
    since: datetime | None = None


@router.post("/clients/{client_id}/insights/pre-session", response_model=InsightOut, status_code=201)
def generate_summary(client_id: uuid.UUID, body: SummaryIn, principal: VerifiedTherapist, request: Request, db: DB):
    a = active_assignment_for_therapist(db, principal.id, client_id)
    if body.session_id:
        s = _own_session(db, principal, body.session_id)
        if s.client_id != client_id:
            raise not_found("Session")
    now = utcnow()
    last_done = db.scalar(
        select(TherapySession)
        .where(
            TherapySession.assignment_id == a.id,
            TherapySession.status == SessionStatus.COMPLETED,
            TherapySession.session_at <= now,
        )
        .order_by(TherapySession.session_at.desc())
    )
    since = body.since or (last_done.session_at if last_done else now - timedelta(days=30))
    journals = list(
        db.scalars(
            select(JournalEntry)
            .where(
                JournalEntry.client_id == client_id,
                JournalEntry.is_shared,
                JournalEntry.is_draft.is_(False),
                JournalEntry.created_at >= since,
            )
            .order_by(JournalEntry.created_at)
        )
    )
    moods = list(
        db.scalars(
            select(MoodCheckIn)
            .where(
                MoodCheckIn.client_id == client_id,
                MoodCheckIn.is_shared,
                MoodCheckIn.created_at >= since,
            )
            .order_by(MoodCheckIn.created_at)
        )
    )
    followups: list[str] = []
    if last_done:
        note = db.scalar(
            select(SessionNote).where(SessionNote.session_id == last_done.id, SessionNote.status == NoteStatus.APPROVED)
        )
        if note and note.follow_ups:
            followups = [ln.strip("-• ").strip() for ln in note.follow_ups.splitlines() if ln.strip()]
    content, model = therapist_ai.pre_session_summary(
        [therapist_ai.to_shared_journal(j) for j in journals],
        [therapist_ai.to_shared_mood(m) for m in moods],
        followups,
    )
    insight = AIInsight(
        therapist_id=principal.id,
        client_id=client_id,
        assignment_id=a.id,
        session_id=body.session_id,
        kind=InsightKind.PRE_SESSION_SUMMARY,
        content=json.dumps(content, ensure_ascii=False),
        source_refs=[{"type": "journal_entry", "id": str(j.id)} for j in journals]
        + [{"type": "mood_checkin", "id": str(m.id)} for m in moods],
        model=model,
        period_start=since,
        period_end=now,
    )
    db.add(insight)
    audit(
        db,
        "ai.summary_generated",
        actor=principal,
        resource_type="client",
        resource_id=client_id,
        subject_user_id=client_id,
        request=request,
        model=model,
        sources=len(journals) + len(moods),
    )
    db.commit()
    return _insight_out(insight)


@router.get("/clients/{client_id}/insights", response_model=list[InsightOut])
def list_insights(client_id: uuid.UUID, principal: VerifiedTherapist, db: DB):
    a = active_assignment_for_therapist(db, principal.id, client_id)
    rows = db.scalars(
        select(AIInsight)
        .where(
            AIInsight.therapist_id == principal.id,
            AIInsight.assignment_id == a.id,
            AIInsight.kind == InsightKind.PRE_SESSION_SUMMARY,
            AIInsight.status != InsightStatus.DISMISSED,
        )
        .order_by(AIInsight.created_at.desc())
        .limit(20)
    )
    return [_insight_out(i) for i in rows]


class InsightStatusIn(BaseModel):
    status: Literal["reviewed", "dismissed"]


@router.patch("/insights/{insight_id}", response_model=InsightOut)
def update_insight(insight_id: uuid.UUID, body: InsightStatusIn, principal: VerifiedTherapist, db: DB):
    i = db.get(AIInsight, insight_id)
    if i is None or i.therapist_id != principal.id:
        raise not_found("Insight")
    active_assignment_for_therapist(db, principal.id, i.client_id)
    i.status = body.status
    db.commit()
    return _insight_out(i)
