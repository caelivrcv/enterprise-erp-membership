from functools import lru_cache

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ERP_", env_file=".env", extra="ignore", populate_by_name=True
    )

    environment: str = "development"
    database_url: str = Field(validation_alias=AliasChoices("ERP_DATABASE_URL", "DATABASE_URL"))
    base_url: str = "http://127.0.0.1:8000"
    cookie_secure: bool = False
    session_hours: int = Field(default=8, ge=1, le=24)

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_postgres_url(cls, value):
        # Common mirror/VM environments supply the unqualified PostgreSQL scheme.
        if isinstance(value, str):
            for scheme in ("postgres://", "postgresql://"):
                if value.startswith(scheme):
                    return "postgresql+psycopg://" + value[len(scheme) :]
        return value

    def validate_runtime(self):
        if self.environment not in {"development", "test", "production"}:
            raise ValueError("ERP_ENVIRONMENT must be development, test, or production")
        if not self.database_url.startswith("postgresql+psycopg://"):
            raise ValueError("PostgreSQL with psycopg is required")
        if self.environment == "production" and (
            not self.cookie_secure or not self.base_url.startswith("https://")
        ):
            raise ValueError("Production requires HTTPS and secure cookies")


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.validate_runtime()
    return settings
