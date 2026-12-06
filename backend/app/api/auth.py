from __future__ import annotations

from datetime import timedelta
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.core.auth import AuthPrincipal, get_current_principal
from app.core.security import (
    DUMMY_PASSWORD_HASH, create_access_token, hash_refresh_token, issue_refresh_token, verify_password,
)
from app.core.login_limiter import LoginRateLimiter, account_key, client_address
from app.db.database import get_db
from app.db.models import AuthSession, User, utcnow

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@lru_cache(maxsize=8)
def _login_limiter(window: int, source_limit: int, account_limit: int, max_buckets: int) -> LoginRateLimiter:
    return LoginRateLimiter(window_seconds=window, source_limit=source_limit,
                            account_limit=account_limit, max_buckets=max_buckets)


class LoginInput(BaseModel):
    email: str = Field(min_length=5, max_length=240)
    password: str = Field(min_length=1, max_length=200)

    @field_validator("email")
    @classmethod
    def valid_email_shape(cls, value: str) -> str:
        value = value.strip().lower()
        if value.count("@") != 1 or "." not in value.rsplit("@", 1)[-1]:
            raise ValueError("Geçerli bir e-posta adresi yazın.")
        return value


class RefreshInput(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=200)


def user_view(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role.value,
        "organization_id": user.organization_id,
        "department_id": user.department_id,
    }


def token_view(user: User, session_id: str, raw_refresh: str, settings: Settings) -> dict:
    access, access_expires = create_access_token(user_id=user.id, session_id=session_id, settings=settings)
    return {
        "access_token": access,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_at": access_expires.isoformat() + "Z",
        "user": user_view(user),
    }


@router.post("/login")
def login(body: LoginInput, request: Request, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings)) -> dict:
    limiter = _login_limiter(settings.login_rate_limit_window_seconds,
                              settings.login_rate_limit_source_failures,
                              settings.login_rate_limit_account_failures,
                              settings.login_rate_limit_max_buckets)
    digest = account_key(body.email, settings.jwt_secret_key or settings.app_name)
    source = client_address(request, settings.trusted_proxy_networks)
    limit = limiter.check(source, digest)
    if limit.limited:
        raise HTTPException(status_code=429, detail="Çok fazla başarısız giriş denemesi. Bir süre sonra yeniden deneyin.",
                            headers={"Retry-After": str(limit.retry_after)})
    user = db.scalar(select(User).where(User.email == body.email))
    # Use the password hash verifier for an unknown address as well; don't reveal which field failed.
    valid_password = verify_password(body.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if not user or not user.is_active or not valid_password:
        limiter.failure(source, digest)
        raise HTTPException(status_code=401, detail="E-posta veya parola hatalı.")
    limiter.success(digest)
    raw_refresh, digest = issue_refresh_token()
    session = AuthSession(
        user_id=user.id,
        refresh_token_hash=digest,
        expires_at=utcnow() + timedelta(days=settings.jwt_refresh_token_days),
    )
    db.add(session)
    db.flush()
    response = token_view(user, session.id, raw_refresh, settings)
    db.commit()
    return response


@router.post("/refresh")
def refresh(body: RefreshInput, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    now = utcnow()
    session = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_refresh_token(body.refresh_token)))
    if not session or session.revoked_at is not None or session.expires_at <= now:
        raise HTTPException(status_code=401, detail="Yenileme oturumu geçersiz veya süresi dolmuş.")
    user = db.get(User, session.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Kullanıcı hesabı etkin değil.")
    raw_refresh, digest = issue_refresh_token()
    replacement = AuthSession(
        user_id=user.id,
        refresh_token_hash=digest,
        expires_at=now + timedelta(days=settings.jwt_refresh_token_days),
    )
    db.add(replacement)
    db.flush()
    changed = db.execute(update(AuthSession).where(
        AuthSession.id == session.id,
        AuthSession.revoked_at.is_(None),
        AuthSession.expires_at > now,
    ).values(revoked_at=now, replaced_by_id=replacement.id).execution_options(synchronize_session=False)).rowcount
    if changed != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Yenileme oturumu daha önce kullanılmış.")
    response = token_view(user, replacement.id, raw_refresh, settings)
    db.commit()
    return response


@router.post("/logout", status_code=204)
def logout(principal: AuthPrincipal = Depends(get_current_principal), db: Session = Depends(get_db)) -> None:
    session = db.get(AuthSession, principal.session.id)
    if session and session.revoked_at is None:
        session.revoked_at = utcnow()
        db.commit()


@router.get("/me")
def me(principal: AuthPrincipal = Depends(get_current_principal)) -> dict:
    return user_view(principal.user)
