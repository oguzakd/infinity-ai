from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db.database import get_db
from app.db.models import AuthSession, User, utcnow
from app.core.security import decode_access_token

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthPrincipal:
    user: User
    session: AuthSession


def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthPrincipal:
    unauthorized = HTTPException(status_code=401, detail="Oturum açmanız gerekiyor.", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized
    try:
        payload = decode_access_token(credentials.credentials, settings)
    except (jwt.InvalidTokenError, RuntimeError):
        raise unauthorized
    if payload.get("typ") != "access":
        raise unauthorized
    session = db.get(AuthSession, payload.get("sid"))
    if not session or session.user_id != payload.get("sub") or session.revoked_at is not None or session.expires_at <= utcnow():
        raise unauthorized
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise unauthorized
    return AuthPrincipal(user=user, session=session)


CurrentPrincipal = Depends(get_current_principal)
