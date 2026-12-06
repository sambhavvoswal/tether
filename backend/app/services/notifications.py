"""Configurable, discreet in-app notifications (with optional email)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.i18n import t
from app.models import Notification, NotificationPreference, User
from app.models.enums import (
    MANDATORY_NOTIFICATION_KINDS,
    OPT_IN_NOTIFICATION_KINDS,
    NotificationKind,
)
from app.services.messaging import send_email


def preference_for(db: Session, user_id: uuid.UUID, kind: str) -> tuple[bool, bool]:
    """Return (in_app_enabled, email_enabled) for a user and kind."""
    if kind in MANDATORY_NOTIFICATION_KINDS:
        pref = _get_pref(db, user_id, kind)
        return True, bool(pref and pref.email_enabled)
    pref = _get_pref(db, user_id, kind)
    if pref is None:
        return kind not in OPT_IN_NOTIFICATION_KINDS, False
    return pref.enabled, pref.enabled and pref.email_enabled


def _get_pref(db: Session, user_id: uuid.UUID, kind: str) -> NotificationPreference | None:
    return db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id, NotificationPreference.kind == kind
        )
    )


def notify(
    db: Session,
    user_id: uuid.UUID,
    kind: NotificationKind,
    message_key: str | None = None,
    link: str | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    """Create a notification if the user's preferences allow it.

    ``message_key`` selects the localised title/body (defaults to ``kind``).
    ``dedupe_key`` makes repeated reminders idempotent.
    """
    in_app, email = preference_for(db, user_id, kind)
    if not in_app:
        return None
    if dedupe_key and db.scalar(select(Notification.id).where(Notification.dedupe_key == dedupe_key)):
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active or user.deleted_at is not None:
        return None
    key = message_key or kind.value
    note = Notification(
        user_id=user_id,
        kind=kind.value,
        title=t(f"{key}.title", user.language),
        body=t(f"{key}.body", user.language),
        link=link,
        dedupe_key=dedupe_key,
    )
    db.add(note)
    if email and user.email and user.email_verified_at:
        send_email(
            user.email,
            note.title,
            note.body + t("email.notification.footer", user.language),
        )
    return note
