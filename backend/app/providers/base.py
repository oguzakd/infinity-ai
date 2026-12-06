from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import Any

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str
    content: str
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict[str, Any]] | None = None


class ToolCall(BaseModel):
    id: str
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ChatRequest(BaseModel):
    messages: list[ChatMessage]
    model: str | None = None
    temperature: float = 0.2
    max_tokens: int = 512
    tools: list[dict[str, Any]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    provider: str
    model: str
    content: str = ""
    tool_calls: list[ToolCall] = Field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: int = 0
    finish_reason: str | None = None
    tool_iterations: int = 0


class ProviderError(Exception):
    def __init__(self, message: str, *, retryable: bool = False, status_code: int | None = None,
                 provider: str | None = None, model: str | None = None, category: str = "provider_error",
                 error_code: str | None = None, retry_after_seconds: float | None = None,
                 rate_limit: dict[str, str] | None = None, duration_ms: int | None = None,
                 failure_stage: str = "provider_request", tool_iterations: int = 0):
        super().__init__(message)
        self.retryable = retryable
        self.status_code = status_code
        self.provider = provider
        self.model = model
        self.category = category
        self.error_code = error_code
        self.retry_after_seconds = retry_after_seconds
        self.rate_limit = rate_limit or {}
        self.duration_ms = duration_ms
        self.failure_stage = failure_stage
        self.tool_iterations = tool_iterations


ToolHandler = Callable[..., Awaitable[dict[str, Any]]]


class AIProvider(ABC):
    name: str

    @abstractmethod
    async def complete(self, request: ChatRequest) -> ChatResponse: ...

    @abstractmethod
    async def stream(self, request: ChatRequest) -> AsyncIterator[str]: ...

    async def run_tools(
        self, request: ChatRequest, registry: dict[str, ToolHandler], max_iterations: int
    ) -> ChatResponse:
        current = request.model_copy(deep=True)
        total_prompt_tokens = total_completion_tokens = total_tokens = 0
        total_latency = 0
        completed_iterations = 0
        for _ in range(max_iterations + 1):
            try:
                result = await self.complete(current)
            except ProviderError as exc:
                exc.tool_iterations = completed_iterations
                raise
            completed_iterations += 1
            total_prompt_tokens += result.prompt_tokens
            total_completion_tokens += result.completion_tokens
            total_tokens += result.total_tokens
            total_latency += result.latency_ms
            if not result.tool_calls:
                return result.model_copy(update={
                    "prompt_tokens": total_prompt_tokens,
                    "completion_tokens": total_completion_tokens,
                    "total_tokens": total_tokens,
                    "latency_ms": total_latency,
                    "tool_iterations": completed_iterations,
                })
            current.messages.append(ChatMessage(
                role="assistant",
                content=result.content,
                tool_calls=[{
                    "id": call.id,
                    "type": "function",
                    "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                } for call in result.tool_calls],
            ))
            for call in result.tool_calls:
                handler = registry.get(call.name)
                if handler is None:
                    raise ProviderError("Unregistered tool call", provider=result.provider, model=result.model,
                                        category="unsupported_capability", failure_stage="tool_dispatch",
                                        tool_iterations=completed_iterations)
                try:
                    tool_result = await handler(**call.arguments)
                except (TypeError, ValueError) as exc:
                    raise ProviderError("Tool arguments failed validation", provider=result.provider,
                                        model=result.model, category="invalid_tool_arguments",
                                        failure_stage="tool_validation",
                                        tool_iterations=completed_iterations) from exc
                current.messages.append(
                    ChatMessage(
                        role="tool",
                        name=call.name,
                        tool_call_id=call.id,
                        content=json.dumps(tool_result, ensure_ascii=False, default=str),
                    )
                )
        raise ProviderError("Tool execution limit reached", category="tool_iteration_limit",
                            failure_stage="orchestration", tool_iterations=completed_iterations)
