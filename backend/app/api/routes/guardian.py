"""Guardian portal for teenage clients.

Guardians see administrative and appointment information only: whether the
teen is connected to a therapist (and the therapist's name) and the dates of
upcoming appointments. They never see journals, mood check-ins, AI
conversations or clinical notes. The teen can see exactly the same view.

NOTE: guardian consent and teen confidentiality rules must be validated
legally before launch (PRD section 14).
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.api.deps import DB, ClientPrincipal, GuardianPrincipal
from app.core.config import settings
from app.core.crypto import hash_token, new_token
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.i18n import t
from app.core.rate_limit import limiter
from app.core.security import utcnow
from app.models import ClientAssignment, ClientProfile, GuardianLink, TherapySession, User
from app.models.enums import AssignmentStatus, GuardianStatus, NotificationKind, SessionStatus
from app.services.access import is_minor
from app.services.audit import audit
from app.services.messaging import send_email
from app.services.notifications import notify

router = APIRouter(tags=["guardian"])


class GuardianLinkOut(BaseModel):
    id: uuid.UUID
    email: str
    relationship_label: str
    status: str
    guardian_name: str | None
    created_at: datetime
    accepted_at: datetime | None


class GuardianView(BaseModel):
    """Everything a guardian can see about one teen."""

    client_id: uuid.UUID
    client_name: str
    therapist_name: str | None
    connection_status: str | None
    upcoming_sessions: list[datetime]
    can_see: list[str]
    cannot_see: list[str]


CAN_SEE = ["connection_status", "therapist_name", "upcoming_appointment_dates"]
CANNOT_SEE = ["journals", "voice_notes", "mood_check_ins", "ai_conversations", "therapist_notes", "insights"]


def _view(db, client: User) -> GuardianView:
    therapist_name, status = None, None
    a = db.scalar(
        select(ClientAssignment).where(
            ClientAssignment.client_id == client.id,
            ClientAssignment.status.in_([AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED]),
        )
    )
    upcoming: list[datetime] = []
    if a:
        therapist = db.get(User, a.therapist_id)
        therapist_name, status = therapist.full_name, a.status
        upcoming = list(
            db.scalars(
                select(TherapySession.session_at)
                .where(
                    TherapySession.assignment_id == a.id,
                    TherapySession.status == SessionStatus.UPCOMING,
                    TherapySession.session_at >= utcnow(),
                )
                .order_by(TherapySession.session_at)
                .limit(10)
            )
        )
    profile = db.get(ClientProfile, client.id)
    return GuardianView(
        client_id=client.id,
        client_name=(profile.preferred_name if profile else None) or client.full_name,
        therapist_name=therapist_name,
        connection_status=status,
        upcoming_sessions=upcoming,
        can_see=CAN_SEE,
        cannot_see=CANNOT_SEE,
    )


def _link_out(db, link: GuardianLink) -> GuardianLinkOut:
    guardian = db.get(User, link.guardian_id) if link.guardian_id else None
    return GuardianLinkOut(
        id=link.id,
        email=link.invited_email,
        relationship_label=link.relationship_label,
        status=link.status,
        guardian_name=guardian.full_name if guardian else None,
        created_at=link.created_at,
        accepted_at=link.accepted_at,
    )


# --------------------------------------------------------------- teen (client) side


@router.get("/guardian-links", response_model=list[GuardianLinkOut])
def my_guardian_links(principal: ClientPrincipal, db: DB):
    rows = db.scalars(
        select(GuardianLink).where(GuardianLink.client_id == principal.id).order_by(GuardianLink.created_at.desc())
    )
    return [_link_out(db, link) for link in rows]


@router.get("/guardian-links/preview", response_model=GuardianView)
def guardian_preview(principal: ClientPrincipal, db: DB):
    """Transparency: show the teen exactly what a guardian sees."""
    return _view(db, principal.user)


class GuardianInvite(BaseModel):
    email: EmailStr
    relationship_label: str = Field(default="guardian", max_length=50)


@router.post("/guardian-links", response_model=GuardianLinkOut, status_code=201)
def invite_guardian(body: GuardianInvite, principal: ClientPrincipal, request: Request, db: DB):
    profile = db.get(ClientProfile, principal.id)
    if not is_minor(profile):
        raise forbidden("Guardian access is only available for clients under 18.", code="not_minor")
    limiter.hit(f"guardian-invite:{principal.id}", 5, 3600)
    email = body.email.lower()
    if email == (principal.user.email or "").lower():
        raise bad_request("Please enter your guardian's email address, not your own.")
    open_links = db.scalar(
        select(func.count())
        .select_from(GuardianLink)
        .where(
            GuardianLink.client_id == principal.id,
            GuardianLink.status.in_([GuardianStatus.PENDING, GuardianStatus.ACTIVE]),
        )
    )
    if open_links and open_links >= 2:
        raise conflict("You can have up to two guardians linked.")
    raw = new_token()
    link = GuardianLink(
        client_id=principal.id,
        invited_email=email,
        relationship_label=body.relationship_label.strip() or "guardian",
        invite_token_hash=hash_token(raw),
    )
    db.add(link)
    db.flush()
    send_email(
        email,
        t("email.guardian.subject", principal.user.language),
        t("email.guardian.body", principal.user.language, link=f"{settings.frontend_url}/guardian/accept?token={raw}"),
    )
    audit(
        db,
        "guardian.invited",
        actor=principal,
        resource_type="guardian_link",
        resource_id=link.id,
        subject_user_id=principal.id,
        request=request,
    )
    db.commit()
    return _link_out(db, link)


@router.delete("/guardian-links/{link_id}", response_model=GuardianLinkOut)
def revoke_guardian(link_id: uuid.UUID, principal: ClientPrincipal, request: Request, db: DB):
    link = db.get(GuardianLink, link_id)
    if link is None or link.client_id != principal.id:
        raise not_found("Guardian link")
    if link.status == GuardianStatus.REVOKED:
        return _link_out(db, link)
    link.status = GuardianStatus.REVOKED
    link.revoked_at = utcnow()
    link.invite_token_hash = None
    if link.guardian_id:
        notify(db, link.guardian_id, NotificationKind.CONNECTION_UPDATE, "guardian_linked", "/guardian")
    audit(
        db,
        "guardian.revoked",
        actor=principal,
        resource_type="guardian_link",
        resource_id=link.id,
        subject_user_id=principal.id,
        request=request,
    )
    db.commit()
    return _link_out(db, link)


# --------------------------------------------------------------- guardian side


class AcceptIn(BaseModel):
    token: str = Field(max_length=300)


@router.post("/guardian/accept", response_model=GuardianView)
def accept_invitation(body: AcceptIn, principal: GuardianPrincipal, request: Request, db: DB):
    link = db.scalar(
        select(GuardianLink).where(
            GuardianLink.invite_token_hash == hash_token(body.token), GuardianLink.status == GuardianStatus.PENDING
        )
    )
    if link is None or link.invited_email.lower() != (principal.user.email or "").lower():
        raise bad_request(
            "This invitation is invalid or was sent to a different email address.", code="invalid_invitation"
        )
    link.guardian_id = principal.id
    link.status = GuardianStatus.ACTIVE
    link.accepted_at = utcnow()
    link.invite_token_hash = None
    notify(db, link.client_id, NotificationKind.GUARDIAN, "guardian_linked", "/client/settings/guardian")
    audit(
        db,
        "guardian.accepted",
        actor=principal,
        resource_type="guardian_link",
        resource_id=link.id,
        subject_user_id=link.client_id,
        request=request,
    )
    db.commit()
    return _view(db, db.get(User, link.client_id))


@router.get("/guardian/clients", response_model=list[GuardianView])
def guardian_clients(principal: GuardianPrincipal, request: Request, db: DB):
    links = db.scalars(
        select(GuardianLink).where(
            GuardianLink.guardian_id == principal.id, GuardianLink.status == GuardianStatus.ACTIVE
        )
    )
    out = []
    for link in links:
        client = db.get(User, link.client_id)
        if client is None or client.deleted_at is not None:
            continue
        out.append(_view(db, client))
        audit(
            db,
            "guardian.view",
            actor=principal,
            resource_type="guardian_link",
            resource_id=link.id,
            subject_user_id=link.client_id,
            request=request,
        )
    db.commit()
    return out
