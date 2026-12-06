from __future__ import annotations

from dataclasses import dataclass, field
import time
from collections.abc import AsyncIterator

from ..config import Settings
from .base import AIProvider, ChatRequest, ChatResponse, ProviderError, ToolHandler
from .gemini import GeminiProvider
from .groq import GroqProvider
from .mock import MockProvider
from .ollama import OllamaProvider
from .openrouter import OpenRouterProvider


GROQ_FREE_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}


@dataclass
class QuotaLedger:
    """Sliding-window process-local request/token guard; shared quotas require persistent storage."""
    limits: dict[str, int]
    events: dict[str, list[tuple[float, int]]] = field(default_factory=dict)
    windows: dict[str, int] = field(default_factory=lambda: {
        "groq_rpm": 60, "groq_rpd": 86400, "groq_tpm": 60, "groq_tpd": 86400,
    })

    def reserve(self, key: str, amount: int = 1) -> None:
        limit = self.limits.get(key)
        now = time.monotonic()
        window = self.windows.get(key, 60)
        events = [(stamp, units) for stamp, units in self.events.get(key, []) if now - stamp < window]
        if limit is not None and sum(units for _, units in events) + amount > limit:
            raise ProviderError(f"Configured {key} quota exhausted", retryable=False)
        events.append((now, amount))
        self.events[key] = events


class ProviderRouter:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.providers: dict[str, AIProvider] = {
            "groq": GroqProvider(settings),
            "gemini": GeminiProvider(settings),
            "openrouter": OpenRouterProvider(settings),
            "ollama": OllamaProvider(settings),
            "mock": MockProvider(),
        }
        self.quota = QuotaLedger({
            "groq_rpm": settings.groq_rpm_limit,
            "groq_rpd": settings.groq_rpd_limit,
            "groq_tpm": settings.groq_tpm_limit,
            "groq_tpd": settings.groq_tpd_limit,
        })

    def allowed(self, name: str, model: str | None = None) -> bool:
        if name == "mock":
            return True
        if name == "ollama":
            return self.settings.ollama_enabled
        if name == "groq":
            chosen = model or self.settings.groq_model
            return chosen in GROQ_FREE_MODELS or (
                not self.settings.zero_cost_mode and self.settings.allow_paid_models and bool(chosen)
            )
        if name == "gemini":
            return (bool(self.settings.gemini_free_tier_confirmed) and bool(self.settings.gemini_model)
                    and (not model or model == self.settings.gemini_model))
        if name == "openrouter":
            chosen = model or self.settings.openrouter_model
            return chosen == "openrouter/free" or chosen in self.settings.openrouter_allowed_models or (
                not self.settings.zero_cost_mode and self.settings.allow_paid_models and bool(chosen)
            )
        return False

    def eligible(self, name: str) -> bool:
        if name == "groq":
            return bool(self.settings.groq_api_key)
        if name == "gemini":
            return bool(self.settings.gemini_api_key and self.settings.gemini_free_tier_confirmed)
        if name == "openrouter":
            return bool(self.settings.openrouter_api_key)
        if name == "ollama":
            return self.settings.ollama_enabled
        return name == "mock"

    def candidates(self, requested: str | None = None) -> list[str]:
        primary = requested or self.settings.ai_provider
        ordered = [primary, *self.settings.fallback_providers]
        filtered = []
        for name in ordered:
            if name not in self.providers or not self.eligible(name) or not self.allowed(name):
                continue
            if primary != "mock" and name == "mock":
                continue
            if name == "openrouter" and name != primary and not self.settings.openrouter_fallback_enabled:
                continue
            filtered.append(name)
        return list(dict.fromkeys(filtered))

    async def complete(self, request: ChatRequest, provider_name: str | None = None) -> ChatResponse:
        candidates = self.candidates(provider_name)
        if not candidates:
            raise ProviderError("No configured free and eligible AI provider is available")
        errors: list[ProviderError] = []
        for index, name in enumerate(candidates):
            try:
                if name == "groq":
                    try:
                        self.quota.reserve("groq_rpm")
                        self.quota.reserve("groq_rpd")
                        estimate = max(1, sum(len(message.content) for message in request.messages) // 4)
                        self.quota.reserve("groq_tpm", estimate + request.max_tokens)
                        self.quota.reserve("groq_tpd", estimate + request.max_tokens)
                    except ProviderError as exc:
                        exc.provider, exc.model = name, request.model or self.settings.groq_model
                        exc.category, exc.failure_stage = "local_quota_exhausted", "local_quota_guard"
                        raise
                result = await self.providers[name].complete(request)
                if not result.content.strip() and not result.tool_calls:
                    raise ProviderError(f"{name} returned an empty completion", provider=name,
                                         model=result.model, category="empty_response",
                                         duration_ms=result.latency_ms, failure_stage="response_validation")
                return result
            except ProviderError as exc:
                exc.provider = exc.provider or name
                exc.model = exc.model or request.model or getattr(self.providers[name], "model", None)
                errors.append(exc)
                # Never replay after a tool result; an external action may already have happened.
                if not exc.retryable or index == len(candidates) - 1 or any(m.role == "tool" for m in request.messages):
                    raise
        raise errors[-1]

    async def run_tools(self, request: ChatRequest, registry: dict[str, ToolHandler],
                        max_iterations: int, provider_name: str | None = None) -> ChatResponse:
        candidates = self.candidates(provider_name)
        if not candidates:
            raise ProviderError("No configured free and eligible AI provider is available")
        router = self

        class RoutedProvider(AIProvider):
            name = candidates[0]

            async def complete(self, current: ChatRequest) -> ChatResponse:
                return await router.complete(current, provider_name=self.name)

            async def stream(self, current: ChatRequest) -> AsyncIterator[str]:
                async for chunk in router.providers[self.name].stream(current):
                    yield chunk

        return await RoutedProvider().run_tools(request, registry, max_iterations)

    async def health(self) -> dict[str, str]:
        return {name: ("ready" if self.eligible(name) and self.allowed(name) else "disabled")
                for name in self.providers}
