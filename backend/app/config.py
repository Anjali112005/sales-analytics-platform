"""All settings come from environment variables (or backend/.env)."""
import logging
import secrets
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger("app")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env", extra="ignore"
    )

    mongodb_uri: str = "mock://"
    mongodb_db: str = "sales_analytics"
    jwt_secret: str = ""
    jwt_hours: int = 12
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    cors_origins: str = "http://localhost:5173"
    max_upload_mb: int = 10
    max_rows: int = 100_000


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    if len(settings.jwt_secret) < 32:
        settings.jwt_secret = secrets.token_hex(32)
        log.warning("JWT_SECRET is missing or short: using a temporary one. "
                    "Everyone is signed out when the server restarts.")
    return settings
