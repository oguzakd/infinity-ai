import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api import actions, agents, auth, chat, conversations, crm, dashboard, erp, fleet, knowledge, mail, notifications, reports, reminders, voice
from app.config import Settings, get_settings
from app.deployment_validation import unrotated_demo_users, validate_production_settings
from app.db.database import get_db
from app.db.models import Organization, ProviderUsageEvent, VoiceUsageEvent
from app.providers.dependencies import get_provider_router
from app.services.events import event_connections
from app.services.tracker import scan_notifications
from app.db.database import SessionLocal

settings = get_settings()
logger = logging.getLogger("infinity.tracker")


def should_run_tracker(config) -> bool:
    return bool(config.trackers_enabled and config.demo_mode and config.app_env in {"development", "production"})


async def _tracker_worker() -> None:
    while True:
        try:
            with SessionLocal() as db:
                organization_ids = db.scalars(select(Organization.id).where(Organization.is_demo.is_(True))).all()
                created = [event for organization_id in organization_ids
                           for event in scan_notifications(db, organization_id)]
            for event in created:
                payload = {key: value for key, value in event.items() if key not in {"organization_id", "user_id"}}
                await event_connections.publish_user(event["user_id"], event["organization_id"],
                    {"type": "new_notification", "notification": payload})
        except Exception:
            logger.exception("deterministic_tracker_scan_failed")
        await asyncio.sleep(settings.tracker_scan_interval_seconds)


@asynccontextmanager
async def lifespan(_app):
    tracker_task = None
    if settings.app_env == "production":
        errors = validate_production_settings(settings)
        if errors:
            raise RuntimeError("Production preflight failed: " + "; ".join(errors))
        with SessionLocal() as db:
            pending = unrotated_demo_users(db)
        if pending:
            raise RuntimeError(f"Production startup blocked: {len(pending)} active demo account(s) still require individual password rotation")
    if should_run_tracker(settings):
        tracker_task = asyncio.create_task(_tracker_worker(), name="infinity-demo-tracker")
    try:
        yield
    finally:
        if tracker_task:
            tracker_task.cancel()
            try: await tracker_task
            except asyncio.CancelledError: pass


app = FastAPI(title=settings.app_name, version="0.3.0", debug=False, lifespan=lifespan,
              docs_url=None if settings.app_env == "production" else "/docs",
              redoc_url=None if settings.app_env == "production" else "/redoc",
              openapi_url=None if settings.app_env == "production" else "/openapi.json")
from starlette.middleware.trustedhost import TrustedHostMiddleware
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "Authorization", "X-Diagnostics-Token"],
)

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(crm.router)
app.include_router(dashboard.router)
app.include_router(erp.router)
app.include_router(mail.router)
app.include_router(fleet.router)
app.include_router(actions.router)
app.include_router(agents.router)
app.include_router(notifications.router)
app.include_router(reports.router)
app.include_router(knowledge.router)
app.include_router(voice.router)
app.include_router(reminders.router)


@app.post("/internal/maintenance/shutdown")
async def request_local_shutdown(request: Request, config: Settings = Depends(get_settings)) -> dict[str, str]:
    peer = request.client.host if request.client else ""
    if peer not in {"127.0.0.1", "::1", "localhost"} and not (config.app_env == "test" and peer == "testclient"):
        raise HTTPException(status_code=404, detail="Not found")
    import hmac
    if not config.local_shutdown_token or not hmac.compare_digest(
        request.headers.get("x-local-shutdown-token", ""), config.local_shutdown_token
    ):
        raise HTTPException(status_code=404, detail="Not found")
    callback = getattr(request.app.state, "request_shutdown", None)
    if not callable(callback):
        raise HTTPException(status_code=503, detail="Graceful shutdown is unavailable in this runner")
    callback()
    return {"status": "shutdown_requested"}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "infinity-ai-api", "environment": settings.app_env}


@app.get("/api/v1/health")
async def public_health() -> dict[str, str]:
    # Minimal public readiness response for the Flutter status screen.
    return {"status": "ok"}


@app.get("/api/v1/providers/diagnostics")
async def provider_diagnostics(request: Request, db: Session = Depends(get_db)) -> dict:
    peer = request.client.host if request.client else ""
    if peer not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        raise HTTPException(status_code=403, detail="Yerel tanılama yalnızca bu bilgisayardan kullanılabilir.")
    if settings.local_diagnostics_token:
        supplied = request.headers.get("x-diagnostics-token", "")
        if supplied != settings.local_diagnostics_token:
            raise HTTPException(status_code=403, detail="Tanılama yetkilendirmesi gerekli.")
    router = get_provider_router()
    events = db.scalars(select(ProviderUsageEvent).order_by(ProviderUsageEvent.created_at.desc()).limit(20)).all()
    recent = [{"correlation_id": event.correlation_id, "provider": event.provider, "model": event.model,
               "status": event.status, "category": event.category, "error_code": event.error_code,
               "http_status": event.http_status, "duration_ms": event.duration_ms,
               "prompt_tokens": event.prompt_tokens, "completion_tokens": event.completion_tokens,
               "total_tokens": event.total_tokens, "tool_iterations": event.tool_iterations,
               "retry_after_seconds": float(event.retry_after_seconds) if event.retry_after_seconds is not None else None,
               "rate_limit": event.rate_limit, "failure_stage": event.failure_stage,
               "created_at": event.created_at.isoformat()} for event in events]
    voice_events = db.scalars(select(VoiceUsageEvent).order_by(VoiceUsageEvent.created_at.desc()).limit(10)).all()
    return {"providers": await router.health(), "zero_cost_mode": settings.zero_cost_mode,
            "fallback_order": router.candidates(), "openrouter_automatic_fallback": settings.openrouter_fallback_enabled,
            "recent_usage_events": recent,
            "recent_voice_usage_events": [{"provider": row.provider, "model": row.model,
                "status": row.status, "category": row.category, "duration_ms": row.duration_ms,
                "audio_seconds": row.audio_seconds, "file_bytes": row.file_bytes,
                "created_at": row.created_at.isoformat()} for row in voice_events]}
