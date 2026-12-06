"""Resource-level authorisation helpers.

Every route that touches client data goes through these functions. They
return 404 for both "does not exist" and "not yours", so a therapist cannot
learn anything (or reach another therapist's client) by changing an ID.
"""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import not_found
from app.models import ClientAssignment, ClientProfile
from app.models.enums import AssignmentStatus


def active_assignment_for_therapist(db: Session, therapist_id: uuid.UUID, client_id: uuid.UUID) -> ClientAssignment:
    """The ACTIVE assignment between this therapist and client, or 404.

    Shared client content is only reachable through an ACTIVE assignment. As
    soon as a client asks to disconnect, access to their shared content stops.
    """
    assignment = db.scalar(
        select(ClientAssignment).where(
            ClientAssignment.therapist_id == therapist_id,
            ClientAssignment.client_id == client_id,
            ClientAssignment.status == AssignmentStatus.ACTIVE,
        )
    )
    if assignment is None:
        raise not_found("Client")
    return assignment


def any_assignment_for_therapist(db: Session, therapist_id: uuid.UUID, client_id: uuid.UUID) -> ClientAssignment:
    """Most recent assignment of any non-pending status — used for the
    therapist's own clinical records, which are retained after disconnection."""
    assignment = db.scalar(
        select(ClientAssignment)
        .where(
            ClientAssignment.therapist_id == therapist_id,
            ClientAssignment.client_id == client_id,
            ClientAssignment.activated_at.is_not(None),
        )
        .order_by(ClientAssignment.activated_at.desc())
    )
    if assignment is None:
        raise not_found("Client")
    return assignment


def get_owned(db: Session, model, item_id: uuid.UUID, client_id: uuid.UUID):
    item = db.get(model, item_id)
    if item is None or item.client_id != client_id:
        raise not_found()
    return item


def age_on(dob: date, today: date | None = None) -> int:
    today = today or date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def is_minor(profile: ClientProfile | None) -> bool:
    if profile is None or profile.date_of_birth is None:
        return False
    return age_on(profile.date_of_birth) < settings.adult_age
