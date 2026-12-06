from .openai_compatible import OpenAICompatibleProvider


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(self, settings):
        super().__init__(name="ollama", base_url=f"{settings.ollama_base_url.rstrip('/')}/v1",
                         api_key="ollama-local", model=settings.ollama_model,
                         timeout=settings.ai_timeout_seconds)
