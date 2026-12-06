"""Periodic jobs. Run with ``python -m app.cli run-jobs`` from a scheduler
(cron, Kubernetes CronJob, ...) every 15 minutes or so. Every job is
idempotent."""

import logging
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import utcnow
from app.models import (
    AuthSession,
    GuardianLink,
    JournalEntry,
    MoodCheckIn,
    OneTimeToken,
    PhoneOTP,
    TherapySession,
    User,
    VoiceRecording,
)
from app.models.enums import GuardianStatus, NotificationKind, Role, SessionStatus, VoiceStatus
from app.services import storage
from app.services.connections import process_overdue_disconnections
from app.services.notifications import notify, preference_for

log = logging.getLogger("tether.jobs")


def session_reminders(db: Session) -> int:
    now = utcnow()
    due = list(
        db.scalars(
            select(TherapySession).where(
                TherapySession.status == SessionStatus.UPCOMING,
                TherapySession.reminder_sent_at.is_(None),
                TherapySession.session_at > now,
                TherapySession.session_at <= now + timedelta(hours=24),
            )
        )
    )
    for s in due:
        notify(
            db,
            s.therapist_id,
            NotificationKind.SESSION_REMINDER,
            link="/therapist",
            dedupe_key=f"session:{s.id}:therapist",
        )
        if s.client_id:
            notify(
                db, s.client_id, NotificationKind.SESSION_REMINDER, link="/client", dedupe_key=f"session:{s.id}:client"
            )
            for gid in db.scalars(
                select(GuardianLink.guardian_id).where(
                    GuardianLink.client_id == s.client_id, GuardianLink.status == GuardianStatus.ACTIVE
                )
            ):
                notify(
                    db,
                    gid,
                    NotificationKind.SESSION_REMINDER,
                    link="/guardian",
                    dedupe_key=f"session:{s.id}:guardian:{gid}",
                )
        s.reminder_sent_at = now
    return len(due)


def _opted_in_clients(db: Session, kind: NotificationKind) -> list[User]:
    clients = db.scalars(select(User).where(User.role == Role.CLIENT, User.is_active, User.deleted_at.is_(None)))
    return [u for u in clients if preference_for(db, u.id, kind)[0]]


def daily_reminders(db: Session) -> int:
    """Optional journaling / check-in reminders: at most once a day, and only
    if the client hasn't already written or checked in that day."""
    now = utcnow()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent = 0
    for user in _opted_in_clients(db, NotificationKind.JOURNAL_REMINDER):
        wrote = db.scalar(
            select(func.count())
            .select_from(JournalEntry)
            .where(JournalEntry.client_id == user.id, JournalEntry.created_at >= day_start)
        )
        if not wrote and notify(
            db,
            user.id,
            NotificationKind.JOURNAL_REMINDER,
            link="/client/journal",
            dedupe_key=f"journal-reminder:{user.id}:{day_start:%Y%m%d}",
        ):
            sent += 1
    for user in _opted_in_clients(db, NotificationKind.CHECKIN_REMINDER):
        checked = db.scalar(
            select(func.count())
            .select_from(MoodCheckIn)
            .where(MoodCheckIn.client_id == user.id, MoodCheckIn.created_at >= day_start)
        )
        if not checked and notify(
            db,
            user.id,
            NotificationKind.CHECKIN_REMINDER,
            link="/client/mood",
            dedupe_key=f"checkin-reminder:{user.id}:{day_start:%Y%m%d}",
        ):
            sent += 1
    return sent


def unfinished_reflection_reminders(db: Session) -> int:
    cutoff = utcnow() - timedelta(hours=24)
    sent = 0
    for client_id, latest in db.execute(
        select(JournalEntry.client_id, func.max(JournalEntry.updated_at))
        .where(JournalEntry.is_draft, JournalEntry.updated_at <= cutoff)
        .group_by(JournalEntry.client_id)
    ):
        if notify(
            db,
            client_id,
            NotificationKind.UNFINISHED_REFLECTION,
            link="/client/journal",
            dedupe_key=f"draft-reminder:{client_id}:{latest:%Y%m%d%H%M}",
        ):
            sent += 1
    return sent


def purge_expired(db: Session) -> None:
    now = utcnow()
    db.execute(delete(AuthSession).where(AuthSession.expires_at < now - timedelta(days=1)))
    db.execute(delete(OneTimeToken).where(OneTimeToken.expires_at < now - timedelta(days=1)))
    db.execute(delete(PhoneOTP).where(PhoneOTP.expires_at < now - timedelta(days=1)))


def purge_stale_audio(db: Session) -> int:
    cutoff = utcnow() - timedelta(days=settings.voice_retention_days)
    stale = list(
        db.scalars(
            select(VoiceRecording).where(
                VoiceRecording.storage_key.is_not(None),
                VoiceRecording.created_at <= cutoff,
                VoiceRecording.status.in_([VoiceStatus.UPLOADED, VoiceStatus.FAILED, VoiceStatus.TRANSCRIBED]),
            )
        )
    )
    for rec in stale:
        storage.delete(rec.storage_key)
        rec.storage_key = None
        rec.transcript = None
        rec.audio_deleted_at = utcnow()
        rec.status = VoiceStatus.DISCARDED
    return len(stale)


def run_all(db: Session) -> dict[str, int]:
    results = {
        "session_reminders": session_reminders(db),
        "daily_reminders": daily_reminders(db),
        "unfinished_reflection_reminders": unfinished_reflection_reminders(db),
        "disconnections_processed": process_overdue_disconnections(db),
        "stale_audio_removed": purge_stale_audio(db),
    }
    purge_expired(db)
    db.commit()
    log.info("jobs complete: %s", results)
    return results
