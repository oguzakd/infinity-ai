"""Run a short fictional Turkish prompt. No secrets or prompt payloads are logged."""
import asyncio
import argparse

from app.config import get_settings
from app.providers.base import ChatMessage, ChatRequest, ProviderError
from app.providers.router import ProviderRouter


async def main() -> int:
    settings = get_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("provider", nargs="?", choices=["groq", "gemini", "openrouter", "ollama", "mock"])
    parser.add_argument("--tools", action="store_true", help="exercise a harmless mock customer lookup tool")
    args = parser.parse_args()
    provider = args.provider
    router = ProviderRouter(settings)
    if args.tools:
        system_message = "Bu kurgusal demo müşteri kaydını sorgulamak için verilen lookup_demo_customer aracını kullan."
        user_message = "DEMO-1001 numaralı müşteriyi bul ve durumunu Türkçe kısaca özetle."
    else:
        system_message = "Türkçe, tek cümle yanıt ver. Bu yalnızca kurgusal bir demo."
        user_message = "Demo şirketimiz Kuzey Yıldızı için kısa bir merhaba mesajı yaz."
    request = ChatRequest(messages=[ChatMessage(role="system", content=system_message),
                                   ChatMessage(role="user", content=user_message)], max_tokens=80)
    try:
        if args.tools:
            tool_calls = []
            async def lookup_demo_customer(customer_id: str) -> dict[str, str]:
                if customer_id != "DEMO-1001":
                    tool_calls.append(customer_id)
                    return {"found": "false"}
                tool_calls.append(customer_id)
                return {"found": "true", "customer_id": "DEMO-1001", "name": "Kuzey Yıldızı AŞ", "status": "demo_active"}

            request.tools = [{"type": "function", "function": {
                "name": "lookup_demo_customer",
                "description": "Yalnızca kurgusal demo müşteri kaydını sorgular.",
                "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}},
                               "required": ["customer_id"], "additionalProperties": False},
            }}]
            result = await router.providers[router.candidates(provider)[0]].run_tools(
                request, {"lookup_demo_customer": lookup_demo_customer}, settings.max_tool_iterations
            )
            if not tool_calls:
                print("Tool calling was not triggered by the model.")
                return 2
            print(f"Harmless mock lookup executed for {tool_calls[0]}.")
        else:
            result = await router.complete(request, provider_name=provider)
    except ProviderError as exc:
        print(f"Provider smoke failed: {exc}")
        return 1
    print(f"Provider: {result.provider}; model: {result.model}; latency_ms: {result.latency_ms}")
    print(f"Response characters: {len(result.content)}; tool calls: {len(result.tool_calls)}")
    print(result.content)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
