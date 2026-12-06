from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

import jwt
from pwdlib import PasswordHash

from app.config import Settings
from app.db.models import utcnow

password_hash = PasswordHash.recommended()
DUMMY_PASSWORD_HASH = password_hash.hash("nonexistent-user-verification")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, encoded: str) -> bool:
    try:
        return password_hash.verify(password, encoded)
    except (ValueError, TypeError):
        return False


def create_access_token(*, user_id: str, session_id: str, settings: Settings):
    if len(settings.jwt_secret_key) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    now = utcnow()
    expires_at = now + timedelta(minutes=settings.jwt_access_token_minutes)
    token = jwt.encode({
        "sub": user_id,
        "sid": session_id,
        "typ": "access",
        "iat": now,
        "exp": expires_at,
    }, settings.jwt_secret_key, algorithm="HS256")
    return token, expires_at


def decode_access_token(token: str, settings: Settings) -> dict:
    if len(settings.jwt_secret_key) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    return jwt.decode(token, settings.jwt_secret_key, algorithms=["HS256"], options={"require": ["exp", "sub", "sid", "typ"]})


def issue_refresh_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(48)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return raw, digest


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
