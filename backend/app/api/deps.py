"""Request dependencies: authentication, roles, re-authentication and MFA gates."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import AppError, forbidden
from app.core.security import decode_access_token, utcnow
from app.db.session import get_db
from app.models import AuthSession, TherapistProfile, User
from app.models.enums import STAFF_ROLES, Role, VerificationStatus

DB = Annotated[Session, Depends(get_db)]
_bearer = HTTPBearer(auto_error=False)


@dataclass
class Principal:
    user: User
    session_id: uuid.UUID
    claims: dict

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def role(self) -> str:
        return self.user.role


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def get_principal(
    request: Request,
    db: DB,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if creds is None or creds.scheme.lower() != "bearer":
        raise AppError(401, "not_authenticated", "Please sign in.")
    try:
        claims = decode_access_token(creds.credentials)
        user_id = uuid.UUID(claims["sub"])
        session_id = uuid.UUID(claims["sid"])
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise AppError(401, "invalid_token", "Your session has expired. Please sign in again.") from exc

    session = db.get(AuthSession, session_id)
    if session is None or session.user_id != user_id or session.revoked_at is not None:
        raise AppError(401, "session_revoked", "Your session has ended. Please sign in again.")
    if session.expires_at <= utcnow():
        raise AppError(401, "session_expired", "Your session has expired. Please sign in again.")

    user = db.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError(401, "account_inactive", "This account is not active.")
    if claims.get("role") != user.role:
        raise AppError(401, "invalid_token", "Please sign in again.")

    request.state.principal = Principal(user=user, session_id=session_id, claims=claims)
    return request.state.principal


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def check_staff_mfa(principal: Principal) -> None:
    if settings.staff_mfa_required and principal.role in STAFF_ROLES and not principal.claims.get("mfa"):
        raise forbidden(
            "Two-factor authentication is required for this account. Set it up in Security settings and sign in again.",
            code="mfa_required",
        )


def require_roles(*roles: Role):
    allowed = {r.value for r in roles}

    def _dep(principal: CurrentPrincipal) -> Principal:
        if principal.role not in allowed:
            raise forbidden()
        check_staff_mfa(principal)
        return principal

    return _dep


def require_recent_auth(principal: CurrentPrincipal) -> Principal:
    """Sensitive actions need a re-authentication within the last few minutes."""
    reauth_at = principal.claims.get("reauth_at")
    window = timedelta(minutes=settings.reauth_window_minutes).total_seconds()
    if reauth_at is None or utcnow().timestamp() - reauth_at > window:
        raise forbidden("Please confirm it's you to continue.", code="reauth_required")
    return principal


ClientPrincipal = Annotated[Principal, Depends(require_roles(Role.CLIENT))]
TherapistPrincipal = Annotated[Principal, Depends(require_roles(Role.THERAPIST))]
GuardianPrincipal = Annotated[Principal, Depends(require_roles(Role.GUARDIAN))]
ClinicAdminPrincipal = Annotated[Principal, Depends(require_roles(Role.CLINIC_ADMIN))]
PlatformAdminPrincipal = Annotated[Principal, Depends(require_roles(Role.PLATFORM_ADMIN))]
RecentAuth = Annotated[Principal, Depends(require_recent_auth)]


def require_verified_therapist(principal: TherapistPrincipal, db: DB) -> Principal:
    """Unverified therapists cannot reach any clinical information."""
    profile = db.get(TherapistProfile, principal.id)
    if profile is None or profile.verification_status != VerificationStatus.APPROVED:
        raise forbidden(
            "Your professional verification must be approved before you can access client information.",
            code="therapist_not_verified",
        )
    return principal


VerifiedTherapist = Annotated[Principal, Depends(require_verified_therapist)]


def get_optional_principal(
    request: Request,
    db: DB,
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal | None:
    if creds is None:
        return None
    try:
        return get_principal(request, db, creds)
    except AppError:
        return None


OptionalPrincipal = Annotated[Principal | None, Depends(get_optional_principal)]
