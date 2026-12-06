"""Clinic administration. Clinic administrators manage the organisation and
its therapist roster; they have no route to any clinical information."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.api.deps import DB, ClinicAdminPrincipal, TherapistPrincipal
from app.core.config import settings
from app.core.errors import bad_request, conflict, not_found
from app.core.i18n import t
from app.core.rate_limit import limiter
from app.models import ClientAssignment, Clinic, ClinicMembership, TherapistProfile, User
from app.models.enums import AssignmentStatus, ClinicRole, MembershipStatus, NotificationKind, Role
from app.services.audit import audit
from app.services.messaging import send_email
from app.services.notifications import notify

router = APIRouter(tags=["clinics"])


class ClinicIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    city: str | None = Field(default=None, max_length=100)
    contact_email: EmailStr | None = None


class MemberOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    name: str | None
    email: str | None
    role: str
    status: str
    verification_status: str | None
    active_clients: int


class ClinicOut(BaseModel):
    id: uuid.UUID
    name: str
    city: str | None
    contact_email: str | None
    created_at: datetime
    therapist_count: int
    active_client_count: int


class ClinicDetail(ClinicOut):
    members: list[MemberOut]


def _admin_clinic(db, principal, clinic_id) -> Clinic:
    clinic = db.get(Clinic, clinic_id)
    if clinic is None:
        raise not_found("Clinic")
    ok = db.scalar(
        select(ClinicMembership.id).where(
            ClinicMembership.clinic_id == clinic_id,
            ClinicMembership.user_id == principal.id,
            ClinicMembership.role == ClinicRole.ADMIN,
            ClinicMembership.status == MembershipStatus.ACTIVE,
        )
    )
    if not ok:
        raise not_found("Clinic")
    return clinic


def _therapist_ids(db, clinic_id) -> list[uuid.UUID]:
    return list(
        db.scalars(
            select(ClinicMembership.user_id).where(
                ClinicMembership.clinic_id == clinic_id,
                ClinicMembership.role == ClinicRole.THERAPIST,
                ClinicMembership.status == MembershipStatus.ACTIVE,
                ClinicMembership.user_id.is_not(None),
            )
        )
    )


def _active_clients(db, therapist_ids) -> int:
    if not therapist_ids:
        return 0
    return (
        db.scalar(
            select(func.count(func.distinct(ClientAssignment.client_id))).where(
                ClientAssignment.therapist_id.in_(therapist_ids), ClientAssignment.status == AssignmentStatus.ACTIVE
            )
        )
        or 0
    )


def _clinic_out(db, clinic: Clinic) -> ClinicOut:
    tids = _therapist_ids(db, clinic.id)
    return ClinicOut(
        id=clinic.id,
        name=clinic.name,
        city=clinic.city,
        contact_email=clinic.contact_email,
        created_at=clinic.created_at,
        therapist_count=len(tids),
        active_client_count=_active_clients(db, tids),
    )


@router.get("/clinics", response_model=list[ClinicOut])
def my_clinics(principal: ClinicAdminPrincipal, db: DB):
    clinics = db.scalars(
        select(Clinic)
        .join(ClinicMembership, ClinicMembership.clinic_id == Clinic.id)
        .where(
            ClinicMembership.user_id == principal.id,
            ClinicMembership.role == ClinicRole.ADMIN,
            ClinicMembership.status == MembershipStatus.ACTIVE,
        )
    )
    return [_clinic_out(db, c) for c in clinics]


@router.post("/clinics", response_model=ClinicOut, status_code=201)
def create_clinic(body: ClinicIn, principal: ClinicAdminPrincipal, request: Request, db: DB):
    if principal.user.email_verified_at is None:
        raise bad_request("Please confirm your email address first.", code="contact_unverified")
    clinic = Clinic(
        name=body.name.strip(),
        city=(body.city or "").strip() or None,
        contact_email=body.contact_email,
        created_by=principal.id,
    )
    db.add(clinic)
    db.flush()
    db.add(
        ClinicMembership(
            clinic_id=clinic.id, user_id=principal.id, role=ClinicRole.ADMIN, status=MembershipStatus.ACTIVE
        )
    )
    audit(db, "clinic.created", actor=principal, resource_type="clinic", resource_id=clinic.id, request=request)
    db.commit()
    return _clinic_out(db, clinic)


@router.get("/clinics/{clinic_id}", response_model=ClinicDetail)
def clinic_detail(clinic_id: uuid.UUID, principal: ClinicAdminPrincipal, db: DB):
    clinic = _admin_clinic(db, principal, clinic_id)
    members = []
    for m in db.scalars(
        select(ClinicMembership).where(
            ClinicMembership.clinic_id == clinic_id, ClinicMembership.status != MembershipStatus.REMOVED
        )
    ):
        user = db.get(User, m.user_id) if m.user_id else None
        profile = db.get(TherapistProfile, m.user_id) if m.user_id and m.role == ClinicRole.THERAPIST else None
        members.append(
            MemberOut(
                id=m.id,
                user_id=m.user_id if m.status == MembershipStatus.ACTIVE else None,
                name=user.full_name if user and m.status == MembershipStatus.ACTIVE else None,
                email=(user.email if user and m.status == MembershipStatus.ACTIVE else m.invited_email),
                role=m.role,
                status=m.status,
                verification_status=profile.verification_status
                if profile and m.status == MembershipStatus.ACTIVE
                else None,
                active_clients=_active_clients(db, [m.user_id])
                if m.user_id and m.status == MembershipStatus.ACTIVE and m.role == ClinicRole.THERAPIST
                else 0,
            )
        )
    return ClinicDetail(**_clinic_out(db, clinic).model_dump(), members=members)


class ClinicInvite(BaseModel):
    email: EmailStr


@router.post("/clinics/{clinic_id}/invitations", response_model=ClinicDetail, status_code=201)
def invite_therapist(
    clinic_id: uuid.UUID, body: ClinicInvite, principal: ClinicAdminPrincipal, request: Request, db: DB
):
    clinic = _admin_clinic(db, principal, clinic_id)
    limiter.hit(f"clinic-invite:{principal.id}", 50, 3600)
    email = body.email.lower()
    existing_invite = db.scalar(
        select(ClinicMembership.id).where(
            ClinicMembership.clinic_id == clinic.id,
            func.lower(ClinicMembership.invited_email) == email,
            ClinicMembership.status != MembershipStatus.REMOVED,
        )
    )
    if existing_invite:
        raise conflict("This person has already been invited.")
    user = db.scalar(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None)))
    membership = ClinicMembership(
        clinic_id=clinic.id,
        invited_email=email,
        role=ClinicRole.THERAPIST,
        status=MembershipStatus.INVITED,
        invited_by=principal.id,
    )
    if user is not None and user.role == Role.THERAPIST and user.email_verified_at is not None:
        previous = db.scalar(
            select(ClinicMembership).where(ClinicMembership.clinic_id == clinic.id, ClinicMembership.user_id == user.id)
        )
        if previous is not None and previous.status != MembershipStatus.REMOVED:
            raise conflict("This therapist is already a member.")
        if previous is not None:
            # Re-invite a former member (one membership row per clinic and user).
            previous.status = MembershipStatus.INVITED
            previous.invited_email = email
            previous.invited_by = principal.id
            membership = previous
        membership.user_id = user.id
        notify(db, user.id, NotificationKind.CLINIC_INVITATION, link="/therapist/clinics")
    elif user is None:
        send_email(
            email,
            t("email.invite.subject", "en"),
            t("email.invite.body", "en", link=f"{settings.frontend_url}/register?role=therapist"),
        )
    db.add(membership)
    audit(
        db, "clinic.therapist_invited", actor=principal, resource_type="clinic", resource_id=clinic.id, request=request
    )
    db.commit()
    return clinic_detail(clinic_id, principal, db)


@router.delete("/clinics/{clinic_id}/members/{membership_id}", response_model=ClinicDetail)
def remove_member(
    clinic_id: uuid.UUID, membership_id: uuid.UUID, principal: ClinicAdminPrincipal, request: Request, db: DB
):
    _admin_clinic(db, principal, clinic_id)
    m = db.get(ClinicMembership, membership_id)
    if m is None or m.clinic_id != clinic_id:
        raise not_found("Member")
    if m.user_id == principal.id:
        raise bad_request("You can't remove yourself.")
    m.status = MembershipStatus.REMOVED
    audit(
        db,
        "clinic.member_removed",
        actor=principal,
        resource_type="clinic",
        resource_id=clinic_id,
        request=request,
        membership=m.id,
    )
    db.commit()
    return clinic_detail(clinic_id, principal, db)


# ---------------------------------------------------------------- therapist side


class TherapistClinicOut(BaseModel):
    membership_id: uuid.UUID
    clinic_id: uuid.UUID
    clinic_name: str
    city: str | None
    status: str


@router.get("/therapist/clinics", response_model=list[TherapistClinicOut])
def therapist_clinics(principal: TherapistPrincipal, db: DB):
    rows = db.execute(
        select(ClinicMembership, Clinic)
        .join(Clinic, Clinic.id == ClinicMembership.clinic_id)
        .where(
            ClinicMembership.user_id == principal.id,
            ClinicMembership.status.in_([MembershipStatus.INVITED, MembershipStatus.ACTIVE]),
        )
    )
    return [
        TherapistClinicOut(membership_id=m.id, clinic_id=c.id, clinic_name=c.name, city=c.city, status=m.status)
        for m, c in rows
    ]


def _own_membership(db, principal, membership_id) -> ClinicMembership:
    m = db.get(ClinicMembership, membership_id)
    if m is None or m.user_id != principal.id:
        raise not_found("Invitation")
    return m


@router.post("/therapist/clinics/{membership_id}/accept", response_model=list[TherapistClinicOut])
def accept_clinic(membership_id: uuid.UUID, principal: TherapistPrincipal, request: Request, db: DB):
    m = _own_membership(db, principal, membership_id)
    if m.status != MembershipStatus.INVITED:
        raise bad_request("This invitation is no longer open.")
    m.status = MembershipStatus.ACTIVE
    audit(db, "clinic.joined", actor=principal, resource_type="clinic", resource_id=m.clinic_id, request=request)
    db.commit()
    return therapist_clinics(principal, db)


@router.post("/therapist/clinics/{membership_id}/leave", response_model=list[TherapistClinicOut])
def leave_clinic(membership_id: uuid.UUID, principal: TherapistPrincipal, request: Request, db: DB):
    m = _own_membership(db, principal, membership_id)
    m.status = MembershipStatus.REMOVED
    audit(db, "clinic.left", actor=principal, resource_type="clinic", resource_id=m.clinic_id, request=request)
    db.commit()
    return therapist_clinics(principal, db)
