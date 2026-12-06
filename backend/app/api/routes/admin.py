"""Platform administration: verification, safety review, support, audit and
aggregate metrics. There is no route here that returns journal text, AI
conversations or clinical notes."""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from app.api.deps import DB, PlatformAdminPrincipal
from app.core.errors import bad_request, not_found
from app.core.security import utcnow
from app.models import (
    AIMessage,
    AuditLog,
    ClientAssignment,
    JournalEntry,
    MoodCheckIn,
    SafetyEvent,
    SharedItemReview,
    SupportRequest,
    TherapistProfile,
    User,
    VoiceRecording,
)
from app.models.enums import (
    AssignmentStatus,
    NotificationKind,
    Role,
    SafetyStatus,
    SupportStatus,
    VerificationStatus,
    VoiceStatus,
)
from app.schemas.common import TherapistProfileOut
from app.services.audit import audit
from app.services.auth import revoke_all_sessions
from app.services.notifications import notify

router = APIRouter(prefix="/admin", tags=["admin"])


class VerificationItem(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str | None
    email_verified: bool
    profile: TherapistProfileOut


@router.get("/verifications", response_model=list[VerificationItem])
def verifications(principal: PlatformAdminPrincipal, db: DB, status: VerificationStatus = VerificationStatus.PENDING):
    rows = db.execute(
        select(TherapistProfile, User)
        .join(User, User.id == TherapistProfile.user_id)
        .where(TherapistProfile.verification_status == status, User.deleted_at.is_(None))
        .order_by(TherapistProfile.submitted_at)
    )
    return [
        VerificationItem(
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            email_verified=u.email_verified,
            profile=TherapistProfileOut.model_validate(p),
        )
        for p, u in rows
    ]


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject", "suspend"]
    notes: str | None = Field(default=None, max_length=2000)


@router.post("/verifications/{therapist_id}", response_model=VerificationItem)
def decide(therapist_id: uuid.UUID, body: DecisionIn, principal: PlatformAdminPrincipal, request: Request, db: DB):
    profile = db.get(TherapistProfile, therapist_id)
    user = db.get(User, therapist_id)
    if profile is None or user is None:
        raise not_found("Therapist")
    allowed = {
        "approve": {VerificationStatus.PENDING, VerificationStatus.SUSPENDED},
        "reject": {VerificationStatus.PENDING},
        "suspend": {VerificationStatus.APPROVED},
    }[body.decision]
    if profile.verification_status not in allowed:
        raise bad_request(f"Can't {body.decision} a profile that is {profile.verification_status}.")
    if body.decision == "reject" and not (body.notes or "").strip():
        raise bad_request("Please explain what needs to change.")
    profile.verification_status = {
        "approve": VerificationStatus.APPROVED,
        "reject": VerificationStatus.REJECTED,
        "suspend": VerificationStatus.SUSPENDED,
    }[body.decision]
    profile.reviewed_at = utcnow()
    profile.reviewed_by = principal.id
    profile.review_notes = (body.notes or "").strip() or None
    key = "verification_approved" if body.decision == "approve" else "verification_rejected"
    notify(db, therapist_id, NotificationKind.VERIFICATION, key, "/therapist/profile")
    audit(
        db,
        f"admin.verification_{body.decision}",
        actor=principal,
        resource_type="therapist",
        resource_id=therapist_id,
        subject_user_id=therapist_id,
        request=request,
    )
    db.commit()
    return VerificationItem(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        email_verified=user.email_verified,
        profile=TherapistProfileOut.model_validate(profile),
    )


# ------------------------------------------------------------------ safety


class SafetyEventOut(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    client_email: str | None
    client_phone: str | None
    client_is_minor: bool
    signal: str
    source: str
    status: str
    therapist_notified: bool
    created_at: datetime
    handled_at: datetime | None


@router.get("/safety-events", response_model=list[SafetyEventOut])
def safety_events(
    principal: PlatformAdminPrincipal, request: Request, db: DB, status: SafetyStatus | None = SafetyStatus.OPEN
):
    stmt = select(SafetyEvent, User).join(User, User.id == SafetyEvent.client_id)
    if status:
        stmt = stmt.where(SafetyEvent.status == status)
    rows = db.execute(stmt.order_by(SafetyEvent.created_at.desc()).limit(200)).all()
    audit(db, "admin.safety_events_viewed", actor=principal, request=request, count=len(rows))
    db.commit()
    return [
        SafetyEventOut(
            id=e.id,
            client_id=u.id,
            client_name=u.full_name,
            client_email=u.email,
            client_phone=u.phone,
            client_is_minor=e.client_is_minor,
            signal=e.signal,
            source=e.source,
            status=e.status,
            therapist_notified=e.therapist_notified,
            created_at=e.created_at,
            handled_at=e.handled_at,
        )
        for e, u in rows
    ]


class SafetyUpdate(BaseModel):
    status: Literal["acknowledged", "resolved"]
    note: str | None = Field(default=None, max_length=2000)


@router.patch("/safety-events/{event_id}", status_code=204)
def update_safety_event(
    event_id: uuid.UUID, body: SafetyUpdate, principal: PlatformAdminPrincipal, request: Request, db: DB
):
    e = db.get(SafetyEvent, event_id)
    if e is None:
        raise not_found("Safety event")
    e.status = body.status
    e.handled_by = principal.id
    e.handled_at = utcnow()
    if body.note:
        e.resolution_note = body.note
    audit(
        db,
        "admin.safety_event_updated",
        actor=principal,
        resource_type="safety_event",
        resource_id=e.id,
        subject_user_id=e.client_id,
        request=request,
        status=body.status,
    )
    db.commit()


# ------------------------------------------------------------------ support


class SupportOut(BaseModel):
    id: uuid.UUID
    requester_role: str
    contact_email: str | None
    category: str
    subject: str
    message: str
    status: str
    queue: str
    staff_response: str | None
    created_at: datetime


@router.get("/support", response_model=list[SupportOut])
def support_queue(
    principal: PlatformAdminPrincipal,
    db: DB,
    queue: Literal["clients", "therapists", "administrators", "public"] | None = None,
    status: SupportStatus | None = None,
):
    stmt = select(SupportRequest)
    if queue:
        stmt = stmt.where(SupportRequest.queue == queue)
    if status:
        stmt = stmt.where(SupportRequest.status == status)
    rows = db.scalars(stmt.order_by(SupportRequest.created_at.desc()).limit(300))
    return [SupportOut.model_validate(r, from_attributes=True) for r in rows]


class SupportUpdate(BaseModel):
    status: SupportStatus
    staff_response: str | None = Field(default=None, max_length=5000)


@router.patch("/support/{request_id}", response_model=SupportOut)
def update_support(request_id: uuid.UUID, body: SupportUpdate, principal: PlatformAdminPrincipal, db: DB):
    r = db.get(SupportRequest, request_id)
    if r is None:
        raise not_found("Support request")
    r.status = body.status
    if body.staff_response is not None:
        r.staff_response = body.staff_response.strip() or None
    if r.user_id:
        notify(db, r.user_id, NotificationKind.SUPPORT, "support_update", "/support")
    db.commit()
    return SupportOut.model_validate(r, from_attributes=True)


# ------------------------------------------------------------------ users & audit


class UserRow(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str | None
    phone: str | None
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


@router.get("/users", response_model=list[UserRow])
def users(
    principal: PlatformAdminPrincipal, db: DB, q: str | None = Query(None, max_length=100), role: Role | None = None
):
    stmt = select(User).where(User.deleted_at.is_(None))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(
            or_(func.lower(User.full_name).like(like), func.lower(User.email).like(like), User.phone.like(like))
        )
    if role:
        stmt = stmt.where(User.role == role)
    return [
        UserRow.model_validate(u, from_attributes=True)
        for u in db.scalars(stmt.order_by(User.created_at.desc()).limit(200))
    ]


class ActiveIn(BaseModel):
    is_active: bool


@router.patch("/users/{user_id}", response_model=UserRow)
def set_active(user_id: uuid.UUID, body: ActiveIn, principal: PlatformAdminPrincipal, request: Request, db: DB):
    u = db.get(User, user_id)
    if u is None or u.deleted_at is not None:
        raise not_found("User")
    if u.id == principal.id:
        raise bad_request("You can't deactivate your own account.")
    u.is_active = body.is_active
    if not body.is_active:
        revoke_all_sessions(db, u.id)
    audit(
        db,
        "admin.user_active_changed",
        actor=principal,
        resource_type="user",
        resource_id=u.id,
        subject_user_id=u.id,
        request=request,
        is_active=body.is_active,
    )
    db.commit()
    return UserRow.model_validate(u, from_attributes=True)


class AuditOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    actor_role: str | None
    action: str
    resource_type: str | None
    resource_id: str | None
    subject_user_id: uuid.UUID | None
    outcome: str
    ip_address: str | None
    detail: dict
    created_at: datetime


@router.get("/audit-logs", response_model=list[AuditOut])
def audit_logs(
    principal: PlatformAdminPrincipal,
    db: DB,
    action: str | None = Query(None, max_length=64),
    actor_id: uuid.UUID | None = None,
    subject_user_id: uuid.UUID | None = None,
    limit: int = Query(100, ge=1, le=500),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    if actor_id:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    if subject_user_id:
        stmt = stmt.where(AuditLog.subject_user_id == subject_user_id)
    return [
        AuditOut.model_validate(a, from_attributes=True)
        for a in db.scalars(stmt.order_by(AuditLog.created_at.desc()).limit(limit))
    ]


# ------------------------------------------------------------------ metrics (PRD 11)


class Metrics(BaseModel):
    period_days: int
    clients_total: int
    clients_active_in_period: int
    therapists_verified: int
    therapists_pending: int
    active_connections: int
    journal_entries_in_period: int
    checkins_in_period: int
    shared_items_in_period: int
    shared_items_reviewed: int
    ai_ratings_helpful: int
    ai_ratings_not_helpful: int
    transcriptions_succeeded: int
    transcriptions_failed: int
    safety_events_open: int


@router.get("/metrics", response_model=Metrics)
def metrics(principal: PlatformAdminPrincipal, db: DB, days: int = Query(30, ge=1, le=365)):
    since = utcnow() - timedelta(days=days)

    def c(stmt) -> int:
        return db.scalar(stmt) or 0

    shared_j = c(
        select(func.count()).select_from(JournalEntry).where(JournalEntry.is_shared, JournalEntry.shared_at >= since)
    )
    shared_m = c(
        select(func.count()).select_from(MoodCheckIn).where(MoodCheckIn.is_shared, MoodCheckIn.shared_at >= since)
    )
    active_clients = set(db.scalars(select(JournalEntry.client_id).where(JournalEntry.created_at >= since)))
    active_clients |= set(db.scalars(select(MoodCheckIn.client_id).where(MoodCheckIn.created_at >= since)))
    return Metrics(
        period_days=days,
        clients_total=c(
            select(func.count()).select_from(User).where(User.role == Role.CLIENT, User.deleted_at.is_(None))
        ),
        clients_active_in_period=len(active_clients),
        therapists_verified=c(
            select(func.count())
            .select_from(TherapistProfile)
            .where(TherapistProfile.verification_status == VerificationStatus.APPROVED)
        ),
        therapists_pending=c(
            select(func.count())
            .select_from(TherapistProfile)
            .where(TherapistProfile.verification_status == VerificationStatus.PENDING)
        ),
        active_connections=c(
            select(func.count()).select_from(ClientAssignment).where(ClientAssignment.status == AssignmentStatus.ACTIVE)
        ),
        journal_entries_in_period=c(
            select(func.count()).select_from(JournalEntry).where(JournalEntry.created_at >= since)
        ),
        checkins_in_period=c(select(func.count()).select_from(MoodCheckIn).where(MoodCheckIn.created_at >= since)),
        shared_items_in_period=shared_j + shared_m,
        shared_items_reviewed=c(
            select(func.count()).select_from(SharedItemReview).where(SharedItemReview.reviewed_at >= since)
        ),
        ai_ratings_helpful=c(
            select(func.count())
            .select_from(AIMessage)
            .where(AIMessage.helpful.is_(True), AIMessage.created_at >= since)
        ),
        ai_ratings_not_helpful=c(
            select(func.count())
            .select_from(AIMessage)
            .where(AIMessage.helpful.is_(False), AIMessage.created_at >= since)
        ),
        transcriptions_succeeded=c(
            select(func.count())
            .select_from(VoiceRecording)
            .where(
                VoiceRecording.status.in_([VoiceStatus.TRANSCRIBED, VoiceStatus.SAVED]),
                VoiceRecording.created_at >= since,
            )
        ),
        transcriptions_failed=c(
            select(func.count())
            .select_from(VoiceRecording)
            .where(VoiceRecording.status == VoiceStatus.FAILED, VoiceRecording.created_at >= since)
        ),
        safety_events_open=c(
            select(func.count()).select_from(SafetyEvent).where(SafetyEvent.status == SafetyStatus.OPEN)
        ),
    )
