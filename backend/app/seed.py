"""Development demo data. Never run in production (the CLI refuses)."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password, utcnow
from app.models import (
    ClientAssignment,
    ClientProfile,
    Clinic,
    ClinicMembership,
    JournalEntry,
    MoodCheckIn,
    TherapistProfile,
    TherapySession,
    User,
)
from app.models.enums import (
    AssignmentStatus,
    ClinicRole,
    Initiator,
    JournalKind,
    MembershipStatus,
    SessionStatus,
    VerificationStatus,
    Visibility,
)
from app.services.auth import new_connect_code
from app.services.sharing import apply_sharing

DEMO_PASSWORD = "Tether-demo-2026"
ACCOUNTS = {
    "admin": "admin@tether.example",
    "therapist": "therapist@tether.example",
    "client": "client@tether.example",
    "teen": "teen@tether.example",
    "clinic": "clinic@tether.example",
}


def _user(db, email, name, role, **kw) -> User:
    u = User(
        email=email,
        full_name=name,
        role=role,
        password_hash=hash_password(DEMO_PASSWORD),
        email_verified_at=utcnow(),
        **kw,
    )
    db.add(u)
    db.flush()
    return u


def seed_demo(db: Session) -> None:
    if db.scalar(select(User.id).where(User.email == ACCOUNTS["admin"])):
        print("Demo data already present.")
        return
    now = utcnow()
    _user(db, ACCOUNTS["admin"], "Platform Admin", "platform_admin")

    therapist = _user(db, ACCOUNTS["therapist"], "Dr. Meera Iyer", "therapist")
    db.add(
        TherapistProfile(
            user_id=therapist.id,
            professional_title="Clinical Psychologist",
            qualifications="M.Phil Clinical Psychology",
            registration_body="Rehabilitation Council of India",
            registration_number="RCI-A12345",
            years_experience=9,
            specialisations=["anxiety", "life transitions"],
            languages=["English", "Hindi"],
            verification_status=VerificationStatus.APPROVED,
            submitted_at=now,
            reviewed_at=now,
            connect_code=new_connect_code(),
        )
    )

    client = _user(db, ACCOUNTS["client"], "Asha Verma", "client")
    db.add(
        ClientProfile(
            user_id=client.id,
            preferred_name="Asha",
            date_of_birth=date(1995, 4, 12),
            privacy_reviewed_at=now,
            safety_info_acknowledged_at=now,
            onboarding_completed_at=now,
        )
    )
    teen = _user(db, ACCOUNTS["teen"], "Rohan Mehta", "client", language="hi")
    db.add(
        ClientProfile(
            user_id=teen.id,
            preferred_name="Rohan",
            date_of_birth=date(now.year - 16, 1, 5),
            privacy_reviewed_at=now,
            safety_info_acknowledged_at=now,
            onboarding_completed_at=now,
        )
    )

    clinic_admin = _user(db, ACCOUNTS["clinic"], "Kavita Rao", "clinic_admin")
    clinic = Clinic(name="Sukoon Wellness Clinic", city="Pune", created_by=clinic_admin.id)
    db.add(clinic)
    db.flush()
    db.add_all(
        [
            ClinicMembership(
                clinic_id=clinic.id, user_id=clinic_admin.id, role=ClinicRole.ADMIN, status=MembershipStatus.ACTIVE
            ),
            ClinicMembership(
                clinic_id=clinic.id,
                user_id=therapist.id,
                invited_email=therapist.email,
                role=ClinicRole.THERAPIST,
                status=MembershipStatus.ACTIVE,
            ),
        ]
    )

    a = ClientAssignment(
        client_id=client.id,
        therapist_id=therapist.id,
        status=AssignmentStatus.ACTIVE,
        initiated_by=Initiator.CLIENT,
        client_confirmed_at=now,
        therapist_confirmed_at=now,
        activated_at=now - timedelta(days=30),
        clinic_id=clinic.id,
    )
    db.add(a)
    db.flush()
    db.add_all(
        [
            TherapySession(
                assignment_id=a.id,
                therapist_id=therapist.id,
                client_id=client.id,
                session_at=now - timedelta(days=14),
                duration_minutes=50,
                status=SessionStatus.COMPLETED,
            ),
            TherapySession(
                assignment_id=a.id,
                therapist_id=therapist.id,
                client_id=client.id,
                session_at=now + timedelta(days=2),
                duration_minutes=50,
                status=SessionStatus.UPCOMING,
            ),
        ]
    )

    entries = [
        (
            12,
            "Work deadline",
            "The project deadline at work is making me anxious. I keep checking email late at "
            "night and sleep has been patchy.",
            Visibility.SHARED,
        ),
        (
            9,
            "Call with my sister",
            "Talked to my sister for an hour. Felt lighter afterwards. We laughed about old family trips.",
            Visibility.SHARED,
        ),
        (6, None, "Couldn't sleep again. Thinking about work and whether I'm good enough.", Visibility.PRIVATE),
        (
            3,
            "Walk in the park",
            "Went for a walk before work. Noticed the trees and felt calmer about the deadline.",
            Visibility.SHARED,
        ),
    ]
    for days_ago, title, body, vis in entries:
        e = JournalEntry(client_id=client.id, kind=JournalKind.JOURNAL, title=title, body=body, visibility=vis)
        db.add(e)
        db.flush()
        e.created_at = e.updated_at = now - timedelta(days=days_ago)
        apply_sharing(db, e)
    moods = [
        (13, "anxious", ["worried", "tired"], 4),
        (10, "low", ["tired"], 3),
        (8, "good", ["relieved"], 2),
        (5, "anxious", ["restless", "worried"], 4),
        (2, "okay", ["calm"], 2),
        (1, "good", ["hopeful"], 2),
    ]
    for days_ago, mood, emotions, intensity in moods:
        m = MoodCheckIn(
            client_id=client.id, mood=mood, emotions=emotions, intensity=intensity, visibility=Visibility.SHARED
        )
        db.add(m)
        db.flush()
        m.created_at = m.updated_at = now - timedelta(days=days_ago)
        apply_sharing(db, m)
    db.commit()
    print(f"Demo accounts (password: {DEMO_PASSWORD}):")
    for role, email in ACCOUNTS.items():
        print(f"  {role:10s} {email}")
