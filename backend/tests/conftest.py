import os
import re
import tempfile
import uuid
from datetime import date

# Configure the app for tests before it is imported.
_tmp = tempfile.mkdtemp(prefix="tether-test-")
os.environ["TETHER_ENVIRONMENT"] = "test"
os.environ.setdefault("TETHER_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["TETHER_TEMP_STORAGE_DIR"] = f"{_tmp}/audio"
os.environ["TETHER_AI_PROVIDER"] = "local"
os.environ["TETHER_TRANSCRIPTION_PROVIDER"] = "disabled"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import update  # noqa: E402

from app.core.rate_limit import limiter  # noqa: E402
from app.core.security import utcnow  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import TherapistProfile, User  # noqa: E402
from app.models.enums import VerificationStatus  # noqa: E402
from app.services import messaging  # noqa: E402

PASSWORD = "Calm-River-2026"
STAFF_PASSWORD = "Calm-River-2026-Staff"
API = "/api/v1"


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean():
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
    limiter.reset()
    messaging.outbox.clear()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def last_email_token(to: str, kind: str = "verify-email") -> str:
    for msg in reversed(messaging.outbox):
        if msg["channel"] == "email" and msg["to"] == to:
            m = re.search(rf"/{kind}\?token=([\w\-]+)", msg["body"])
            if m:
                return m.group(1)
    raise AssertionError(f"no {kind} email for {to}")


def last_sms_code(to: str) -> str:
    for msg in reversed(messaging.outbox):
        if msg["channel"] == "sms" and msg["to"] == to:
            return re.search(r"\b(\d{6})\b", msg["body"]).group(1)
    raise AssertionError(f"no sms for {to}")


class Actor:
    """A signed-in user driving the API through its own TestClient."""

    def __init__(self, http: TestClient, data: dict, email: str | None, password: str | None):
        self.http = http
        self.token = data["access_token"]
        self.user = data["user"]
        self.id = data["user"]["id"]
        self.email = email
        self.password = password

    @property
    def headers(self):
        return {"Authorization": f"Bearer {self.token}"}

    def get(self, path, **kw):
        return self.http.get(API + path, headers=self.headers, **kw)

    def post(self, path, json=None, **kw):
        return self.http.post(API + path, json=json, headers=self.headers, **kw)

    def put(self, path, json=None, **kw):
        return self.http.put(API + path, json=json, headers=self.headers, **kw)

    def patch(self, path, json=None, **kw):
        return self.http.patch(API + path, json=json, headers=self.headers, **kw)

    def delete(self, path, **kw):
        return self.http.delete(API + path, headers=self.headers, **kw)

    def reauth(self):
        r = self.post("/auth/reauth", {"password": self.password})
        assert r.status_code == 200, r.text
        self.token = r.json()["access_token"]


def new_http() -> TestClient:
    return TestClient(app)


def register(role="client", email=None, password=None, verify=True, dob=date(1995, 1, 1), name=None, **extra):
    http = new_http()
    password = password or (PASSWORD if role == "client" else STAFF_PASSWORD)
    body = {
        "role": role,
        "full_name": name or f"Test {role.title()}",
        "email": email,
        "password": password,
        "accept_terms": True,
        **extra,
    }
    if role == "client":
        body["date_of_birth"] = dob.isoformat()
    r = http.post(API + "/auth/register", json=body)
    assert r.status_code == 201, r.text
    actor = Actor(http, r.json(), email, password)
    if verify and email:
        token = last_email_token(email)
        assert http.post(API + "/auth/verify-email", json={"token": token}).status_code == 200
    return actor


def approve_therapist(user_id: str) -> None:
    with SessionLocal() as s:
        s.execute(
            update(TherapistProfile)
            .where(TherapistProfile.user_id == uuid.UUID(str(user_id)))
            .values(verification_status=VerificationStatus.APPROVED, reviewed_at=utcnow())
        )
        s.commit()


def connect_code(user_id: str) -> str:
    with SessionLocal() as s:
        return s.get(TherapistProfile, uuid.UUID(str(user_id))).connect_code


def make_admin(email="admin@example.com"):
    from app.core.security import hash_password

    with SessionLocal() as s:
        s.add(
            User(
                email=email,
                full_name="Admin",
                role="platform_admin",
                password_hash=hash_password(STAFF_PASSWORD),
                email_verified_at=utcnow(),
            )
        )
        s.commit()
    http = new_http()
    r = http.post(API + "/auth/login", json={"email": email, "password": STAFF_PASSWORD})
    assert r.status_code == 200, r.text
    return Actor(http, r.json(), email, STAFF_PASSWORD)


@pytest.fixture
def therapist():
    t = register("therapist", "meera@example.com", name="Dr Meera")
    approve_therapist(t.id)
    return t


@pytest.fixture
def other_therapist():
    t = register("therapist", "other@example.com", name="Dr Other")
    approve_therapist(t.id)
    return t


def connect(client_actor: Actor, therapist_actor: Actor) -> str:
    r = client_actor.post("/connections/request", {"connect_code": connect_code(therapist_actor.id)})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    r = therapist_actor.post(f"/therapist/connections/{cid}/accept")
    assert r.status_code == 200, r.text
    return cid


@pytest.fixture
def asha():
    return register("client", "asha@example.com", name="Asha")


@pytest.fixture
def connected(asha, therapist):
    connect(asha, therapist)
    return asha, therapist
