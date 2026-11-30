"""Configuration and runtime settings for Dhwani."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gnani_api_key: str = ""
    sarvam_api_key: str = ""
    dhwani_host: str = "127.0.0.1"
    dhwani_port: int = 8000

    gnani_base_url: str = "https://api.vachana.ai"
    sarvam_base_url: str = "https://api.sarvam.ai"


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
