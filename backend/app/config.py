from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Infinity AI API"
    app_env: str = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000,http://localhost:8080,http://127.0.0.1:8080"
    public_frontend_origin: str = ""
    public_api_base_url: str = ""
    trusted_hosts: str = "localhost,127.0.0.1,::1,testserver"
    trusted_proxy_cidrs: str = ""
    database_url: str = "sqlite:///./infinity_ai.db"
    jwt_secret_key: str = ""
    jwt_access_token_minutes: int = Field(default=20, gt=0, le=1440)
    jwt_refresh_token_days: int = Field(default=14, gt=0, le=90)
    demo_mode: bool = False
    demo_seed: int = 20261202
    demo_user_password: str = "InfinityDemo2026!"
    demo_event_triggers_enabled: bool = False
    real_external_writes_enabled: bool = False
    real_external_writes_authorized: bool = False
    conversation_context_messages: int = Field(default=12, gt=0, le=40)
    trackers_enabled: bool = False
    tracker_scan_interval_seconds: int = Field(default=60, ge=15, le=3600)
    login_rate_limit_source_failures: int = Field(default=30, ge=1, le=1000)
    login_rate_limit_account_failures: int = Field(default=10, ge=1, le=1000)
    login_rate_limit_window_seconds: int = Field(default=300, ge=30, le=86400)
    login_rate_limit_max_buckets: int = Field(default=10000, ge=100, le=100000)
    local_shutdown_token: str = ""
    ai_provider: str = "mock"
    ai_fallback_providers: str = "mock"
    ai_timeout_seconds: float = Field(default=30, gt=0, le=180)
    ai_max_output_tokens: int = Field(default=512, gt=0, le=8192)
    max_tool_iterations: int = Field(default=3, ge=0, le=8)
    zero_cost_mode: bool = True
    allow_paid_models: bool = False
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_secondary_model: str = "openai/gpt-oss-20b"
    groq_rpm_limit: int = 30
    groq_rpd_limit: int = 1000
    groq_tpm_limit: int = 8000
    groq_tpd_limit: int = 200000
    gemini_api_key: str = ""
    gemini_model: str = ""
    gemini_free_tier_confirmed: bool = False
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openrouter/free"
    openrouter_free_models: str = ""
    openrouter_fallback_enabled: bool = False
    ollama_enabled: bool = False
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b-instruct"
    local_diagnostics_token: str = ""
    report_storage_path: str = ".private_reports"
    max_report_range_days: int = Field(default=366, ge=1, le=3660)
    voice_stt_provider: str = "groq"
    groq_stt_model: str = "whisper-large-v3-turbo"
    voice_stt_timeout_seconds: int = Field(default=90, ge=5, le=300)
    voice_max_upload_bytes: int = Field(default=20_000_000, ge=1024, le=100_000_000)
    voice_max_audio_seconds: int = Field(default=300, ge=1, le=1800)
    voice_stt_rpm_limit: int = Field(default=20, ge=1, le=120)
    voice_stt_rpd_limit: int = Field(default=2000, ge=1, le=100_000)
    voice_stt_audio_seconds_hour_limit: int = Field(default=7200, ge=1, le=100_000)
    voice_stt_audio_seconds_day_limit: int = Field(default=28800, ge=1, le=1_000_000)
    voice_tts_enabled: bool = True
    voice_tts_provider: str = "auto"
    voice_tts_espeak_voice: str = "tr+f2"
    voice_tts_command_timeout_seconds: int = Field(default=30, ge=1, le=120)
    voice_tts_max_chars: int = Field(default=2000, ge=1, le=10_000)

    model_config = SettingsConfigDict(
        env_file=("backend/.env", ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    @field_validator("ai_provider")
    @classmethod
    def supported_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"groq", "gemini", "openrouter", "ollama", "mock"}:
            raise ValueError("Unsupported AI_PROVIDER")
        return value

    @field_validator("voice_stt_provider")
    @classmethod
    def supported_stt_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"groq", "mock"}:
            raise ValueError("Unsupported VOICE_STT_PROVIDER")
        return value

    @field_validator("voice_tts_provider")
    @classmethod
    def supported_tts_provider(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in {"auto", "macos_say", "windows_sapi", "linux_espeak", "mock"}:
            raise ValueError("Unsupported VOICE_TTS_PROVIDER")
        return value

    @field_validator("voice_tts_espeak_voice")
    @classmethod
    def supported_espeak_voice(cls, value: str) -> str:
        import re
        value = value.strip()
        if not re.fullmatch(r"[a-z]{2,3}(?:_[A-Z]{2})?(?:\+[mf][1-5])?", value):
            raise ValueError("VOICE_TTS_ESPEAK_VOICE must be a locale with an optional eSpeak variant")
        return value

    @property
    def fallback_providers(self) -> list[str]:
        return [part.strip().lower() for part in self.ai_fallback_providers.split(",") if part.strip()]

    @property
    def openrouter_allowed_models(self) -> set[str]:
        return {part.strip() for part in self.openrouter_free_models.split(",") if part.strip()}

    @property
    def allowed_origins(self) -> list[str]:
        return [part.strip() for part in self.cors_origins.split(",") if part.strip()]

    @property
    def allowed_hosts(self) -> list[str]:
        return [part.strip() for part in self.trusted_hosts.split(",") if part.strip()]

    @property
    def trusted_proxy_networks(self) -> list[str]:
        return [part.strip() for part in self.trusted_proxy_cidrs.split(",") if part.strip()]

    @property
    def report_path(self) -> Path:
        path = Path(self.report_storage_path)
        return path if path.is_absolute() else Path(__file__).resolve().parents[1] / path


@lru_cache
def get_settings() -> Settings:
    return Settings()
