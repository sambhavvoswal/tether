"""Symmetric encryption helpers for data at rest.

Sensitive free text (journal bodies, AI messages, clinical notes, ...) is
encrypted at the application layer with Fernet (AES-128-CBC + HMAC-SHA256)
before it reaches the database, in addition to any disk-level encryption the
managed database provides. Keys are rotated by listing the new key first in
``TETHER_DATA_ENCRYPTION_KEY`` separated by commas: the first key encrypts and
all keys are tried when decrypting.
"""

import hashlib
import hmac
import secrets
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.core.config import settings


@lru_cache
def _fernet() -> MultiFernet:
    keys = [k.strip() for k in settings.data_encryption_key.split(",") if k.strip()]
    if not keys:
        raise RuntimeError("No data encryption key configured")
    return MultiFernet([Fernet(k.encode()) for k in keys])


def encrypt_bytes(data: bytes) -> bytes:
    return _fernet().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    return _fernet().decrypt(token)


def encrypt_str(value: str) -> str:
    return encrypt_bytes(value.encode("utf-8")).decode("ascii")


def decrypt_str(token: str) -> str:
    try:
        return decrypt_bytes(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:  # pragma: no cover - indicates key misconfiguration
        raise RuntimeError("Unable to decrypt stored value: check the encryption key") from exc


def hash_token(token: str) -> str:
    """Keyed hash for storing one-time tokens (reset links, OTPs, refresh tokens)."""
    return hmac.new(settings.secret_key.encode(), token.encode(), hashlib.sha256).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def new_numeric_code(digits: int = 6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(digits))
