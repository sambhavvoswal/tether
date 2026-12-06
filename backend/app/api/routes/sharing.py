"""Consent management: what is shared, with whom, and the history of changes."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import DB, ClientPrincipal, RecentAuth
from app.core.errors import forbidden
from app.models import ClientAssignment, GuardianLink, JournalEntry, MoodCheckIn, SharingEvent, User
from app.models.enums import (
    JOURNAL_KIND_CATEGORY,
    AssignmentStatus,
    GuardianStatus,
    JournalKind,
    Role,
    SharingCategory,
)
from app.schemas.common import Message
from app.services.audit import audit
from app.services.sharing import category_defaults, revoke_all_sharing, set_category_default

router = APIRouter(prefix="/sharing", tags=["sharing"])


class CategoryState(BaseModel):
    category: str
    share_by_default: bool
    shared_count: int


class TherapistSummary(BaseModel):
    id: uuid.UUID
    full_name: str
    status: str


class GuardianSummary(BaseModel):
    id: uuid.UUID
    email: str
    relationship_label: str
    status: str


class SharingOverview(BaseModel):
    therapist: TherapistSummary | None
    categories: list[CategoryState]
    guardians: list[GuardianSummary]
    never_shared: list[str]


@router.get("/overview", response_model=SharingOverview)
def overview(principal: ClientPrincipal, db: DB):
    defaults = category_defaults(db, principal.id)
    counts = {c.value: 0 for c in SharingCategory}
    for kind, n in db.execute(
        select(JournalEntry.kind, func.count())
        .where(JournalEntry.client_id == principal.id, JournalEntry.is_shared)
        .group_by(JournalEntry.kind)
    ):
        counts[JOURNAL_KIND_CATEGORY[JournalKind(kind)].value] += n
    counts[SharingCategory.MOOD_CHECKIN.value] = (
        db.scalar(
            select(func.count())
            .select_from(MoodCheckIn)
            .where(MoodCheckIn.client_id == principal.id, MoodCheckIn.is_shared)
        )
        or 0
    )

    therapist = None
    row = db.execute(
        select(ClientAssignment, User)
        .join(User, User.id == ClientAssignment.therapist_id)
        .where(
            ClientAssignment.client_id == principal.id,
            ClientAssignment.status.in_(
                [AssignmentStatus.ACTIVE, AssignmentStatus.DISCONNECT_REQUESTED, AssignmentStatus.PENDING]
            ),
        )
    ).first()
    if row:
        a, u = row
        therapist = TherapistSummary(id=u.id, full_name=u.full_name, status=a.status)

    guardians = [
        GuardianSummary(id=g.id, email=g.invited_email, relationship_label=g.relationship_label, status=g.status)
        for g in db.scalars(
            select(GuardianLink).where(
                GuardianLink.client_id == principal.id,
                GuardianLink.status.in_([GuardianStatus.PENDING, GuardianStatus.ACTIVE]),
            )
        )
    ]
    return SharingOverview(
        therapist=therapist,
        categories=[
            CategoryState(category=c.value, share_by_default=defaults[c.value], shared_count=counts[c.value])
            for c in SharingCategory
        ],
        guardians=guardians,
        never_shared=["ai_conversations", "ai_memory", "drafts"],
    )


class DefaultIn(BaseModel):
    share_by_default: bool
    apply_to_existing: bool = False


@router.put("/defaults/{category}", response_model=SharingOverview)
def set_default(category: SharingCategory, body: DefaultIn, principal: ClientPrincipal, request: Request, db: DB):
    set_category_default(db, principal.id, category, body.share_by_default, body.apply_to_existing)
    audit(
        db,
        "sharing.default_changed",
        actor=principal,
        subject_user_id=principal.id,
        request=request,
        category=category.value,
        share=body.share_by_default,
        apply_to_existing=body.apply_to_existing,
    )
    db.commit()
    return overview(principal, db)


class SharedItem(BaseModel):
    resource_type: str
    id: uuid.UUID
    label: str
    kind: str
    shared_at: datetime | None
    created_at: datetime


@router.get("/shared-items", response_model=list[SharedItem])
def shared_items(principal: ClientPrincipal, db: DB):
    """Exactly what a connected therapist can currently see."""
    items: list[SharedItem] = []
    for e in db.scalars(select(JournalEntry).where(JournalEntry.client_id == principal.id, JournalEntry.is_shared)):
        items.append(
            SharedItem(
                resource_type="journal_entry",
                id=e.id,
                label=e.title or (e.body[:60] + ("…" if len(e.body) > 60 else "")),
                kind=e.kind,
                shared_at=e.shared_at,
                created_at=e.created_at,
            )
        )
    for m in db.scalars(select(MoodCheckIn).where(MoodCheckIn.client_id == principal.id, MoodCheckIn.is_shared)):
        items.append(
            SharedItem(
                resource_type="mood_checkin",
                id=m.id,
                label=m.mood,
                kind="mood_checkin",
                shared_at=m.shared_at,
                created_at=m.created_at,
            )
        )
    items.sort(key=lambda i: i.created_at, reverse=True)
    return items


class SharingEventOut(BaseModel):
    id: uuid.UUID
    action: str
    category: str | None
    resource_type: str | None
    resource_id: uuid.UUID | None
    detail: dict
    created_at: datetime


@router.get("/history", response_model=list[SharingEventOut])
def history(principal: ClientPrincipal, db: DB, limit: int = Query(100, ge=1, le=500)):
    rows = db.scalars(
        select(SharingEvent)
        .where(SharingEvent.client_id == principal.id)
        .order_by(SharingEvent.created_at.desc())
        .limit(limit)
    )
    return [SharingEventOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/revoke-all", response_model=Message)
def revoke_all(principal: RecentAuth, request: Request, db: DB):
    """Stop sharing everything from now on. Information a therapist already
    incorporated into their own clinical records is retained by law."""
    if principal.role != Role.CLIENT:
        raise forbidden()
    count = revoke_all_sharing(db, principal.id)
    audit(db, "sharing.revoked_all", actor=principal, subject_user_id=principal.id, request=request, items=count)
    db.commit()
    return {"message": f"Sharing stopped for {count} item(s). Everything is now private."}
