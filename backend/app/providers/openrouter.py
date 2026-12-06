from .openai_compatible import OpenAICompatibleProvider


class OpenRouterProvider(OpenAICompatibleProvider):
    def __init__(self, settings):
        super().__init__(name="openrouter", base_url=settings.openrouter_base_url,
                         api_key=settings.openrouter_api_key, model=settings.openrouter_model,
                         timeout=settings.ai_timeout_seconds)
