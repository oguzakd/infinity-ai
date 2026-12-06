from types import SimpleNamespace
import secrets

from sqlalchemy import select
import pytest

from app.config import Settings, get_settings
from app.core.login_limiter import LoginRateLimiter, account_key, client_address
from app.core.security import hash_password, hash_refresh_token, verify_password
from app.db.models import AuditLog, AuthSession, Organization, User, utcnow
from app.deployment_validation import unrotated_demo_users, validate_production_settings
from app.main import app, should_run_tracker
from app.operator_cli import rotate_demo_password


def test_limiter_is_bounded_and_expires_failures():
    now = [0.0]
    limiter = LoginRateLimiter(window_seconds=30, source_limit=2, account_limit=1,
                               max_buckets=3, clock=lambda: now[0])
    assert not limiter.check("192.0.2.1", "acct").limited
    limiter.failure("192.0.2.1", "acct")
    assert limiter.check("203.0.113.5", "acct").limited
    assert limiter.check("192.0.2.1", "other").limited is False
    limiter.failure("192.0.2.1", "other")
    assert limiter.check("192.0.2.1", "other").limited
    now[0] = 31.0
    assert limiter.check("192.0.2.1", "other").limited is False
    for index in range(20):
        limiter.failure(f"source-{index}", f"account-{index}")
    assert len(limiter._buckets) <= 3


def test_proxy_address_is_used_only_for_configured_peer():
    forged = SimpleNamespace(client=SimpleNamespace(host="198.51.100.8"),
                             headers={"x-forwarded-for": "203.0.113.7"})
    assert client_address(forged, ["127.0.0.1/32"]) == "198.51.100.8"
    trusted = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"),
                              headers={"x-forwarded-for": "203.0.113.7"})
    assert client_address(trusted, ["127.0.0.1/32"]) == "203.0.113.7"
    trusted.headers["x-forwarded-for"] = "203.0.113.7, 198.51.100.8"
    assert client_address(trusted, ["127.0.0.1/32"]) == "127.0.0.1"


def test_login_api_returns_bounded_retry_after(client, test_settings):
    limiter_settings = Settings(_env_file=None, **{
        **test_settings.model_dump(), "login_rate_limit_source_failures": 2,
        "login_rate_limit_account_failures": 2,
    })
    app.dependency_overrides[get_settings] = lambda: limiter_settings
    body = {"email": "limiter-probe@infinity.demo", "password": "wrong"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    assert client.post("/api/v1/auth/login", json=body).status_code == 401
    response = client.post("/api/v1/auth/login", json=body)
    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 300


def test_operator_password_rotation_scopes_user_revokes_sessions_and_audits(db, test_settings):
    org = db.scalar(select(Organization).where(Organization.is_demo.is_(True)))
    user = db.scalar(select(User).where(User.organization_id == org.id, User.email == "rep.001@infinity.demo"))
    pending_before = len(unrotated_demo_users(db))
    session = AuthSession(user_id=user.id, refresh_token_hash=hash_refresh_token("r" * 48),
                          expires_at=utcnow())
    db.add(session)
    db.commit()

    new_password = "R0tated-Private-2026-Rep001!"
    revoked = rotate_demo_password(db, organization_code=org.code, email=user.email,
                                   password=new_password, settings=test_settings)
    db.refresh(user)
    db.refresh(session)
    assert revoked >= 1
    assert verify_password(new_password, user.password_hash)
    assert user.password_rotated_at is not None
    assert session.revoked_at is not None
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "operator.demo_password_rotated",
                                             AuditLog.entity_id == user.id))
    assert audit and new_password not in str(audit.details)
    assert len(unrotated_demo_users(db)) == pending_before - 1


def test_password_rotation_rejects_wrong_scope_and_reused_password(db, test_settings):
    org = db.scalar(select(Organization).where(Organization.is_demo.is_(True)))
    target = db.scalar(select(User).where(User.organization_id == org.id, User.email == "rep.001@infinity.demo"))
    other = db.scalar(select(User).where(User.organization_id == org.id,
                                         User.email == "rep.002@infinity.demo", User.is_active.is_(True)))
    other.password_hash = hash_password("Existing-Unique-2026-Rep002!")
    db.commit()
    with pytest.raises(ValueError, match="organization scope"):
        rotate_demo_password(db, organization_code="wrong-org", email="rep.001@infinity.demo",
                             password="R0tated-Private-2026-Unique!", settings=test_settings)
    with pytest.raises(ValueError, match="distinct"):
        rotate_demo_password(db, organization_code=org.code, email="rep.001@infinity.demo",
                             password="Existing-Unique-2026-Rep002!", settings=test_settings)


def test_production_preflight_rejects_unsafe_and_accepts_complete_settings(tmp_path):
    database = tmp_path / "data" / "infinity.sqlite3"
    database.parent.mkdir()
    database.touch()
    reports = tmp_path / "reports"
    reports.mkdir()
    config = Settings(_env_file=None, app_env="production", demo_mode=True,
                      jwt_secret_key=secrets.token_urlsafe(48), demo_user_password="D3moSeed-Private-2026!",
                      zero_cost_mode=True, allow_paid_models=False, ai_provider="mock",
                      cors_origins="https://demo.example.org", public_frontend_origin="https://demo.example.org",
                      public_api_base_url="https://demo.example.org", trusted_hosts="demo.example.org",
                      trusted_proxy_cidrs="127.0.0.1/32,::1/128",
                      local_diagnostics_token=secrets.token_urlsafe(48),
                      local_shutdown_token=secrets.token_urlsafe(48),
                      database_url=f"sqlite:///{database}", report_storage_path=str(reports))
    assert validate_production_settings(config) == []
    unsafe = Settings(_env_file=None, **{**config.model_dump(), "jwt_secret_key": "change-me"})
    assert any("JWT_SECRET_KEY" in error for error in validate_production_settings(unsafe))
    blocked_cases = [
        ({"demo_user_password": "InfinityDemo2026!"}, "DEMO_USER_PASSWORD"),
        ({"allow_paid_models": True}, "paid models"),
        ({"real_external_writes_enabled": True}, "explicit authorization"),
        ({"app_env": "development"}, "APP_ENV"),
        ({"report_storage_path": str(tmp_path / "missing-reports")}, "private report directory"),
        ({"public_api_base_url": ""}, "PUBLIC_FRONTEND_ORIGIN and PUBLIC_API_BASE_URL"),
        ({"trusted_proxy_cidrs": "not-a-network"}, "invalid network"),
    ]
    for changes, expected in blocked_cases:
        candidate = Settings(_env_file=None, **{**config.model_dump(), **changes})
        assert any(expected in error for error in validate_production_settings(candidate))


def test_tracker_requires_explicit_demo_configuration():
    assert should_run_tracker(Settings(_env_file=None, app_env="production", demo_mode=True,
                                       trackers_enabled=True))
    assert not should_run_tracker(Settings(_env_file=None, app_env="production", demo_mode=False,
                                           trackers_enabled=True))


def test_production_demo_event_requires_explicit_enablement(client, test_settings):
    login = client.post("/api/v1/auth/login", json={
        "email": "ceo@infinity.demo", "password": "TestDemoPassword!",
    })
    assert login.status_code == 200
    config = Settings(_env_file=None, **{**test_settings.model_dump(), "app_env": "production",
                                        "demo_event_triggers_enabled": False})
    app.dependency_overrides[get_settings] = lambda: config
    response = client.post("/api/v1/demo/events/critical_stock",
                           headers={"Authorization": f"Bearer {login.json()['access_token']}"}, json={})
    assert response.status_code == 404
    assert not should_run_tracker(Settings(_env_file=None, app_env="test", demo_mode=True,
                                           trackers_enabled=True))


def test_shutdown_endpoint_is_loopback_token_gated(client, test_settings):
    token = secrets.token_urlsafe(48)
    config = Settings(_env_file=None, **{**test_settings.model_dump(), "local_shutdown_token": token})
    app.dependency_overrides[get_settings] = lambda: config
    requested = []
    old = getattr(app.state, "request_shutdown", None)
    app.state.request_shutdown = lambda: requested.append(True)
    try:
        assert client.post("/internal/maintenance/shutdown").status_code == 404
        result = client.post("/internal/maintenance/shutdown",
                             headers={"X-Local-Shutdown-Token": token})
        assert result.status_code == 200
        assert requested == [True]
    finally:
        if old is None:
            delattr(app.state, "request_shutdown")
        else:
            app.state.request_shutdown = old
