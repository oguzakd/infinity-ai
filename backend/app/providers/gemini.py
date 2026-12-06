from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from .base import AIProvider, ChatMessage, ChatRequest, ChatResponse, ProviderError, ToolCall


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(self, settings):
        self.api_key = settings.gemini_api_key
        self.model = settings.gemini_model
        self.timeout = settings.ai_timeout_seconds
        self.base_url = "https://generativelanguage.googleapis.com/v1beta"

    def _payload(self, request: ChatRequest) -> dict[str, Any]:
        system = [m.content for m in request.messages if m.role == "system"]
        contents = []
        for msg in request.messages:
            if msg.role == "system":
                continue
            if msg.role == "tool":
                parts = [{"functionResponse": {"name": msg.name or "tool", "response": {"result": msg.content}}}]
                contents.append({"role": "user", "parts": parts})
            elif msg.role == "assistant" and msg.tool_calls:
                parts = []
                for item in msg.tool_calls:
                    function = item.get("function", {})
                    arguments = function.get("arguments", {})
                    if isinstance(arguments, str):
                        try:
                            arguments = json.loads(arguments)
                        except json.JSONDecodeError:
                            arguments = {}
                    parts.append({"functionCall": {"name": function.get("name", ""), "args": arguments}})
                contents.append({"role": "model", "parts": parts})
            else:
                role = "model" if msg.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": msg.content}]})
        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": request.temperature, "maxOutputTokens": request.max_tokens},
        }
        if system:
            payload["systemInstruction"] = {"parts": [{"text": "\n".join(system)}]}
        if request.tools:
            declarations = []
            for tool in request.tools:
                function = tool.get("function", tool)
                declarations.append({"name": function["name"], "description": function.get("description", ""),
                                    "parameters": function.get("parameters", {"type": "object", "properties": {}})})
            payload["tools"] = [{"functionDeclarations": declarations}]
        return payload

    async def complete(self, request: ChatRequest) -> ChatResponse:
        started = time.monotonic()
        url = f"{self.base_url}/models/{request.model or self.model}:generateContent"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, headers={"x-goog-api-key": self.api_key}, json=self._payload(request))
        except httpx.TimeoutException as exc:
            raise ProviderError("gemini request timed out", retryable=True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("gemini network error", retryable=True) from exc
        if response.status_code == 429:
            raise ProviderError("gemini rate limit reached", retryable=True, status_code=429)
        if response.status_code >= 500:
            raise ProviderError("gemini service unavailable", retryable=True, status_code=response.status_code)
        if response.is_error:
            raise ProviderError(f"gemini request rejected ({response.status_code})", status_code=response.status_code)
        body = response.json()
        candidate = (body.get("candidates") or [{}])[0]
        parts = candidate.get("content", {}).get("parts", [])
        content = "".join(p.get("text", "") for p in parts)
        calls = []
        for index, part in enumerate(parts):
            call = part.get("functionCall")
            if call:
                calls.append(ToolCall(id=f"gemini-{index}", name=call["name"], arguments=call.get("args", {})))
        usage = body.get("usageMetadata") or {}
        return ChatResponse(provider=self.name, model=request.model or self.model, content=content,
                            tool_calls=calls, prompt_tokens=usage.get("promptTokenCount", 0),
                            completion_tokens=usage.get("candidatesTokenCount", 0),
                            total_tokens=usage.get("totalTokenCount", 0),
                            latency_ms=int((time.monotonic() - started) * 1000),
                            finish_reason=candidate.get("finishReason"))

    async def stream(self, request: ChatRequest) -> AsyncIterator[str]:
        # Gemini streams SSE chunks. Tool-call streaming is consumed as a normal completion.
        if request.tools:
            result = await self.complete(request)
            if result.content:
                yield result.content
            return
        url = f"{self.base_url}/models/{request.model or self.model}:streamGenerateContent"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream("POST", url, params={"alt": "sse"},
                                         headers={"x-goog-api-key": self.api_key},
                                         json=self._payload(request)) as response:
                    if response.status_code == 429:
                        raise ProviderError("gemini rate limit reached", retryable=True, status_code=429)
                    if response.is_error:
                        raise ProviderError(f"gemini request rejected ({response.status_code})", status_code=response.status_code)
                    async for line in response.aiter_lines():
                        if line.startswith("data: "):
                            try:
                                candidate = json.loads(line[6:]).get("candidates", [{}])[0]
                                for part in candidate.get("content", {}).get("parts", []):
                                    if part.get("text"):
                                        yield part["text"]
                            except json.JSONDecodeError:
                                continue
        except httpx.HTTPError as exc:
            raise ProviderError("gemini stream network error", retryable=True) from exc
