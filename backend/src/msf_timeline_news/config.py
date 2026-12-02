from functools import lru_cache
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from msf_timeline_news.domain.advert import MEMBERSHIP_URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", env_file=".env", extra="ignore")

    name: str = "MSF Timeline News API"
    version: str = "0.1.0"
    environment: Literal["local", "test", "staging", "production"] = "local"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # Defaults to the compose database; required in staging/production. Remote databases that
    # need TLS (e.g. Supabase) take it in the URL: ``?ssl=require`` (asyncpg's parameter).
    database_url: str = "postgresql+asyncpg://msf:msf@127.0.0.1:5433/msf_timeline_news"
    # Small by default: hosted poolers (Supabase's Session pooler) cap clients per project.
    database_pool_size: int = Field(default=5, ge=1)
    database_max_overflow: int = Field(default=5, ge=0)

    # Cloudflare Browser Run credentials keep their provider names (no APP_ prefix).
    cf_account_id: str | None = Field(default=None, validation_alias="CF_ACCOUNT_ID")
    cf_api_token: SecretStr | None = Field(default=None, validation_alias="CF_API_TOKEN")
    # Browser Run answers 429 when requests are closer than ~12 s.
    fetch_min_interval_seconds: float = Field(default=12.0, ge=12.0)
    fetch_max_attempts: int = Field(default=3, ge=1)

    # Advert of the paper: where it links and its UTM tags (no tags while all three are empty).
    advert_url: str = MEMBERSHIP_URL
    advert_utm_source: str = ""
    advert_utm_medium: str = ""
    advert_utm_campaign: str = ""
    # utm_medium of the server-made PDF; advert_utm_medium when empty.
    advert_utm_medium_pdf: str = ""

    @model_validator(mode="after")
    def _require_database_url_outside_local(self) -> Self:
        if self.environment in ("staging", "production") and "database_url" not in (
            self.model_fields_set
        ):
            raise ValueError(
                f"APP_DATABASE_URL must be set when APP_ENVIRONMENT={self.environment}"
            )
        return self

    @property
    def log_json(self) -> bool:
        return self.environment not in ("local", "test")


@lru_cache
def get_settings() -> Settings:
    return Settings()
