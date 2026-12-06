"""Authentication workflows: sessions, one-time tokens, OTPs and invitations."""

import secrets
import uuid
from datetime import timedelta

from fastapi import Response
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import constant_time_equals, hash_token, new_numeric_code, new_token
from app.core.errors import AppError, bad_request
from app.core.i18n import t
from app.core.security import create_access_token, utcnow
from app.models import (
    AuthSession,
    ClientAssignment,
    ClinicMembership,
    OneTimeToken,
    PhoneOTP,
    User,
)
from app.models.enums import AssignmentStatus, MembershipStatus, NotificationKind, Role
from app.schemas.common import UserOut
from app.services.messaging import send_email, send_sms
from app.services.notifications import notify

REFRESH_COOKIE = "tether_refresh"
LOCKOUT_THRESHOLD = 5
LOCKOUT_MINUTES = 15


# --- Sessions ------------------------------------------------------------------


def start_session(db: Session, user: User, *, mfa_verified: bool, user_agent: str | None) -> tuple[AuthSession, str]:
    refresh = new_token(48)
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=hash_token(refresh),
        expires_at=utcnow() + timedelta(days=settings.refresh_token_days),
        mfa_verified=mfa_verified,
        user_agent=(user_agent or "")[:300] or None,
    )
    db.add(session)
    user.last_login_at = utcnow()
    db.flush()
    return session, refresh


def set_refresh_cookie(response: Response, refresh: str) -> None:
    response.set_cookie(
        REFRESH_COOKIE,
        refresh,
        max_age=settings.refresh_token_days * 86400,
        httponly=True,
        secure=settings.environment == "production",
        samesite="strict",
        path=f"{settings.api_prefix}/auth",
    )


def clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(REFRESH_COOKIE, path=f"{settings.api_prefix}/auth")


def token_response(user: User, session: AuthSession, *, reauth: bool = False) -> dict:
    token = create_access_token(
        user.id,
        user.role,
        session.id,
        reauth_at=utcnow() if reauth else None,
        mfa=session.mfa_verified,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": settings.access_token_minutes * 60,
        "user": UserOut.model_validate(user),
    }


def revoke_all_sessions(db: Session, user_id: uuid.UUID, except_id: uuid.UUID | None = None) -> None:
    stmt = (
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    if except_id is not None:
        stmt = stmt.where(AuthSession.id != except_id)
    db.execute(stmt)


# --- Login protection ----------------------------------------------------------


def check_not_locked(user: User | None) -> None:
    if user and user.locked_until and user.locked_until > utcnow():
        raise AppError(423, "account_locked", "Too many failed attempts. Try again in a few minutes.")


def record_failed_login(user: User | None) -> None:
    if user is None:
        return
    user.failed_login_count += 1
    if user.failed_login_count >= LOCKOUT_THRESHOLD:
        user.locked_until = utcnow() + timedelta(minutes=LOCKOUT_MINUTES)
        user.failed_login_count = 0


def record_successful_login(user: User) -> None:
    user.failed_login_count = 0
    user.locked_until = None


# --- One-time tokens (email verification, password reset) ------------------------


def issue_token(db: Session, user: User, purpose: str, lifetime: timedelta) -> str:
    # Invalidate earlier unused tokens for the same purpose.
    db.execute(
        update(OneTimeToken)
        .where(
            OneTimeToken.user_id == user.id,
            OneTimeToken.purpose == purpose,
            OneTimeToken.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    raw = new_token()
    db.add(
        OneTimeToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_token(raw),
            expires_at=utcnow() + lifetime,
        )
    )
    return raw


def consume_token(db: Session, raw: str, purpose: str) -> User:
    row = db.scalar(select(OneTimeToken).where(OneTimeToken.token_hash == hash_token(raw)))
    if row is None or row.purpose != purpose or row.used_at is not None or row.expires_at <= utcnow():
        raise bad_request("This link is invalid or has expired.", code="invalid_token")
    row.used_at = utcnow()
    user = db.get(User, row.user_id)
    if user is None or user.deleted_at is not None:
        raise bad_request("This link is invalid or has expired.", code="invalid_token")
    return user


def send_verification_email(db: Session, user: User) -> None:
    if not user.email:
        return
    raw = issue_token(db, user, "email_verify", timedelta(hours=settings.email_token_hours))
    link = f"{settings.frontend_url}/verify-email?token={raw}"
    send_email(
        user.email,
        t("email.verify.subject", user.language),
        t("email.verify.body", user.language, link=link, hours=settings.email_token_hours),
    )


def send_password_reset(db: Session, user: User) -> None:
    raw = issue_token(db, user, "password_reset", timedelta(minutes=settings.password_reset_minutes))
    link = f"{settings.frontend_url}/reset-password?token={raw}"
    send_email(
        user.email,
        t("email.reset.subject", user.language),
        t("email.reset.body", user.language, link=link, minutes=settings.password_reset_minutes),
    )


# --- Phone OTP -------------------------------------------------------------------


def send_otp(db: Session, phone: str, purpose: str, language: str = "en") -> None:
    db.execute(
        update(PhoneOTP)
        .where(PhoneOTP.phone == phone, PhoneOTP.purpose == purpose, PhoneOTP.consumed_at.is_(None))
        .values(consumed_at=utcnow())
    )
    code = new_numeric_code(6)
    db.add(
        PhoneOTP(
            phone=phone,
            purpose=purpose,
            code_hash=hash_token(f"{phone}:{purpose}:{code}"),
            expires_at=utcnow() + timedelta(minutes=settings.otp_minutes),
        )
    )
    send_sms(phone, t("sms.otp", language, code=code, minutes=settings.otp_minutes))


def verify_otp(db: Session, phone: str, purpose: str, code: str) -> None:
    row = db.scalar(
        select(PhoneOTP)
        .where(PhoneOTP.phone == phone, PhoneOTP.purpose == purpose, PhoneOTP.consumed_at.is_(None))
        .order_by(PhoneOTP.created_at.desc())
    )
    invalid = bad_request("The code is incorrect or has expired.", code="invalid_otp")
    if row is None or row.expires_at <= utcnow() or row.attempts >= settings.otp_max_attempts:
        raise invalid
    row.attempts += 1
    expected = hash_token(f"{phone}:{purpose}:{(code or '').strip()}")
    if not constant_time_equals(expected, row.code_hash):
        db.commit()  # persist the attempt count
        raise invalid
    row.consumed_at = utcnow()


# --- Invitations -----------------------------------------------------------------


def claim_email_invitations(db: Session, user: User) -> None:
    """Attach invitations sent to this (now verified) email address."""
    if not user.email or user.email_verified_at is None:
        return
    if user.role == Role.CLIENT:
        invites = db.scalars(
            select(ClientAssignment).where(
                ClientAssignment.invited_email == user.email,
                ClientAssignment.client_id.is_(None),
                ClientAssignment.status == AssignmentStatus.PENDING,
            )
        ).all()
        has_open = db.scalar(
            select(ClientAssignment.id).where(
                ClientAssignment.client_id == user.id,
                ClientAssignment.status.in_(
                    [AssignmentStatus.PENDING, AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED]
                ),
            )
        )
        for i, invite in enumerate(invites):
            if has_open or i > 0:
                # Only one open connection is allowed; extra invitations lapse.
                invite.status = AssignmentStatus.CANCELLED
                invite.ended_reason = "superseded"
                continue
            invite.client_id = user.id
            notify(db, user.id, NotificationKind.THERAPIST_INVITATION, link="/client/connect")
    if user.role == Role.THERAPIST:
        for membership in db.scalars(
            select(ClinicMembership).where(
                ClinicMembership.invited_email == user.email,
                ClinicMembership.user_id.is_(None),
                ClinicMembership.status == MembershipStatus.INVITED,
            )
        ):
            membership.user_id = user.id
            notify(db, user.id, NotificationKind.CLINIC_INVITATION, link="/therapist/clinics")


def new_connect_code() -> str:
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))
