from __future__ import annotations

from pathlib import Path
import ipaddress
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.db.models import Organization, User


DEFAULT_DEMO_PASSWORDS = {
    "InfinityDemo2026!", "change-this-local-demo-password", "TestDemoPassword!",
    "password", "password123", "changeme", "change-me",
}


def _placeholder(value: str) -> bool:
    return any(marker in value.lower() for marker in ("replace", "change-me", "placeholder", "example", "development", "sample", "test-only"))


def validate_production_settings(settings: Settings) -> list[str]:
    """Return safe, non-secret production configuration errors for operator preflight."""
    errors: list[str] = []
    if settings.app_env.lower() != "production":
        errors.append("APP_ENV must be production")
    if len(settings.jwt_secret_key) < 32 or len(set(settings.jwt_secret_key)) < 12 or _placeholder(settings.jwt_secret_key):
        errors.append("JWT_SECRET_KEY must be a unique random secret of at least 32 characters")
    if (len(settings.demo_user_password) < 16 or settings.demo_user_password in DEFAULT_DEMO_PASSWORDS
            or _placeholder(settings.demo_user_password)):
        errors.append("DEMO_USER_PASSWORD must not use a shipped or sample password")
    if not settings.demo_mode:
        errors.append("DEMO_MODE must be enabled for this fictional demo deployment")
    if not settings.zero_cost_mode or settings.allow_paid_models:
        errors.append("Zero-cost mode must be enabled and paid models disabled")
    if settings.trackers_enabled and not settings.demo_mode:
        errors.append("TRACKERS_ENABLED requires DEMO_MODE")
    if settings.demo_event_triggers_enabled and not settings.demo_mode:
        errors.append("DEMO_EVENT_TRIGGERS_ENABLED requires DEMO_MODE")
    if settings.real_external_writes_enabled and not settings.real_external_writes_authorized:
        errors.append("Real external writes require explicit authorization")
    if settings.ai_provider == "groq" and not settings.groq_api_key:
        errors.append("The selected AI provider is missing its server-side credential")
    if settings.ai_provider == "gemini" and (not settings.gemini_api_key or not settings.gemini_free_tier_confirmed):
        errors.append("Gemini requires a credential and explicit free-tier confirmation")
    if settings.ai_provider == "openrouter" and not settings.openrouter_api_key:
        errors.append("The selected AI provider is missing its server-side credential")
    if settings.ai_provider == "ollama" and not settings.ollama_enabled:
        errors.append("Ollama must be explicitly enabled when selected")

    origins = settings.allowed_origins
    if not settings.public_frontend_origin or not settings.public_api_base_url:
        errors.append("PUBLIC_FRONTEND_ORIGIN and PUBLIC_API_BASE_URL must be configured")
    for name, value in (("PUBLIC_FRONTEND_ORIGIN", settings.public_frontend_origin),
                        ("PUBLIC_API_BASE_URL", settings.public_api_base_url)):
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.netloc or parsed.path not in {"", "/"}:
            errors.append(f"{name} must be an HTTPS origin without a path")
    if settings.public_frontend_origin not in origins:
        errors.append("CORS_ORIGINS must include PUBLIC_FRONTEND_ORIGIN exactly")
    if not origins or any("*" in origin for origin in origins) or any(urlsplit(origin).scheme != "https" or not urlsplit(origin).netloc for origin in origins):
        errors.append("CORS_ORIGINS must contain explicit HTTPS origins only")
    if not settings.allowed_hosts or any("*" in host for host in settings.allowed_hosts):
        errors.append("TRUSTED_HOSTS must contain explicit public hostnames")
    hosts = {host.lower() for host in settings.allowed_hosts}
    required_hosts = {parsed.hostname.lower() for parsed in
                      (urlsplit(settings.public_frontend_origin), urlsplit(settings.public_api_base_url))
                      if parsed.hostname}
    if not required_hosts.issubset(hosts):
        errors.append("TRUSTED_HOSTS must include the configured public frontend and API hostnames")
    if not settings.trusted_proxy_networks:
        errors.append("TRUSTED_PROXY_CIDRS must explicitly identify the reverse proxy")
    else:
        for network in settings.trusted_proxy_networks:
            try:
                ipaddress.ip_network(network, strict=False)
            except ValueError:
                errors.append("TRUSTED_PROXY_CIDRS contains an invalid network")
                break
    if len(settings.local_diagnostics_token) < 32 or len(set(settings.local_diagnostics_token)) < 12 or _placeholder(settings.local_diagnostics_token):
        errors.append("LOCAL_DIAGNOSTICS_TOKEN must be a unique random secret of at least 32 characters")
    if len(settings.local_shutdown_token) < 32 or len(set(settings.local_shutdown_token)) < 12 or _placeholder(settings.local_shutdown_token):
        errors.append("LOCAL_SHUTDOWN_TOKEN must be a unique random secret of at least 32 characters")
    if len({settings.jwt_secret_key, settings.local_diagnostics_token, settings.local_shutdown_token}) != 3:
        errors.append("JWT, diagnostics, and shutdown secrets must be different values")

    db_url = settings.database_url
    if not db_url.startswith("sqlite:///") or not Path(db_url.removeprefix("sqlite:///")).is_absolute():
        errors.append("DATABASE_URL must use an absolute SQLite path")
    else:
        database = Path(db_url.removeprefix("sqlite:///"))
        if not database.parent.is_dir() or not _writable_directory(database.parent):
            errors.append("The configured private database directory must exist and be writable")
        if not database.is_file():
            errors.append("The configured SQLite database file must already exist")

    if not Path(settings.report_storage_path).is_absolute():
        errors.append("REPORT_STORAGE_PATH must be an absolute private path")
    elif not Path(settings.report_storage_path).is_dir() or not _writable_directory(Path(settings.report_storage_path)):
        errors.append("The configured private report directory must exist and be writable")
    return errors


def _writable_directory(path: Path) -> bool:
    # os.access is useful for preflight but does not guarantee service-account ACLs;
    # the Windows service identity still needs an operator-side write check.
    import os
    return os.access(path, os.W_OK)


def unrotated_demo_users(db: Session) -> list[tuple[str, str]]:
    rows = db.execute(select(Organization.code, User.email).join(User, User.organization_id == Organization.id)
                      .where(Organization.is_demo.is_(True), User.is_active.is_(True),
                             User.password_rotated_at.is_(None))
                      .order_by(Organization.code, User.email)).all()
    return [(code, email) for code, email in rows]
