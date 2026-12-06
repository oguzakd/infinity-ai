from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .base import AIProvider, ChatRequest, ChatResponse, ProviderError, ToolCall


class OpenAICompatibleProvider(AIProvider):
    def __init__(self, *, name: str, base_url: str, api_key: str, model: str, timeout: float):
        self.name, self.base_url, self.api_key, self.model, self.timeout = (
            name, base_url.rstrip("/"), api_key, model, timeout
        )

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def _payload(self, request: ChatRequest, stream: bool = False) -> dict[str, Any]:
        messages = [message.model_dump(exclude_none=True) for message in request.messages]
        payload: dict[str, Any] = {
            "model": request.model or self.model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": stream,
        }
        if request.tools:
            payload["tools"] = request.tools
            payload["tool_choice"] = "auto"
        return payload

    def _parse(self, body: dict[str, Any], started: float) -> ChatResponse:
        choice = (body.get("choices") or [{}])[0]
        message = choice.get("message") or {}
        tool_calls = []
        for item in message.get("tool_calls", []):
            function = item.get("function") or {}
            raw = function.get("arguments", "{}")
            try:
                arguments = json.loads(raw) if isinstance(raw, str) else raw
            except json.JSONDecodeError as exc:
                raise ProviderError("Provider returned invalid tool arguments") from exc
            if not isinstance(arguments, dict):
                raise ProviderError("Provider tool arguments must be a JSON object")
            tool_calls.append(ToolCall(id=item.get("id", ""), name=function.get("name", ""), arguments=arguments))
        usage = body.get("usage") or {}
        return ChatResponse(
            provider=self.name,
            model=body.get("model", self.model),
            content=message.get("content") or "",
            tool_calls=tool_calls,
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
            total_tokens=usage.get("total_tokens", 0),
            latency_ms=int((time.monotonic() - started) * 1000),
            finish_reason=choice.get("finish_reason"),
        )

    async def complete(self, request: ChatRequest) -> ChatResponse:
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=self._payload(request),
                )
        except httpx.TimeoutException as exc:
            category = "request_timeout"
            if isinstance(exc, httpx.ConnectTimeout): category = "connect_timeout"
            elif isinstance(exc, httpx.ReadTimeout): category = "read_timeout"
            elif isinstance(exc, httpx.WriteTimeout): category = "write_timeout"
            raise ProviderError(f"{self.name} request timed out", retryable=True, provider=self.name,
                                model=request.model or self.model, category=category,
                                duration_ms=int((time.monotonic()-started)*1000), failure_stage="transport") from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} network error", retryable=True, provider=self.name,
                                model=request.model or self.model, category="provider_unavailable",
                                duration_ms=int((time.monotonic()-started)*1000), failure_stage="transport") from exc
        duration = int((time.monotonic()-started)*1000)
        headers = {key: response.headers[key] for key in (
            "x-ratelimit-limit-requests", "x-ratelimit-remaining-requests", "x-ratelimit-reset-requests",
            "x-ratelimit-limit-tokens", "x-ratelimit-remaining-tokens", "x-ratelimit-reset-tokens",
        ) if key in response.headers}
        retry_after = self._retry_after(response.headers.get("retry-after"))
        if response.is_error:
            code = self._error_code(response)
            status = response.status_code
            if status in (401, 403): category, retryable = "provider_authentication", False
            elif status == 429: category, retryable = "provider_rate_limit", False
            elif status >= 500: category, retryable = "provider_unavailable", False
            elif status == 400 and code and any(word in code.lower() for word in ("tool", "schema", "function")):
                category, retryable = "invalid_tool_schema", False
            else: category, retryable = "provider_request_rejected", False
            raise ProviderError(f"{self.name} request failed", retryable=retryable, status_code=status,
                                provider=self.name, model=request.model or self.model, category=category,
                                error_code=code, retry_after_seconds=retry_after, rate_limit=headers,
                                duration_ms=duration, failure_stage="provider_response")
        try:
            body = response.json()
            if not isinstance(body, dict): raise ValueError("response root is not an object")
            try:
                return self._parse(body, started)
            except ProviderError as exc:
                exc.provider = self.name
                exc.model = request.model or self.model
                exc.status_code = response.status_code
                exc.duration_ms = duration
                exc.category = "malformed_response"
                exc.failure_stage = "response_parse"
                raise
        except (ValueError, json.JSONDecodeError) as exc:
            raise ProviderError(f"{self.name} returned a malformed response", provider=self.name,
                                model=request.model or self.model, category="malformed_response",
                                status_code=response.status_code, duration_ms=duration,
                                failure_stage="response_parse") from exc

    @staticmethod
    def _error_code(response: httpx.Response) -> str | None:
        try:
            error = response.json().get("error", {})
            raw = error.get("code") if isinstance(error, dict) else None
            if isinstance(raw, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", raw):
                return raw
        except (ValueError, AttributeError):
            return None
        return None

    @staticmethod
    def _retry_after(raw: str | None) -> float | None:
        if not raw: return None
        try: return max(0.0, min(float(raw), 86400.0))
        except ValueError: pass
        try:
            parsed = parsedate_to_datetime(raw)
            return max(0.0, min((parsed - datetime.now(timezone.utc)).total_seconds(), 86400.0))
        except (TypeError, ValueError, OverflowError): return None

    async def stream(self, request: ChatRequest) -> AsyncIterator[str]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream(
                    "POST", f"{self.base_url}/chat/completions", headers=self._headers(),
                    json=self._payload(request, stream=True),
                ) as response:
                    if response.status_code == 429:
                        raise ProviderError(f"{self.name} rate limit reached", retryable=True, status_code=429)
                    if response.is_error:
                        raise ProviderError(f"{self.name} request rejected ({response.status_code})", status_code=response.status_code)
                    async for line in response.aiter_lines():
                        if not line.startswith("data: ") or line == "data: [DONE]":
                            continue
                        try:
                            delta = json.loads(line[6:]).get("choices", [{}])[0].get("delta", {})
                            if delta.get("content"):
                                yield delta["content"]
                        except json.JSONDecodeError:
                            continue
        except httpx.TimeoutException as exc:
            raise ProviderError(f"{self.name} request timed out", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.name} network error", retryable=True) from exc
