import uuid
from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import func, select, update

from app.api.deps import DB, CurrentPrincipal
from app.core.errors import not_found
from app.core.security import utcnow
from app.models import Notification

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    link: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    unread: int
    items: list[NotificationOut]


@router.get("", response_model=NotificationList)
def list_notifications(
    principal: CurrentPrincipal, db: DB, unread_only: bool = False, limit: int = Query(50, ge=1, le=200)
):
    stmt = select(Notification).where(Notification.user_id == principal.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(limit))
    unread = (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == principal.id, Notification.read_at.is_(None))
        )
        or 0
    )
    return NotificationList(
        unread=unread,
        items=[
            NotificationOut(
                id=n.id,
                kind=n.kind,
                title=n.title,
                body=n.body,
                link=n.link,
                read_at=n.read_at,
                created_at=n.created_at,
            )
            for n in rows
        ],
    )


@router.post("/{notification_id}/read", status_code=204)
def mark_read(notification_id: uuid.UUID, principal: CurrentPrincipal, db: DB):
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != principal.id:
        raise not_found("Notification")
    n.read_at = n.read_at or utcnow()
    db.commit()


@router.post("/read-all", status_code=204)
def mark_all_read(principal: CurrentPrincipal, db: DB):
    db.execute(
        update(Notification)
        .where(Notification.user_id == principal.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()
