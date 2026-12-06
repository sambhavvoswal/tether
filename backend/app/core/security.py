"""Password hashing and JWT access tokens."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import settings

_hasher = PasswordHasher()
ALGORITHM = "HS256"

# A hash of a random password, used to keep login timing constant when the
# account does not exist.
_DUMMY_HASH = _hasher.hash("tether-dummy-password-for-timing")


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(
    user_id: uuid.UUID,
    role: str,
    session_id: uuid.UUID,
    reauth_at: datetime | None = None,
    mfa: bool = False,
) -> str:
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "role": role,
        "sid": str(session_id),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_minutes)).timestamp()),
        "typ": "access",
        "mfa": mfa,
    }
    if reauth_at is not None:
        payload["reauth_at"] = int(reauth_at.timestamp())
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(
        token,
        settings.secret_key,
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub", "sid", "typ"]},
    )
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


def password_problems(password: str, staff: bool) -> list[str]:
    """Return human-readable reasons a password is too weak (empty if acceptable)."""
    problems: list[str] = []
    min_len = settings.min_password_length_staff if staff else settings.min_password_length_client
    if len(password) < min_len:
        problems.append(f"Password must be at least {min_len} characters long.")
    if len(password) > 256:
        problems.append("Password must be at most 256 characters long.")
    classes = sum(
        [
            any(c.islower() for c in password),
            any(c.isupper() for c in password),
            any(c.isdigit() for c in password),
            any(not c.isalnum() for c in password),
        ]
    )
    if classes < 2:
        problems.append("Use a mix of letters, numbers or symbols.")
    return problems
