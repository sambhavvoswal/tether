"""Connection requests, invitations and disconnection — both sides."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.api.deps import DB, ClientPrincipal, TherapistPrincipal, VerifiedTherapist
from app.core.config import settings
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.i18n import t
from app.core.rate_limit import limiter
from app.core.security import utcnow
from app.models import ClientAssignment, ClientProfile, TherapistProfile, User
from app.models.enums import (
    OPEN_ASSIGNMENT_STATUSES,
    AssignmentStatus,
    Initiator,
    NotificationKind,
    Role,
    VerificationStatus,
)
from app.services import connections as conn
from app.services.access import is_minor
from app.services.audit import audit
from app.services.messaging import send_email
from app.services.notifications import notify

router = APIRouter(tags=["connections"])


class TherapistPublic(BaseModel):
    id: uuid.UUID
    full_name: str
    professional_title: str | None
    languages: list[str]
    specialisations: list[str]
    verified: bool


class ConnectionOut(BaseModel):
    id: uuid.UUID
    status: str
    initiated_by: str
    created_at: datetime
    activated_at: datetime | None
    disconnect_requested_at: datetime | None
    ended_at: datetime | None
    therapist: TherapistPublic | None = None
    client_name: str | None = None
    client_id: uuid.UUID | None = None
    client_is_minor: bool | None = None
    invited_email: str | None = None
    awaiting: str | None = None  # "client" / "therapist" / None


def _therapist_public(db, therapist_id) -> TherapistPublic:
    user = db.get(User, therapist_id)
    profile = db.get(TherapistProfile, therapist_id)
    return TherapistPublic(
        id=user.id,
        full_name=user.full_name,
        professional_title=profile.professional_title if profile else None,
        languages=profile.languages if profile else [],
        specialisations=profile.specialisations if profile else [],
        verified=bool(profile and profile.is_verified),
    )


def _awaiting(a: ClientAssignment) -> str | None:
    if a.status != AssignmentStatus.PENDING:
        return None
    return "therapist" if a.therapist_confirmed_at is None else "client"


def _for_client(db, a: ClientAssignment) -> ConnectionOut:
    return ConnectionOut(
        id=a.id,
        status=a.status,
        initiated_by=a.initiated_by,
        created_at=a.created_at,
        activated_at=a.activated_at,
        disconnect_requested_at=a.disconnect_requested_at,
        ended_at=a.ended_at,
        therapist=_therapist_public(db, a.therapist_id),
        awaiting=_awaiting(a),
    )


def _for_therapist(db, a: ClientAssignment) -> ConnectionOut:
    # A pending invitation never reveals whether the invited person has an account.
    reveal = a.client_id is not None and not (
        a.status == AssignmentStatus.PENDING and a.initiated_by == Initiator.THERAPIST
    )
    client = db.get(User, a.client_id) if reveal else None
    profile = db.get(ClientProfile, a.client_id) if reveal else None
    return ConnectionOut(
        id=a.id,
        status=a.status,
        initiated_by=a.initiated_by,
        created_at=a.created_at,
        activated_at=a.activated_at,
        disconnect_requested_at=a.disconnect_requested_at,
        ended_at=a.ended_at,
        client_name=client.full_name if client else None,
        client_id=a.client_id if reveal else None,
        client_is_minor=is_minor(profile) if profile else None,
        invited_email=a.invited_email,
        awaiting=_awaiting(a),
    )


# ---------------------------------------------------------------- client side


@router.get("/connections", response_model=list[ConnectionOut])
def client_connections(principal: ClientPrincipal, db: DB):
    rows = db.scalars(
        select(ClientAssignment)
        .where(ClientAssignment.client_id == principal.id)
        .order_by(ClientAssignment.created_at.desc())
        .limit(20)
    )
    return [_for_client(db, a) for a in rows]


@router.get("/connections/lookup", response_model=TherapistPublic)
def lookup_therapist(principal: ClientPrincipal, db: DB, code: str = Query(min_length=4, max_length=16)):
    limiter.hit(f"lookup:{principal.id}", 20, 600)
    profile = db.scalar(select(TherapistProfile).where(TherapistProfile.connect_code == code.strip().upper()))
    if profile is None or profile.verification_status != VerificationStatus.APPROVED:
        raise not_found("Therapist")
    user = db.get(User, profile.user_id)
    if user is None or not user.is_active:
        raise not_found("Therapist")
    return _therapist_public(db, profile.user_id)


class ConnectRequest(BaseModel):
    connect_code: str = Field(min_length=4, max_length=16)


def _require_verified_contact(user: User) -> None:
    if not user.is_verified_contact:
        raise forbidden("Please confirm your email address or mobile number first.", code="contact_unverified")


@router.post("/connections/request", response_model=ConnectionOut, status_code=201)
def request_connection(body: ConnectRequest, principal: ClientPrincipal, request: Request, db: DB):
    _require_verified_contact(principal.user)
    limiter.hit(f"connect:{principal.id}", 10, 3600)
    profile = db.scalar(
        select(TherapistProfile).where(TherapistProfile.connect_code == body.connect_code.strip().upper())
    )
    if profile is None or profile.verification_status != VerificationStatus.APPROVED:
        raise not_found("Therapist")
    if conn.client_has_open_assignment(db, principal.id):
        raise conflict(
            "You already have an open connection. A client can have one primary therapist at a time.",
            code="connection_exists",
        )
    a = ClientAssignment(
        client_id=principal.id,
        therapist_id=profile.user_id,
        status=AssignmentStatus.PENDING,
        initiated_by=Initiator.CLIENT,
        client_confirmed_at=utcnow(),
    )
    db.add(a)
    conn.flush_or_conflict(db)
    notify(db, profile.user_id, NotificationKind.CONNECTION_REQUEST, link="/therapist/connections")
    audit(
        db,
        "connection.requested",
        actor=principal,
        resource_type="client_assignment",
        resource_id=a.id,
        subject_user_id=principal.id,
        request=request,
    )
    db.commit()
    return _for_client(db, a)


def _client_assignment(db, principal, assignment_id) -> ClientAssignment:
    a = db.get(ClientAssignment, assignment_id)
    if a is None or a.client_id != principal.id:
        raise not_found("Connection")
    return a


@router.post("/connections/{assignment_id}/accept", response_model=ConnectionOut)
def client_accept(assignment_id: uuid.UUID, principal: ClientPrincipal, request: Request, db: DB):
    _require_verified_contact(principal.user)
    a = _client_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.PENDING or a.initiated_by != Initiator.THERAPIST:
        raise bad_request("This invitation can no longer be accepted.")
    therapist_profile = db.get(TherapistProfile, a.therapist_id)
    if therapist_profile is None or not therapist_profile.is_verified:
        raise bad_request("This therapist is not currently verified.", code="therapist_not_verified")
    conn.activate(db, a)
    notify(db, a.therapist_id, NotificationKind.CONNECTION_UPDATE, link=f"/therapist/clients/{principal.id}")
    audit(
        db,
        "connection.activated",
        actor=principal,
        resource_type="client_assignment",
        resource_id=a.id,
        subject_user_id=principal.id,
        request=request,
    )
    db.commit()
    return _for_client(db, a)


@router.post("/connections/{assignment_id}/decline", response_model=ConnectionOut)
def client_decline(assignment_id: uuid.UUID, principal: ClientPrincipal, db: DB):
    a = _client_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.PENDING:
        raise bad_request("Only pending connections can be declined or cancelled.")
    a.status = AssignmentStatus.DECLINED if a.initiated_by == Initiator.THERAPIST else AssignmentStatus.CANCELLED
    a.ended_at = utcnow()
    notify(db, a.therapist_id, NotificationKind.CONNECTION_UPDATE, link="/therapist/connections")
    db.commit()
    return _for_client(db, a)


class DisconnectIn(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/connections/{assignment_id}/disconnect", response_model=ConnectionOut)
def client_disconnect(
    assignment_id: uuid.UUID, body: DisconnectIn, principal: ClientPrincipal, request: Request, db: DB
):
    a = _client_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.ACTIVE:
        raise bad_request("Only active connections can be disconnected.")
    a.status = AssignmentStatus.DISCONNECT_REQUESTED
    a.disconnect_requested_at = utcnow()
    a.disconnect_reason = (body.reason or "").strip() or None
    notify(db, a.therapist_id, NotificationKind.DISCONNECTION, "disconnection_requested", "/therapist/connections")
    audit(
        db,
        "connection.disconnect_requested",
        actor=principal,
        resource_type="client_assignment",
        resource_id=a.id,
        subject_user_id=principal.id,
        request=request,
    )
    db.commit()
    return _for_client(db, a)


# ------------------------------------------------------------- therapist side


@router.get("/therapist/connections", response_model=list[ConnectionOut])
def therapist_connections(principal: TherapistPrincipal, db: DB, status: AssignmentStatus | None = None):
    stmt = select(ClientAssignment).where(ClientAssignment.therapist_id == principal.id)
    if status is not None:
        stmt = stmt.where(ClientAssignment.status == status)
    else:
        stmt = stmt.where(ClientAssignment.status.in_(list(OPEN_ASSIGNMENT_STATUSES)))
    rows = db.scalars(stmt.order_by(ClientAssignment.created_at.desc()).limit(500))
    return [_for_therapist(db, a) for a in rows]


class InviteIn(BaseModel):
    email: EmailStr


@router.post("/therapist/connections/invite", response_model=ConnectionOut, status_code=201)
def therapist_invite(body: InviteIn, principal: VerifiedTherapist, request: Request, db: DB):
    limiter.hit(f"invite:{principal.id}", 30, 3600)
    email = body.email.lower()
    duplicate = db.scalar(
        select(ClientAssignment.id).where(
            ClientAssignment.therapist_id == principal.id,
            func.lower(ClientAssignment.invited_email) == email,
            ClientAssignment.status.in_(list(OPEN_ASSIGNMENT_STATUSES)),
        )
    )
    if duplicate:
        raise conflict("You already have an open invitation or connection for this email.")
    existing = db.scalar(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None)))
    a = ClientAssignment(
        therapist_id=principal.id,
        invited_email=email,
        status=AssignmentStatus.PENDING,
        initiated_by=Initiator.THERAPIST,
        therapist_confirmed_at=utcnow(),
    )
    attach = (
        existing is not None
        and existing.role == Role.CLIENT
        and existing.email_verified_at is not None
        and not conn.client_has_open_assignment(db, existing.id)
    )
    if attach:
        a.client_id = existing.id
    db.add(a)
    db.flush()
    if attach:
        notify(db, existing.id, NotificationKind.THERAPIST_INVITATION, link="/client/connect")
    elif existing is None:
        send_email(
            email,
            t("email.invite.subject", "en"),
            t("email.invite.body", "en", link=f"{settings.frontend_url}/register"),
        )
    # The response never reveals whether the person already has an account or a therapist.
    audit(
        db, "connection.invited", actor=principal, resource_type="client_assignment", resource_id=a.id, request=request
    )
    db.commit()
    return _for_therapist(db, a)


def _therapist_assignment(db, principal, assignment_id) -> ClientAssignment:
    a = db.get(ClientAssignment, assignment_id)
    if a is None or a.therapist_id != principal.id:
        raise not_found("Connection")
    return a


@router.post("/therapist/connections/{assignment_id}/accept", response_model=ConnectionOut)
def therapist_accept(assignment_id: uuid.UUID, principal: VerifiedTherapist, request: Request, db: DB):
    a = _therapist_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.PENDING or a.initiated_by != Initiator.CLIENT:
        raise bad_request("This request can no longer be accepted.")
    conn.activate(db, a)
    notify(db, a.client_id, NotificationKind.CONNECTION_UPDATE, link="/client/connect")
    audit(
        db,
        "connection.activated",
        actor=principal,
        resource_type="client_assignment",
        resource_id=a.id,
        subject_user_id=a.client_id,
        request=request,
    )
    db.commit()
    return _for_therapist(db, a)


@router.post("/therapist/connections/{assignment_id}/decline", response_model=ConnectionOut)
def therapist_decline(assignment_id: uuid.UUID, principal: TherapistPrincipal, db: DB):
    a = _therapist_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.PENDING:
        raise bad_request("Only pending connections can be declined or cancelled.")
    a.status = AssignmentStatus.DECLINED if a.initiated_by == Initiator.CLIENT else AssignmentStatus.CANCELLED
    a.ended_at = utcnow()
    if a.client_id:
        notify(db, a.client_id, NotificationKind.CONNECTION_UPDATE, link="/client/connect")
    db.commit()
    return _for_therapist(db, a)


@router.post("/therapist/connections/{assignment_id}/process-disconnect", response_model=ConnectionOut)
def therapist_process_disconnect(assignment_id: uuid.UUID, principal: TherapistPrincipal, request: Request, db: DB):
    a = _therapist_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.DISCONNECT_REQUESTED:
        raise bad_request("There is no pending disconnection request for this connection.")
    conn.end(db, a, "client_request", actor=principal)
    db.commit()
    return _for_therapist(db, a)


@router.post("/therapist/connections/{assignment_id}/end", response_model=ConnectionOut)
def therapist_end(assignment_id: uuid.UUID, body: DisconnectIn, principal: TherapistPrincipal, db: DB):
    """A therapist may also end an active connection (e.g. a referral)."""
    a = _therapist_assignment(db, principal, assignment_id)
    if a.status != AssignmentStatus.ACTIVE:
        raise bad_request("Only active connections can be ended.")
    conn.end(db, a, "therapist_ended", actor=principal)
    db.commit()
    return _for_therapist(db, a)
