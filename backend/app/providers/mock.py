from collections.abc import AsyncIterator

from .base import AIProvider, ChatRequest, ChatResponse


class MockProvider(AIProvider):
    name = "mock"

    async def complete(self, request: ChatRequest) -> ChatResponse:
        prompt = next((m.content for m in reversed(request.messages) if m.role == "user"), "Merhaba")
        return ChatResponse(provider=self.name, model="mock-turkish-v1", content=f"Demo yanıtı: {prompt}")

    async def stream(self, request: ChatRequest) -> AsyncIterator[str]:
        response = await self.complete(request)
        for word in response.content.split(" "):
            yield word + " "
