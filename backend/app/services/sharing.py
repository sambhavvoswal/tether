"""Consent: category defaults, per-entry overrides and sharing history.

Everything is private by default. An item is shared with the client's active
therapist only when the client chose SHARED for that item, or left it on
INHERIT while the category default is "share". The effective state is
materialised in ``is_shared`` so every therapist query can filter on it in
the database.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.models import ClientAssignment, JournalEntry, MoodCheckIn, SharingEvent, SharingPreference
from app.models.enums import (
    JOURNAL_KIND_CATEGORY,
    AssignmentStatus,
    JournalKind,
    NotificationKind,
    SharingCategory,
    Visibility,
)
from app.services.notifications import notify


def category_defaults(db: Session, client_id: uuid.UUID) -> dict[str, bool]:
    prefs = {c.value: False for c in SharingCategory}
    for pref in db.scalars(select(SharingPreference).where(SharingPreference.client_id == client_id)):
        prefs[pref.category] = pref.share_by_default
    return prefs


def category_of(item: JournalEntry | MoodCheckIn) -> SharingCategory:
    if isinstance(item, MoodCheckIn):
        return SharingCategory.MOOD_CHECKIN
    return JOURNAL_KIND_CATEGORY[JournalKind(item.kind)]


def resource_type_of(item: JournalEntry | MoodCheckIn) -> str:
    return "mood_checkin" if isinstance(item, MoodCheckIn) else "journal_entry"


def effective_shared(item: JournalEntry | MoodCheckIn, defaults: dict[str, bool]) -> bool:
    if isinstance(item, JournalEntry) and item.is_draft:
        return False  # drafts are never shared
    if item.visibility == Visibility.SHARED:
        return True
    if item.visibility == Visibility.PRIVATE:
        return False
    return defaults.get(category_of(item).value, False)


def active_therapist_id(db: Session, client_id: uuid.UUID) -> uuid.UUID | None:
    return db.scalar(
        select(ClientAssignment.therapist_id).where(
            ClientAssignment.client_id == client_id,
            ClientAssignment.status == AssignmentStatus.ACTIVE,
        )
    )


def apply_sharing(
    db: Session,
    item: JournalEntry | MoodCheckIn,
    defaults: dict[str, bool] | None = None,
    *,
    reason: str = "entry",
) -> None:
    """Recompute ``is_shared`` for one item, log the change and notify the therapist."""
    if defaults is None:
        defaults = category_defaults(db, item.client_id)
    new_state = effective_shared(item, defaults)
    if new_state == item.is_shared:
        return
    item.is_shared = new_state
    if new_state:
        item.shared_at = utcnow()
    db.flush()
    db.add(
        SharingEvent(
            client_id=item.client_id,
            action="shared" if new_state else "unshared",
            category=category_of(item).value,
            resource_type=resource_type_of(item),
            resource_id=item.id,
            detail={"reason": reason},
        )
    )
    if new_state:
        therapist_id = active_therapist_id(db, item.client_id)
        if therapist_id is not None:
            notify(
                db,
                therapist_id,
                NotificationKind.NEW_SHARED_ENTRY,
                link=f"/therapist/clients/{item.client_id}",
            )


def set_category_default(
    db: Session,
    client_id: uuid.UUID,
    category: SharingCategory,
    share: bool,
    apply_to_existing: bool,
) -> None:
    """Change a category default.

    With ``apply_to_existing`` false, entries currently following the default
    are pinned to their current state first, so the change only affects
    entries written from now on.
    """
    pref = db.scalar(
        select(SharingPreference).where(
            SharingPreference.client_id == client_id, SharingPreference.category == category
        )
    )
    old = pref.share_by_default if pref else False
    if old == share:
        return
    items = _items_in_category(db, client_id, category)
    if not apply_to_existing:
        for item in items:
            if item.visibility == Visibility.INHERIT:
                item.visibility = Visibility.SHARED if item.is_shared else Visibility.PRIVATE
    if pref is None:
        pref = SharingPreference(client_id=client_id, category=category, share_by_default=share)
        db.add(pref)
    else:
        pref.share_by_default = share
    db.flush()
    db.add(
        SharingEvent(
            client_id=client_id,
            action="default_shared" if share else "default_private",
            category=category.value,
            detail={"apply_to_existing": apply_to_existing},
        )
    )
    defaults = category_defaults(db, client_id)
    for item in items:
        apply_sharing(db, item, defaults, reason="category_default")


def _items_in_category(db: Session, client_id: uuid.UUID, category: SharingCategory):
    if category == SharingCategory.MOOD_CHECKIN:
        return list(db.scalars(select(MoodCheckIn).where(MoodCheckIn.client_id == client_id)))
    kinds = [k.value for k, c in JOURNAL_KIND_CATEGORY.items() if c == category]
    return list(
        db.scalars(select(JournalEntry).where(JournalEntry.client_id == client_id, JournalEntry.kind.in_(kinds)))
    )


def revoke_all_sharing(db: Session, client_id: uuid.UUID) -> int:
    """Make everything private and reset every category default (client-initiated)."""
    count = sum(
        len(list(db.scalars(select(model.id).where(model.client_id == client_id, model.is_shared))))
        for model in (JournalEntry, MoodCheckIn)
    )
    for category in SharingCategory:
        set_category_default(db, client_id, category, False, apply_to_existing=True)
    defaults = category_defaults(db, client_id)
    for model in (JournalEntry, MoodCheckIn):
        for item in db.scalars(select(model).where(model.client_id == client_id)):
            item.visibility = Visibility.PRIVATE
            apply_sharing(db, item, defaults, reason="revoke_all")
    return count
