"""Application settings loaded from the environment and .env file."""

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Hypixel Ironman Guide app."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    hypixel_api_key: str | None = None
    cache_ttl_seconds: int = 120

    @field_validator("hypixel_api_key")
    @classmethod
    def _normalize_hypixel_api_key(cls, value: str | None) -> str | None:
        """Treat blank or whitespace-only API keys as unset."""
        if value is None:
            return None
        stripped = value.strip()
        return stripped or None


def get_settings() -> Settings:
    """Return a fresh Settings instance (reads .env and the environment)."""
    return Settings()
