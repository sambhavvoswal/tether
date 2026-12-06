"""Support requests, routed to separate queues per requester role. The form
discourages sharing clinical details (the UI warns; the server also flags)."""

import re
import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from app.api.deps import DB, CurrentPrincipal, OptionalPrincipal, client_ip
from app.core.config import settings
from app.core.errors import bad_request
from app.core.rate_limit import limiter
from app.models import SupportRequest
from app.models.enums import Role, SupportCategory

router = APIRouter(prefix="/support", tags=["support"])

_QUEUES = {
    Role.CLIENT: "clients",
    Role.GUARDIAN: "clients",
    Role.THERAPIST: "therapists",
    Role.CLINIC_ADMIN: "administrators",
    Role.PLATFORM_ADMIN: "administrators",
}

# Words that suggest clinical detail is being shared in a support ticket.
_SENSITIVE = re.compile(
    r"\b(diagnos\w*|medication|suicid\w*|self[- ]?harm|depress\w*|trauma|abuse|therapy notes?|journal entry)\b"
    r"|आत्महत्या|दवा|डिप्रेशन",
    re.IGNORECASE,
)


class SupportIn(BaseModel):
    category: SupportCategory
    subject: str = Field(min_length=3, max_length=200)
    message: str = Field(min_length=10, max_length=4000)
    contact_email: EmailStr | None = None
    acknowledge_sensitive: bool = False


class SupportOut(BaseModel):
    id: uuid.UUID
    category: str
    subject: str
    message: str
    status: str
    staff_response: str | None
    created_at: datetime


class SupportInfo(BaseModel):
    support_email: str
    emergency_note: str


@router.get("/info", response_model=SupportInfo)
def info():
    return SupportInfo(
        support_email=settings.support_email,
        emergency_note="Support can't respond to emergencies. If you're in danger, call 112 or Tele-MANAS on 14416.",
    )


@router.post("", response_model=SupportOut, status_code=201)
def create(body: SupportIn, principal: OptionalPrincipal, request: Request, db: DB):
    limiter.hit(f"support:{client_ip(request)}", 10, 3600)
    if principal is None and not body.contact_email:
        raise bad_request("Please give an email address so we can reply.")
    if _SENSITIVE.search(f"{body.subject} {body.message}") and not body.acknowledge_sensitive:
        raise bad_request(
            "It looks like your message may include personal health details. Support staff don't need "
            "them to help — please remove them, or confirm you want to send it anyway.",
            code="sensitive_content",
        )
    r = SupportRequest(
        user_id=principal.id if principal else None,
        requester_role=principal.role if principal else "public",
        contact_email=body.contact_email or (principal.user.email if principal else None),
        category=body.category,
        subject=body.subject.strip(),
        message=body.message.strip(),
        queue=_QUEUES.get(Role(principal.role), "clients") if principal else "public",
    )
    db.add(r)
    db.commit()
    return SupportOut.model_validate(r, from_attributes=True)


@router.get("/mine", response_model=list[SupportOut])
def mine(principal: CurrentPrincipal, db: DB):
    rows = db.scalars(
        select(SupportRequest).where(SupportRequest.user_id == principal.id).order_by(SupportRequest.created_at.desc())
    )
    return [SupportOut.model_validate(r, from_attributes=True) for r in rows]
