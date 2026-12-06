"""Application settings, loaded from environment variables (prefix ``TETHER_``)."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TETHER_", env_file=".env", extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    app_name: str = "Tether"
    api_prefix: str = "/api/v1"
    frontend_url: str = "http://localhost:5173"
    cors_origins: list[str] = ["http://localhost:5173"]

    database_url: str = "postgresql+psycopg2://tether:tether@localhost:5432/tether"

    # --- Secrets -----------------------------------------------------------
    # JWT signing secret. MUST be overridden outside development.
    secret_key: str = "dev-insecure-secret-change-me-0123456789abcdef"
    # Fernet key (urlsafe base64, 32 bytes) used for field-level encryption at rest
    # and for encrypting temporary audio files. MUST be overridden outside development.
    data_encryption_key: str = "cCWG9tUBDyYsLrKj3MBbhbg5XyUz6mHQqmDsY0q6Bcc="

    # --- Auth --------------------------------------------------------------
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    reauth_window_minutes: int = 10
    email_token_hours: int = 24
    password_reset_minutes: int = 30
    otp_minutes: int = 10
    otp_max_attempts: int = 5
    min_password_length_client: int = 10
    min_password_length_staff: int = 12
    # When true, therapists and administrators must enrol TOTP two-factor
    # authentication before they can reach clinical or administrative endpoints.
    staff_mfa_required: bool = False
    login_rate_limit_per_minute: int = 10

    # --- Messaging (dev adapters log to console) -----------------------------
    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = "Tether <no-reply@tether.example>"
    smtp_starttls: bool = True
    sms_backend: Literal["console"] = "console"
    support_email: str = "support@tether.example"

    # --- AI ------------------------------------------------------------------
    # "local" is a deterministic, rule-based provider used for development and
    # tests. "ollama" and "openai_compatible" call real models.
    ai_provider: Literal["local", "ollama", "openai_compatible"] = "local"
    ai_model: str = "llama3.1:8b"
    ollama_base_url: str = "http://localhost:11434"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_api_key: str = ""
    ai_timeout_seconds: float = 60.0
    ai_max_history_messages: int = 20

    transcription_provider: Literal["disabled", "openai_compatible"] = "disabled"
    transcription_base_url: str = "https://api.openai.com/v1"
    transcription_api_key: str = ""
    transcription_model: str = "whisper-1"
    max_audio_bytes: int = 15 * 1024 * 1024

    # --- Storage -------------------------------------------------------------
    temp_storage_dir: str = "./var/tmp-audio"
    # Audio from recordings that were never saved or discarded is removed after this many days.
    voice_retention_days: int = 30

    # --- Safety & policy -------------------------------------------------------
    # Human-led escalation. Notifying a therapist about a safety alert must be
    # approved clinically and legally before it is switched on.
    escalation_notify_therapist: bool = False
    escalation_notify_platform_admins: bool = True
    # Days after which an unanswered disconnection request is processed automatically.
    disconnect_auto_process_days: int = 7
    adult_age: int = 18
    min_client_age: int = 13

    @model_validator(mode="after")
    def _check_production_secrets(self) -> "Settings":
        if self.environment == "production":
            if self.secret_key.startswith("dev-insecure"):
                raise ValueError("TETHER_SECRET_KEY must be set in production")
            if self.data_encryption_key == Settings.model_fields["data_encryption_key"].default:
                raise ValueError("TETHER_DATA_ENCRYPTION_KEY must be set in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
