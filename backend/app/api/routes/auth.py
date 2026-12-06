from fastapi import APIRouter, Cookie, Request, Response, status
from sqlalchemy import func, select

from app.api.deps import DB, CurrentPrincipal, RecentAuth, client_ip
from app.core import totp
from app.core.config import settings
from app.core.crypto import hash_token, new_token
from app.core.errors import AppError, bad_request, conflict
from app.core.rate_limit import limiter
from app.core.security import hash_password, password_problems, utcnow, verify_password
from app.models import AuthSession, ClientProfile, GuardianLink, TherapistProfile, User
from app.models.enums import STAFF_ROLES, GuardianStatus, NotificationKind, Role
from app.schemas.auth import (
    CodeIn,
    EmailOnly,
    LoginRequest,
    MFASetupOut,
    OTPLoginRequest,
    OTPRequest,
    PasswordChange,
    PasswordReset,
    ReauthRequest,
    RegisterRequest,
    TokenOnly,
    TokenResponse,
)
from app.schemas.common import Message
from app.services import auth as svc
from app.services.access import age_on
from app.services.audit import audit
from app.services.notifications import notify

router = APIRouter(prefix="/auth", tags=["auth"])


def _ensure_password_ok(password: str, role: str) -> None:
    problems = password_problems(password, staff=role in STAFF_ROLES)
    if problems:
        raise bad_request(" ".join(problems), code="weak_password")


@router.post("/otp/request", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
def request_otp(body: OTPRequest, request: Request, db: DB):
    limiter.hit(f"otp:{body.phone}", 3, 600)
    limiter.hit(f"otp-ip:{client_ip(request)}", 10, 600)
    existing = db.scalar(select(User).where(User.phone == body.phone, User.deleted_at.is_(None)))
    if body.purpose == "register":
        if existing is not None:
            raise conflict("This mobile number is already registered. Sign in instead.")
        svc.send_otp(db, body.phone, "register")
    elif existing is not None and existing.is_active:
        svc.send_otp(db, body.phone, body.purpose, existing.language)
    db.commit()
    # Same answer whether or not an account exists (login/reauth).
    return {"message": "If the number can receive codes, one has been sent."}


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, response: Response, db: DB):
    limiter.hit(f"register:{client_ip(request)}", 10, 3600)

    guardian_link = None
    if body.role == Role.GUARDIAN:
        guardian_link = db.scalar(
            select(GuardianLink).where(
                GuardianLink.invite_token_hash == hash_token(body.guardian_invite_token or ""),
                GuardianLink.status == GuardianStatus.PENDING,
            )
        )
        if guardian_link is None or guardian_link.invited_email.lower() != (body.email or ""):
            raise bad_request(
                "This guardian invitation is invalid, or was sent to a different email address.",
                code="invalid_invitation",
            )

    if body.role == Role.CLIENT:
        age = age_on(body.date_of_birth)
        if body.date_of_birth > utcnow().date() or age > 120:
            raise bad_request("Please enter a valid date of birth.", code="invalid_dob")
        if age < settings.min_client_age:
            raise bad_request(
                f"Tether is available to people aged {settings.min_client_age} and over.",
                code="too_young",
            )

    if body.password:
        _ensure_password_ok(body.password, body.role)
    if body.email and db.scalar(select(User.id).where(func.lower(User.email) == body.email)):
        raise conflict("An account with this email already exists. Sign in instead.")
    if body.phone and db.scalar(select(User.id).where(User.phone == body.phone)):
        raise conflict("This mobile number is already registered. Sign in instead.")

    phone_verified = False
    if body.phone and body.otp_code:
        svc.verify_otp(db, body.phone, "register", body.otp_code)
        phone_verified = True
    elif body.phone:
        raise bad_request("Enter the code sent to your mobile number.", code="otp_required")

    user = User(
        email=body.email,
        phone=body.phone,
        password_hash=hash_password(body.password) if body.password else None,
        role=body.role,
        full_name=body.full_name,
        language=body.language,
        phone_verified_at=utcnow() if phone_verified else None,
    )
    db.add(user)
    db.flush()

    if body.role == Role.CLIENT:
        db.add(ClientProfile(user_id=user.id, date_of_birth=body.date_of_birth))
    elif body.role == Role.THERAPIST:
        db.add(TherapistProfile(user_id=user.id, connect_code=svc.new_connect_code()))
    elif body.role == Role.GUARDIAN and guardian_link is not None:
        # The invitation email proves control of the address.
        user.email_verified_at = utcnow()
        guardian_link.guardian_id = user.id
        guardian_link.status = GuardianStatus.ACTIVE
        guardian_link.accepted_at = utcnow()
        guardian_link.invite_token_hash = None
        notify(db, guardian_link.client_id, NotificationKind.GUARDIAN, "guardian_linked", "/client/settings/guardian")

    if user.email and user.email_verified_at is None:
        svc.send_verification_email(db, user)

    session, refresh = svc.start_session(db, user, mfa_verified=False, user_agent=request.headers.get("user-agent"))
    audit(db, "auth.register", actor=user, resource_type="user", resource_id=user.id, request=request)
    db.commit()
    svc.set_refresh_cookie(response, refresh)
    return svc.token_response(user, session)


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, request: Request, response: Response, db: DB):
    email = body.email.lower()
    limiter.hit(f"login:{client_ip(request)}", settings.login_rate_limit_per_minute, 60)
    limiter.hit(f"login-email:{email}", settings.login_rate_limit_per_minute, 60)
    user = db.scalar(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None)))
    svc.check_not_locked(user)
    if not verify_password(body.password, user.password_hash if user else None) or not user.is_active:
        svc.record_failed_login(user)
        audit(db, "auth.login", actor=user, request=request, outcome="failure", email_known=user is not None)
        db.commit()
        raise AppError(401, "invalid_credentials", "Email or password is incorrect.")

    mfa_verified = False
    if user.totp_enabled:
        if not body.totp_code:
            raise AppError(401, "mfa_code_required", "Enter the code from your authenticator app.")
        if not totp.verify(user.totp_secret, body.totp_code):
            svc.record_failed_login(user)
            audit(db, "auth.login", actor=user, request=request, outcome="failure", reason="mfa")
            db.commit()
            raise AppError(401, "invalid_mfa_code", "That authenticator code is not correct.")
        mfa_verified = True

    svc.record_successful_login(user)
    session, refresh = svc.start_session(
        db, user, mfa_verified=mfa_verified, user_agent=request.headers.get("user-agent")
    )
    audit(db, "auth.login", actor=user, request=request)
    db.commit()
    svc.set_refresh_cookie(response, refresh)
    return svc.token_response(user, session)


@router.post("/login/otp", response_model=TokenResponse)
def login_otp(body: OTPLoginRequest, request: Request, response: Response, db: DB):
    limiter.hit(f"login-otp:{client_ip(request)}", settings.login_rate_limit_per_minute, 60)
    user = db.scalar(select(User).where(User.phone == body.phone, User.deleted_at.is_(None)))
    if user is None or not user.is_active:
        raise bad_request("The code is incorrect or has expired.", code="invalid_otp")
    if user.role in STAFF_ROLES:
        raise bad_request("Please sign in with your email and password.", code="password_login_required")
    svc.check_not_locked(user)
    svc.verify_otp(db, body.phone, "login", body.code)
    if user.phone_verified_at is None:
        user.phone_verified_at = utcnow()
    svc.record_successful_login(user)
    session, refresh = svc.start_session(db, user, mfa_verified=False, user_agent=request.headers.get("user-agent"))
    audit(db, "auth.login", actor=user, request=request, method="otp")
    db.commit()
    svc.set_refresh_cookie(response, refresh)
    return svc.token_response(user, session)


@router.post("/refresh", response_model=TokenResponse)
def refresh(
    request: Request,
    response: Response,
    db: DB,
    tether_refresh: str | None = Cookie(default=None),
):
    if not tether_refresh:
        raise AppError(401, "not_authenticated", "Please sign in.")
    session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_token(tether_refresh)))
    if session is None or session.revoked_at is not None or session.expires_at <= utcnow():
        svc.clear_refresh_cookie(response)
        raise AppError(401, "session_expired", "Your session has expired. Please sign in again.")
    user = db.get(User, session.user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        raise AppError(401, "account_inactive", "This account is not active.")
    # Rotate the refresh token on every use.
    new_refresh = new_token(48)
    session.refresh_token_hash = hash_token(new_refresh)
    session.last_used_at = utcnow()
    db.commit()
    svc.set_refresh_cookie(response, new_refresh)
    return svc.token_response(user, session)


@router.post("/logout", response_model=Message)
def logout(principal: CurrentPrincipal, response: Response, db: DB):
    session = db.get(AuthSession, principal.session_id)
    if session and session.revoked_at is None:
        session.revoked_at = utcnow()
    db.commit()
    svc.clear_refresh_cookie(response)
    return {"message": "Signed out."}


@router.post("/logout-all", response_model=Message)
def logout_all(principal: CurrentPrincipal, request: Request, response: Response, db: DB):
    svc.revoke_all_sessions(db, principal.id)
    audit(db, "auth.logout_all", actor=principal, request=request)
    db.commit()
    svc.clear_refresh_cookie(response)
    return {"message": "Signed out on all devices."}


@router.post("/verify-email", response_model=Message)
def verify_email(body: TokenOnly, request: Request, db: DB):
    user = svc.consume_token(db, body.token, "email_verify")
    if user.email_verified_at is None:
        user.email_verified_at = utcnow()
    svc.claim_email_invitations(db, user)
    audit(db, "auth.email_verified", actor=user, request=request)
    db.commit()
    return {"message": "Email confirmed."}


@router.post("/verify-email/resend", response_model=Message)
def resend_verification(principal: CurrentPrincipal, db: DB):
    limiter.hit(f"verify-resend:{principal.id}", 3, 3600)
    if principal.user.email and principal.user.email_verified_at is None:
        svc.send_verification_email(db, principal.user)
        db.commit()
    return {"message": "If your email still needs confirming, we've sent a new link."}


@router.post("/password/forgot", response_model=Message, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: EmailOnly, request: Request, db: DB):
    email = body.email.lower()
    limiter.hit(f"forgot:{email}", 3, 3600)
    limiter.hit(f"forgot-ip:{client_ip(request)}", 10, 3600)
    user = db.scalar(select(User).where(func.lower(User.email) == email, User.deleted_at.is_(None)))
    if user is not None and user.is_active:
        svc.send_password_reset(db, user)
        db.commit()
    return {"message": "If an account exists for that email, a reset link has been sent."}


@router.post("/password/reset", response_model=Message)
def reset_password(body: PasswordReset, request: Request, db: DB):
    user = svc.consume_token(db, body.token, "password_reset")
    _ensure_password_ok(body.new_password, user.role)
    user.password_hash = hash_password(body.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    if user.email and user.email_verified_at is None:
        user.email_verified_at = utcnow()  # the reset link proves control of the address
        svc.claim_email_invitations(db, user)
    svc.revoke_all_sessions(db, user.id)
    audit(db, "auth.password_reset", actor=user, request=request)
    db.commit()
    return {"message": "Password updated. Please sign in."}


@router.post("/password/change", response_model=Message)
def change_password(body: PasswordChange, principal: CurrentPrincipal, request: Request, db: DB):
    user = principal.user
    if user.password_hash and not verify_password(body.current_password, user.password_hash):
        raise bad_request("Your current password is incorrect.", code="invalid_credentials")
    if not user.password_hash:
        # Phone-only accounts set a password after a recent re-authentication.
        from app.api.deps import require_recent_auth

        require_recent_auth(principal)
    _ensure_password_ok(body.new_password, user.role)
    user.password_hash = hash_password(body.new_password)
    svc.revoke_all_sessions(db, user.id, except_id=principal.session_id)
    audit(db, "auth.password_changed", actor=principal, request=request)
    db.commit()
    return {"message": "Password changed."}


@router.post("/reauth", response_model=TokenResponse)
def reauthenticate(body: ReauthRequest, principal: CurrentPrincipal, request: Request, db: DB):
    """Confirm identity before sensitive actions (exports, deletion, sharing revocation...)."""
    limiter.hit(f"reauth:{principal.id}", 10, 300)
    user = principal.user
    svc.check_not_locked(user)
    if user.password_hash:
        if not body.password or not verify_password(body.password, user.password_hash):
            svc.record_failed_login(user)
            audit(db, "auth.reauth", actor=principal, request=request, outcome="failure")
            db.commit()
            raise AppError(401, "invalid_credentials", "That password is incorrect.")
    elif user.phone:
        if not body.otp_code:
            raise bad_request("Enter the code sent to your phone.", code="otp_required")
        svc.verify_otp(db, user.phone, "reauth", body.otp_code)
    else:
        raise bad_request("No way to confirm your identity is set up.", code="no_credentials")
    session = db.get(AuthSession, principal.session_id)
    if user.totp_enabled:
        if not body.totp_code or not totp.verify(user.totp_secret, body.totp_code):
            raise AppError(401, "invalid_mfa_code", "That authenticator code is not correct.")
        session.mfa_verified = True
    audit(db, "auth.reauth", actor=principal, request=request)
    db.commit()
    return svc.token_response(user, session, reauth=True)


@router.post("/mfa/setup", response_model=MFASetupOut)
def mfa_setup(principal: RecentAuth, db: DB):
    user = principal.user
    if user.totp_enabled:
        raise conflict("Two-factor authentication is already on.")
    user.totp_secret = totp.generate_secret()
    db.commit()
    account = user.email or user.phone or str(user.id)
    return {
        "secret": user.totp_secret,
        "provisioning_uri": totp.provisioning_uri(user.totp_secret, account, settings.app_name),
    }


@router.post("/mfa/enable", response_model=TokenResponse)
def mfa_enable(body: CodeIn, principal: CurrentPrincipal, request: Request, db: DB):
    user = principal.user
    if not user.totp_secret or user.totp_enabled:
        raise bad_request("Start two-factor setup first.", code="mfa_not_started")
    if not totp.verify(user.totp_secret, body.code):
        raise bad_request("That code is not correct. Check your device's clock and try again.", code="invalid_mfa_code")
    user.totp_enabled = True
    session = db.get(AuthSession, principal.session_id)
    session.mfa_verified = True
    svc.revoke_all_sessions(db, user.id, except_id=session.id)
    audit(db, "auth.mfa_enabled", actor=principal, request=request)
    db.commit()
    return svc.token_response(user, session)


@router.post("/mfa/disable", response_model=Message)
def mfa_disable(body: CodeIn, principal: RecentAuth, request: Request, db: DB):
    user = principal.user
    if not user.totp_enabled:
        raise bad_request("Two-factor authentication is not on.", code="mfa_not_enabled")
    if settings.staff_mfa_required and user.role in STAFF_ROLES:
        raise bad_request("Two-factor authentication is required for this account.", code="mfa_required")
    if not totp.verify(user.totp_secret, body.code):
        raise bad_request("That code is not correct.", code="invalid_mfa_code")
    user.totp_enabled = False
    user.totp_secret = None
    audit(db, "auth.mfa_disabled", actor=principal, request=request)
    db.commit()
    return {"message": "Two-factor authentication turned off."}
