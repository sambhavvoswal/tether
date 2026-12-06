"""The signed-in user's own account: profile, onboarding, settings and deletion."""

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from app.ai.companion import merged_preferences
from app.api.deps import DB, ClientPrincipal, CurrentPrincipal, Principal, RecentAuth
from app.core.config import settings
from app.core.errors import bad_request
from app.core.security import utcnow
from app.models import (
    AIConversation,
    AIMemory,
    AuthSession,
    ClientAssignment,
    ClientProfile,
    GuardianLink,
    JournalEntry,
    MoodCheckIn,
    NotificationPreference,
    SharingPreference,
    TherapistProfile,
    VoiceRecording,
)
from app.models.enums import (
    MANDATORY_NOTIFICATION_KINDS,
    OPT_IN_NOTIFICATION_KINDS,
    STAFF_ROLES,
    AIMode,
    AssignmentStatus,
    GuardianStatus,
    Language,
    NotificationKind,
    Role,
)
from app.schemas.common import ClientProfileOut, MeOut, Message, TherapistProfileOut, UserOut
from app.services import storage
from app.services.access import is_minor
from app.services.audit import audit
from app.services.notifications import notify, preference_for

router = APIRouter(prefix="/me", tags=["me"])


def build_me(db, principal: Principal) -> MeOut:
    user = principal.user
    out = MeOut(**UserOut.model_validate(user).model_dump())
    if user.role == Role.CLIENT:
        profile = db.get(ClientProfile, user.id)
        if profile is not None:
            cp = ClientProfileOut.model_validate(profile)
            cp.is_minor = is_minor(profile)
            cp.ai_preferences = merged_preferences(profile.ai_preferences)
            out.client_profile = cp
    elif user.role == Role.THERAPIST:
        profile = db.get(TherapistProfile, user.id)
        if profile is not None:
            out.therapist_profile = TherapistProfileOut.model_validate(profile)
    out.mfa_required = settings.staff_mfa_required and user.role in STAFF_ROLES and not principal.claims.get("mfa")
    return out


@router.get("", response_model=MeOut)
def get_me(principal: CurrentPrincipal, db: DB):
    return build_me(db, principal)


class UpdateMe(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    language: Language | None = None


@router.patch("", response_model=MeOut)
def update_me(body: UpdateMe, principal: CurrentPrincipal, db: DB):
    if body.full_name is not None:
        principal.user.full_name = " ".join(body.full_name.split())
    if body.language is not None:
        principal.user.language = body.language
    db.commit()
    return build_me(db, principal)


# --- Client onboarding & settings ----------------------------------------------------


class ClientOnboarding(BaseModel):
    preferred_name: str | None = Field(default=None, max_length=100)
    privacy_reviewed: bool | None = None
    safety_info_acknowledged: bool | None = None
    complete: bool | None = None


@router.patch("/client/onboarding", response_model=MeOut)
def client_onboarding(body: ClientOnboarding, principal: ClientPrincipal, db: DB):
    profile = db.get(ClientProfile, principal.id)
    now = utcnow()
    if body.preferred_name is not None:
        profile.preferred_name = body.preferred_name.strip() or None
    if body.privacy_reviewed:
        profile.privacy_reviewed_at = now
    if body.safety_info_acknowledged:
        profile.safety_info_acknowledged_at = now
    if body.complete:
        if profile.privacy_reviewed_at is None or profile.safety_info_acknowledged_at is None:
            raise bad_request(
                "Please review the privacy and safety information before continuing.",
                code="onboarding_incomplete",
            )
        profile.onboarding_completed_at = profile.onboarding_completed_at or now
    db.commit()
    return build_me(db, principal)


class AIPreferences(BaseModel):
    default_mode: AIMode | None = None
    allowed_modes: list[AIMode] | None = Field(default=None, min_length=1)
    adaptive: bool | None = None
    response_length: Literal["short", "medium"] | None = None
    tone: Literal["gentle", "direct"] | None = None


class ClientSettings(BaseModel):
    ai_enabled: bool | None = None
    ai_pause_hours: int | None = Field(default=None, ge=0, le=24 * 30)
    ai_preferences: AIPreferences | None = None
    insights_use_journals: bool | None = None


@router.patch("/client/settings", response_model=MeOut)
def client_settings(body: ClientSettings, principal: ClientPrincipal, request: Request, db: DB):
    profile = db.get(ClientProfile, principal.id)
    if body.ai_enabled is not None:
        profile.ai_enabled = body.ai_enabled
    if body.ai_pause_hours is not None:
        profile.ai_paused_until = utcnow() + timedelta(hours=body.ai_pause_hours) if body.ai_pause_hours > 0 else None
    if body.ai_preferences is not None:
        current = merged_preferences(profile.ai_preferences)
        updates = body.ai_preferences.model_dump(exclude_none=True, mode="json")
        profile.ai_preferences = merged_preferences({**current, **updates})
    if body.insights_use_journals is not None:
        profile.insights_use_journals = body.insights_use_journals
    audit(
        db,
        "client.settings_updated",
        actor=principal,
        request=request,
        fields=sorted(body.model_dump(exclude_none=True).keys()),
    )
    db.commit()
    return build_me(db, principal)


# --- Notification preferences ------------------------------------------------------


class NotificationPrefOut(BaseModel):
    kind: str
    enabled: bool
    email_enabled: bool
    mandatory: bool
    opt_in: bool


_KINDS_BY_ROLE = {
    Role.CLIENT: [
        NotificationKind.THERAPIST_INVITATION,
        NotificationKind.CONNECTION_UPDATE,
        NotificationKind.SESSION_REMINDER,
        NotificationKind.JOURNAL_REMINDER,
        NotificationKind.CHECKIN_REMINDER,
        NotificationKind.UNFINISHED_REFLECTION,
        NotificationKind.GUARDIAN,
        NotificationKind.SUPPORT,
    ],
    Role.THERAPIST: [
        NotificationKind.CONNECTION_REQUEST,
        NotificationKind.CONNECTION_UPDATE,
        NotificationKind.NEW_SHARED_ENTRY,
        NotificationKind.SESSION_REMINDER,
        NotificationKind.DISCONNECTION,
        NotificationKind.CLINIC_INVITATION,
        NotificationKind.VERIFICATION,
        NotificationKind.SAFETY,
        NotificationKind.SUPPORT,
    ],
    Role.GUARDIAN: [NotificationKind.SESSION_REMINDER, NotificationKind.CONNECTION_UPDATE, NotificationKind.SUPPORT],
    Role.CLINIC_ADMIN: [NotificationKind.CLINIC_INVITATION, NotificationKind.SUPPORT],
    Role.PLATFORM_ADMIN: [NotificationKind.SAFETY, NotificationKind.VERIFICATION, NotificationKind.SUPPORT],
}


def _prefs(db, principal: Principal) -> list[NotificationPrefOut]:
    out = []
    for kind in _KINDS_BY_ROLE.get(Role(principal.role), []):
        enabled, email = preference_for(db, principal.id, kind)
        out.append(
            NotificationPrefOut(
                kind=kind.value,
                enabled=enabled,
                email_enabled=email,
                mandatory=kind in MANDATORY_NOTIFICATION_KINDS,
                opt_in=kind in OPT_IN_NOTIFICATION_KINDS,
            )
        )
    return out


@router.get("/notification-preferences", response_model=list[NotificationPrefOut])
def get_notification_prefs(principal: CurrentPrincipal, db: DB):
    return _prefs(db, principal)


class NotificationPrefIn(BaseModel):
    kind: NotificationKind
    enabled: bool
    email_enabled: bool = False


@router.put("/notification-preferences", response_model=list[NotificationPrefOut])
def set_notification_prefs(body: list[NotificationPrefIn], principal: CurrentPrincipal, db: DB):
    allowed = set(_KINDS_BY_ROLE.get(Role(principal.role), []))
    for item in body:
        if item.kind not in allowed:
            raise bad_request(f"Unknown notification type: {item.kind}")
        pref = db.scalar(
            select(NotificationPreference).where(
                NotificationPreference.user_id == principal.id,
                NotificationPreference.kind == item.kind,
            )
        )
        enabled = True if item.kind in MANDATORY_NOTIFICATION_KINDS else item.enabled
        if pref is None:
            db.add(
                NotificationPreference(
                    user_id=principal.id, kind=item.kind, enabled=enabled, email_enabled=item.email_enabled
                )
            )
        else:
            pref.enabled = enabled
            pref.email_enabled = item.email_enabled
    db.commit()
    return _prefs(db, principal)


# --- Sessions & deletion ---------------------------------------------------------


class SessionOut(BaseModel):
    id: str
    created_at: datetime
    last_used_at: datetime
    user_agent: str | None
    current: bool


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(principal: CurrentPrincipal, db: DB):
    rows = db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == principal.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > utcnow(),
        )
        .order_by(AuthSession.last_used_at.desc())
    )
    return [
        SessionOut(
            id=str(s.id),
            created_at=s.created_at,
            last_used_at=s.last_used_at,
            user_agent=s.user_agent,
            current=s.id == principal.session_id,
        )
        for s in rows
    ]


@router.delete("", response_model=Message)
def delete_account(principal: RecentAuth, request: Request, db: DB):
    """Delete the account and personal data.

    Client journals, check-ins, voice data, AI conversations and memory are
    erased. Therapist-authored clinical records are retained by the
    therapist as required by law (PRD 5.14/5.16); the client's link to them
    is severed and their identity on those records is minimised.
    """
    user = principal.user
    if user.role == Role.PLATFORM_ADMIN:
        raise bad_request("Platform administrator accounts are removed by another administrator.")
    if user.role == Role.CLIENT:
        for rec in db.scalars(select(VoiceRecording).where(VoiceRecording.client_id == user.id)):
            if rec.storage_key:
                storage.delete(rec.storage_key)
        db.execute(delete(VoiceRecording).where(VoiceRecording.client_id == user.id))
        db.execute(delete(JournalEntry).where(JournalEntry.client_id == user.id))
        db.execute(delete(MoodCheckIn).where(MoodCheckIn.client_id == user.id))
        db.execute(delete(AIMemory).where(AIMemory.client_id == user.id))
        db.execute(delete(AIConversation).where(AIConversation.client_id == user.id))
        db.execute(delete(SharingPreference).where(SharingPreference.client_id == user.id))
        for a in db.scalars(
            select(ClientAssignment).where(
                ClientAssignment.client_id == user.id,
                ClientAssignment.status.in_(
                    [AssignmentStatus.PENDING, AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED]
                ),
            )
        ):
            was_open = a.status != AssignmentStatus.PENDING
            a.status = AssignmentStatus.ENDED
            a.ended_at = utcnow()
            a.ended_reason = "client_account_deleted"
            if was_open:
                notify(
                    db, a.therapist_id, NotificationKind.DISCONNECTION, "disconnection_completed", "/therapist/clients"
                )
        for link in db.scalars(select(GuardianLink).where(GuardianLink.client_id == user.id)):
            link.status = GuardianStatus.REVOKED
            link.revoked_at = utcnow()
        profile = db.get(ClientProfile, user.id)
        if profile:
            profile.preferred_name = None
            profile.ai_preferences = {}
    if user.role == Role.THERAPIST:
        for a in db.scalars(
            select(ClientAssignment).where(
                ClientAssignment.therapist_id == user.id,
                ClientAssignment.status.in_(
                    [AssignmentStatus.PENDING, AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED]
                ),
            )
        ):
            if a.client_id and a.status != AssignmentStatus.PENDING:
                notify(db, a.client_id, NotificationKind.CONNECTION_UPDATE, link="/client/connect")
            a.status = AssignmentStatus.ENDED if a.activated_at else AssignmentStatus.CANCELLED
            a.ended_at = utcnow()
            a.ended_reason = "therapist_account_deleted"
    user.deleted_at = utcnow()
    user.is_active = False
    # Minimise identity: keep a pseudonymous row so retained clinical records stay consistent.
    user.full_name = "Deleted user"
    user.email = None
    user.phone = None
    user.password_hash = None
    user.totp_secret = None
    user.totp_enabled = False
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit(db, "account.deleted", actor=principal, resource_type="user", resource_id=user.id, request=request)
    db.commit()
    return {"message": "Your account has been deleted."}
