"""Application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for NOVA LAB backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_version: str = "0.1.0"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/novalab"
    ai_provider_mode: Literal["mock", "live"] = "mock"
    aitunnel_api_key: str = ""
    aitunnel_base_url: str = "https://api.aitunnel.ru/v1"
    registration_mode: Literal["invite_only", "open"] = "invite_only"
    alpha_invite_code: str = ""
    session_secret: str = "dev-insecure-change-me-in-prod"
    session_cookie_name: str = "novalab_session"
    session_ttl_seconds: int = 60 * 60 * 24 * 7
    cookie_secure: bool = False
    media_root: str = "/data/media"
    seed_admin_login: str = "admin"
    seed_admin_password: str = "ChangeMeAdmin123!"
    reservation_stale_minutes: int = 10
    log_level: str = "INFO"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
