"""Client-therapist connection lifecycle.

Policy (MVP, pending legal validation — PRD section 14):
* One open primary-therapist connection per client (DB-enforced).
* Both parties must confirm before the connection becomes ACTIVE.
* When a client asks to disconnect, the therapist's access to shared content
  stops immediately; the therapist is notified and can acknowledge. If they
  do not respond within ``disconnect_auto_process_days`` the request is
  processed automatically.
* When a connection ends, all sharing is reset to private so that consent
  given to one therapist never carries over to the next. Therapist-authored
  clinical records are retained under the applicable retention rules.
"""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import conflict
from app.core.security import utcnow
from app.models import ClientAssignment, TherapySession
from app.models.enums import (
    OPEN_ASSIGNMENT_STATUSES,
    AssignmentStatus,
    NotificationKind,
    SessionStatus,
)
from app.services.audit import audit
from app.services.notifications import notify
from app.services.sharing import revoke_all_sharing


def client_has_open_assignment(db: Session, client_id) -> bool:
    return (
        db.scalar(
            select(ClientAssignment.id).where(
                ClientAssignment.client_id == client_id,
                ClientAssignment.status.in_(list(OPEN_ASSIGNMENT_STATUSES)),
            )
        )
        is not None
    )


def flush_or_conflict(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict(
            "You already have an open connection. A client can have one primary therapist at a time.",
            code="connection_exists",
        ) from exc


def activate(db: Session, assignment: ClientAssignment) -> None:
    now = utcnow()
    assignment.status = AssignmentStatus.ACTIVE
    assignment.activated_at = now
    assignment.client_confirmed_at = assignment.client_confirmed_at or now
    assignment.therapist_confirmed_at = assignment.therapist_confirmed_at or now


def end(db: Session, assignment: ClientAssignment, reason: str, actor=None) -> None:
    assignment.status = AssignmentStatus.ENDED
    assignment.ended_at = utcnow()
    assignment.ended_reason = reason
    db.execute(
        update(TherapySession)
        .where(
            TherapySession.assignment_id == assignment.id,
            TherapySession.status == SessionStatus.UPCOMING,
        )
        .values(status=SessionStatus.CANCELLED)
    )
    if assignment.client_id:
        revoke_all_sharing(db, assignment.client_id)
        notify(
            db, assignment.client_id, NotificationKind.CONNECTION_UPDATE, "disconnection_completed", "/client/connect"
        )
    notify(db, assignment.therapist_id, NotificationKind.DISCONNECTION, "disconnection_completed", "/therapist/clients")
    audit(
        db,
        "connection.ended",
        actor=actor,
        resource_type="client_assignment",
        resource_id=assignment.id,
        subject_user_id=assignment.client_id,
        reason=reason,
    )


def process_overdue_disconnections(db: Session) -> int:
    cutoff = utcnow() - timedelta(days=settings.disconnect_auto_process_days)
    overdue = list(
        db.scalars(
            select(ClientAssignment).where(
                ClientAssignment.status == AssignmentStatus.DISCONNECT_REQUESTED,
                ClientAssignment.disconnect_requested_at <= cutoff,
            )
        )
    )
    for a in overdue:
        end(db, a, "auto_processed")
    return len(overdue)
