from app.config import Settings
from app.providers.base import ChatMessage, ChatRequest, ChatResponse, ProviderError
from app.providers.router import ProviderRouter


def configured(**overrides):
    values = {"_env_file": None, "ai_provider": "groq", "ai_fallback_providers": "mock",
              "groq_api_key": "fake-test-key", "zero_cost_mode": True}
    values.update(overrides)
    return Settings(**values)


def test_paid_groq_model_rejected_in_zero_cost_mode():
    router = ProviderRouter(configured(groq_model="vendor/paid-model"))
    assert router.candidates() == []
    assert router.allowed("groq") is False


def test_paid_groq_model_requires_explicit_opt_in_outside_zero_cost_mode():
    settings = configured(groq_model="vendor/paid-model", zero_cost_mode=False, allow_paid_models=False)
    assert ProviderRouter(settings).allowed("groq") is False
    settings = configured(groq_model="vendor/paid-model", zero_cost_mode=False, allow_paid_models=True)
    assert ProviderRouter(settings).allowed("groq") is True


def test_unconfirmed_gemini_not_selected():
    router = ProviderRouter(configured(gemini_api_key="test", gemini_model="gemini-example"))
    assert "gemini" not in router.candidates()


def test_ollama_opt_in_required():
    router = ProviderRouter(configured(ai_provider="mock", ollama_enabled=False, ai_fallback_providers="ollama"))
    assert "ollama" not in router.candidates()


def test_openrouter_only_free_route_or_allowlist():
    router = ProviderRouter(configured(ai_provider="mock", ai_fallback_providers="openrouter",
                                       openrouter_api_key="test", openrouter_model="vendor/model"))
    assert "openrouter" not in router.candidates()
    router = ProviderRouter(configured(ai_provider="mock", ai_fallback_providers="openrouter",
                                       openrouter_api_key="test", openrouter_model="vendor/model",
                                       openrouter_free_models="vendor/model"))
    assert "openrouter" not in router.candidates()
    router = ProviderRouter(configured(ai_provider="mock", ai_fallback_providers="openrouter",
                                       openrouter_api_key="test", openrouter_model="vendor/model",
                                       openrouter_free_models="vendor/model", openrouter_fallback_enabled=True))
    assert "openrouter" in router.candidates()


def test_quota_errors_are_bounded():
    router = ProviderRouter(configured(groq_rpm_limit=0))
    try:
        router.quota.reserve("groq_rpm")
    except ProviderError as error:
        assert "quota exhausted" in str(error)
    else:
        raise AssertionError("quota exhaustion should be rejected")


async def test_mock_is_deterministic():
    router = ProviderRouter(configured(ai_provider="mock", ai_fallback_providers=""))
    result = await router.complete(ChatRequest(messages=[ChatMessage(role="user", content="Merhaba")]))
    assert result.provider == "mock"
    assert result.content == "Demo yanıtı: Merhaba"


async def test_retryable_failure_falls_back(monkeypatch):
    router = ProviderRouter(configured(gemini_api_key="test", gemini_model="free-test",
                                       gemini_free_tier_confirmed=True, ai_fallback_providers="gemini"))

    async def fail(_request):
        raise ProviderError("temporary", retryable=True)

    monkeypatch.setattr(router.providers["groq"], "complete", fail)
    async def gemini(_request):
        return ChatResponse(provider="gemini", model="free-test", content="Yanıt")

    monkeypatch.setattr(router.providers["gemini"], "complete", gemini)
    result = await router.complete(ChatRequest(messages=[ChatMessage(role="user", content="Merhaba")]))
    assert result.provider == "gemini"


async def test_live_provider_failure_never_falls_back_to_mock(monkeypatch):
    router = ProviderRouter(configured())

    async def fail(_request):
        raise ProviderError("temporary", retryable=True)

    monkeypatch.setattr(router.providers["groq"], "complete", fail)
    try:
        await router.complete(ChatRequest(messages=[ChatMessage(role="user", content="Merhaba")]))
    except ProviderError:
        pass
    else:
        raise AssertionError("live-provider errors must not become successful mock answers")


async def test_no_fallback_after_tool_result(monkeypatch):
    router = ProviderRouter(configured())

    async def fail(_request):
        raise ProviderError("temporary", retryable=True)

    monkeypatch.setattr(router.providers["groq"], "complete", fail)
    request = ChatRequest(messages=[ChatMessage(role="tool", name="lookup", content="completed")])
    try:
        await router.complete(request)
    except ProviderError:
        pass
    else:
        raise AssertionError("must not fallback after a tool has already run")
