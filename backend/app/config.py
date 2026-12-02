from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "VoxFlow"
    environment: str = "development"
    voice_mode: Literal["gemini", "mock"] = "mock"
    gemini_api_key: str | None = None
    gemini_live_model: str = "gemini-4-live"
    supabase_url: str | None = None
    supabase_key: str | None = None
    cors_origins: list[str] = ["http://localhost:3000"]

    @model_validator(mode="after")
    def validate_supabase_credentials(self) -> "Settings":
        if bool(self.supabase_url) != bool(self.supabase_key):
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be configured together")
        if self.voice_mode == "gemini" and not self.gemini_api_key:
            raise ValueError("GEMINI_API_KEY is required when VOICE_MODE=gemini")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
