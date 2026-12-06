from .openai_compatible import OpenAICompatibleProvider


class GroqProvider(OpenAICompatibleProvider):
    def __init__(self, settings):
        super().__init__(name="groq", base_url=settings.groq_base_url, api_key=settings.groq_api_key,
                         model=settings.groq_model, timeout=settings.ai_timeout_seconds)
