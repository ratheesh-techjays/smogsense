"""Application settings, loaded from environment variables or a local .env file."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    # Gemini (read by google-genai / ADK directly from the environment as well).
    google_api_key: str = Field(default="", alias="GOOGLE_API_KEY")
    gemini_model: str = Field(default="gemini-3.8-flash", alias="GEMINI_MODEL")

    # Optional: when set, Google Maps Platform (Air Quality / Geocoding) is used
    # instead of the keyless Open-Meteo provider.
    google_maps_api_key: str = Field(default="", alias="GOOGLE_MAPS_API_KEY")

    cache_ttl_seconds: int = Field(default=900, alias="CACHE_TTL_SECONDS")
    http_timeout_seconds: float = Field(default=10.0, alias="HTTP_TIMEOUT_SECONDS")
    rate_limit_per_minute: int = Field(default=30, alias="RATE_LIMIT_PER_MINUTE")
    cors_origins: list[str] = Field(
        default=["http://localhost:5173", "http://127.0.0.1:5173"], alias="CORS_ORIGINS"
    )

    @property
    def llm_enabled(self) -> bool:
        return bool(self.google_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
