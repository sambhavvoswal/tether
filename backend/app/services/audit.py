"""Audit logging for sensitive access and permission changes.

Audit rows never contain journal text, notes or AI conversation content —
only who did what to which record.
"""

import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


def audit(
    db: Session,
    action: str,
    *,
    actor: Any = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | str | None = None,
    subject_user_id: uuid.UUID | None = None,
    request: Request | None = None,
    outcome: str = "success",
    **detail: Any,
) -> AuditLog:
    """Add an audit row to the current transaction. ``actor`` may be a User or Principal."""
    user = getattr(actor, "user", actor)
    entry = AuditLog(
        actor_id=getattr(user, "id", None),
        actor_role=getattr(user, "role", None),
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        subject_user_id=subject_user_id,
        outcome=outcome,
        ip_address=request.client.host if request is not None and request.client else None,
        detail={k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in detail.items()},
    )
    db.add(entry)
    return entry
