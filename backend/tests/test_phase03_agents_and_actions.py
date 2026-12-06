from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func

from app.agents.business_tools import BUSINESS_TOOLS
from app.agents.registry import AGENTS, select_candidate_agents
from app.agents.runtime import build_request_tools
from app.core.auth import AuthPrincipal
from app.db.models import AgentExecution, AuditLog, AuthSession, EmailMessage, SalesTask, ToolExecution, User
from app.providers.openai_compatible import OpenAICompatibleProvider


def _principal(db, email="rep.001@infinity.demo"):
    user = db.scalar(select(User).where(User.email == email))
    session = db.scalar(select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.created_at.desc()))
    return AuthPrincipal(user=user, session=session)


def _execution(db, principal):
    row = AgentExecution(organization_id=principal.user.organization_id, user_id=principal.user.id,
        agent_identifier="infinity_orchestrator", correlation_id="phase03-correlation-test",
        status="running", integration_mode="local", parameters={}, started_at=__import__("app.db.models", fromlist=["utcnow"]).utcnow())
    db.add(row); db.commit(); db.refresh(row)
    return row


def test_registry_exposes_twelve_agents_and_routes_only_relevant_capabilities():
    assert len(AGENTS) == 12
    assert {"crm_agent", "erp_agent"}.issubset(select_candidate_agents(
        "Benim müşterilerimin açık fırsatlarını ve bekleyen ERP siparişlerini göster."))
    assert "mail_tracker" in select_candidate_agents("Yanıtsız müşteri e-postalarını bul.")
    assert select_candidate_agents("Merhaba") == ()
    assert len({tool.name for tool in BUSINESS_TOOLS}) == len(BUSINESS_TOOLS)


async def test_authorized_multi_agent_schemas_and_erp_tool_are_scoped(db):
    principal = _principal(db)
    execution = _execution(db, principal)
    schemas, handlers, agents = build_request_tools(db, principal, execution.id, None,
        "Müşterilerimin açık fırsatları ve ERP siparişlerini göster.")
    names = {schema["function"]["name"] for schema in schemas}
    assert {"crm_search_customers", "crm_get_open_opportunities", "erp_get_orders"}.issubset(names)
    assert {"crm_agent", "erp_agent"}.issubset(agents)
    assert "mail_search" not in names
    pipeline = await handlers["crm_get_sales_pipeline"]()
    assert pipeline["integration_mode"] == "SIMULATED"
    assert pipeline["data"]["integration_mode"] == "SIMULATED CRM — DATABASE BACKED"
    assert pipeline["data"]["currency"] == "USD"
    assert pipeline["data"]["amount_total"]
    result = await handlers["erp_get_orders"](limit=3)
    assert result["success"] is True
    assert result["source"] == "erp_agent"
    assert result["integration_mode"] == "SIMULATED"
    assert result["data"]["count"] <= 3


async def test_unanswered_mail_tool_and_approved_simulated_outbox(client, db):
    login = client.post("/api/v1/auth/login", json={"email":"rep.001@infinity.demo", "password":"TestDemoPassword!"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    principal = _principal(db)
    execution = _execution(db, principal)
    schemas, handlers, _ = build_request_tools(db, principal, execution.id, None,
        "Yanıtsız müşteri maillerini bul ve ilk müşteri için cevap taslağı hazırla.")
    names = {schema["function"]["name"] for schema in schemas}
    assert "mail_get_unanswered" in names and "mail_prepare_reply" in names
    unanswered = await handlers["mail_get_unanswered"](limit=5)
    assert unanswered["success"] is True
    thread_id = unanswered["data"]["threads"][0]["thread_id"]
    before = db.scalar(select(func.count()).select_from(EmailMessage))
    prepared = await handlers["mail_prepare_reply"](thread_id=thread_id,
        body="Kurgusal demo yanıtı; gönderim için onay bekliyor.")
    assert prepared["success"] is True
    action_id = prepared["data"]["action_id"]
    assert prepared["data"]["preview"]["integration_mode"] == "SIMULATED MAIL — DATABASE BACKED"
    assert db.scalar(select(func.count()).select_from(EmailMessage)) == before
    approved = client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers)
    assert approved.status_code == 200
    assert "dışarıya ileti gönderilmedi" in approved.json()["message"]
    assert db.scalar(select(func.count()).select_from(EmailMessage)) == before + 1
    assert client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers).status_code == 409
    assert db.scalar(select(func.count()).select_from(AuditLog).where(
        AuditLog.action == "mail.simulated_send.approved")) == 1
    assert db.scalar(select(func.count()).select_from(ToolExecution).where(
        ToolExecution.agent_execution_id == execution.id, ToolExecution.status == "succeeded")) >= 2


async def test_crm_task_is_previewed_then_persisted_once(client, db):
    login = client.post("/api/v1/auth/login", json={"email":"rep.001@infinity.demo", "password":"TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    principal = _principal(db)
    execution = _execution(db, principal)
    _, handlers, _ = build_request_tools(db, principal, execution.id, None, "Yeni CRM görevi hazırla.")
    assert "crm_prepare_create_task" in handlers
    before = db.scalar(select(func.count()).select_from(SalesTask))
    due_at = (datetime.now(timezone.utc)+timedelta(days=1)).isoformat()
    prepared = await handlers["crm_prepare_create_task"](title="Kurgusal demo müşteri takibi",
        due_at=due_at, customer_id="CUS-001")
    assert prepared["success"] and prepared["data"]["approval_status"] == "pending"
    action_id = prepared["data"]["action_id"]
    assert db.scalar(select(func.count()).select_from(SalesTask)) == before
    approved = client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers)
    assert approved.status_code == 200
    assert db.scalar(select(func.count()).select_from(SalesTask)) == before + 1
    assert client.post(f"/api/v1/crm/actions/{action_id}/approve", headers=headers).status_code == 409


def test_provider_error_code_sanitizer_and_retry_after_parser():
    import httpx
    response = httpx.Response(429, headers={"retry-after":"12", "x-ratelimit-remaining-requests":"0"},
        json={"error":{"code":"rate_limit_exceeded", "message":"do not return this private provider body"}},
        request=httpx.Request("POST", "https://example.invalid"))
    assert OpenAICompatibleProvider._error_code(response) == "rate_limit_exceeded"
    assert OpenAICompatibleProvider._retry_after(response.headers.get("retry-after")) == 12


async def test_provider_429_has_structured_sanitized_diagnostics(monkeypatch):
    import httpx
    response = httpx.Response(429, headers={"retry-after":"7", "x-ratelimit-remaining-tokens":"0"},
        json={"error":{"code":"rate_limit_exceeded", "message":"PRIVATE RAW DETAIL MUST NOT ESCAPE"}},
        request=httpx.Request("POST", "https://example.invalid/v1/chat/completions"))

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return False
        async def post(self, *args, **kwargs): return response

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    provider = OpenAICompatibleProvider(name="groq", base_url="https://example.invalid/v1",
        api_key="private-test-key", model="openai/gpt-oss-120b", timeout=1)
    from app.providers.base import ChatMessage, ChatRequest, ProviderError
    try:
        await provider.complete(ChatRequest(messages=[ChatMessage(role="user",content="fictional prompt")]))
    except ProviderError as error:
        assert error.category == "provider_rate_limit"
        assert error.provider == "groq" and error.status_code == 429
        assert error.retry_after_seconds == 7
        assert error.rate_limit == {"x-ratelimit-remaining-tokens":"0"}
        assert "PRIVATE RAW DETAIL" not in str(error)
        assert error.retryable is False
    else:
        raise AssertionError("429 must be classified as provider rate limit")


def test_chat_persists_safe_provider_failure_and_usage(client, db_factory, monkeypatch):
    from app.api import chat as chat_module
    from app.db.models import ProviderUsageEvent
    from app.providers.base import ProviderError

    class FailingRouter:
        async def run_tools(self, request, registry, max_iterations):
            raise ProviderError("safe internal error", provider="groq", model="openai/gpt-oss-120b",
                category="provider_rate_limit", status_code=429, error_code="rate_limit_exceeded",
                retry_after_seconds=5, duration_ms=120, failure_stage="provider_response",
                rate_limit={"x-ratelimit-remaining-requests":"0"})

    monkeypatch.setattr(chat_module, "get_provider_router", lambda: FailingRouter())
    response = client.post("/api/v1/auth/login", json={"email":"rep.001@infinity.demo","password":"TestDemoPassword!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    chat_response = client.post("/api/v1/chat", headers=headers, json={"message":"müşterilerimi listele"})
    assert chat_response.status_code == 503
    assert "geçici kullanım sınırına" in chat_response.json()["detail"].lower()
    with db_factory() as persisted:
        event = persisted.scalar(select(ProviderUsageEvent).where(
            ProviderUsageEvent.provider == "groq", ProviderUsageEvent.category == "provider_rate_limit"
        ).order_by(ProviderUsageEvent.created_at.desc()).limit(1))
        assert event is not None and event.http_status == 429
        assert event.error_code == "rate_limit_exceeded"
        assert event.failure_stage == "provider_response"
        assert event.retry_after_seconds == 5
