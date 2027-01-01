"""Process settings, read from environment variables and the repository's `.env` file."""

import re
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import Field, field_serializer, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
REDACTED = "***"
# Public value for offline demos. Settings refuse it outside ENVIRONMENT=dev.
DEMO_JWT_SECRET = "clouddesk-demo-only-not-a-real-secret"
MIN_JWT_SECRET_BYTES = 32

_URL_PASSWORD = re.compile(r"(://[^:/?#@]*):.*@")
_URL_SECRET_PARAM = re.compile(r"([?&][^=&]*(?:password|token|secret|key)[^=&]*)=[^&#]*", re.I)


def redact_url(url: str) -> str:
    """Hide the password and any secret query parameters in a connection URL."""
    url = _URL_PASSWORD.sub(rf"\1:{REDACTED}@", url)
    return _URL_SECRET_PARAM.sub(rf"\1={REDACTED}", url)


class Settings(BaseSettings):
    """Every variable in CLAUDE.md section 10.1. The defaults run offline with no API key.

    `model_dump()` and `repr()` are safe to log. Code that connects to a service reads the
    attributes, which hold the real values.
    """

    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )

    demo_mode: bool = True
    environment: Literal["dev", "staging", "prod"] = "dev"
    # Comma-separated in the environment.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    jwt_secret: str = Field(default=DEMO_JWT_SECRET, repr=False)
    supabase_jwt_secret: str = Field(default="", repr=False)

    database_url: str = Field(default="sqlite+aiosqlite:///./data/support.db", repr=False)
    checkpoint_db_path: str = "./data/checkpoints.db"
    redis_url: str = Field(default="", repr=False)
    use_fake_redis: bool = False

    llm_provider: str = "fake"
    llm_api_key: str = Field(default="", repr=False)
    llm_model: str = ""
    embedding_provider: str = "fake"
    embedding_model: str = ""
    embedding_dimensions: int = Field(default=384, gt=0)

    vector_store: Literal["memory", "qdrant"] = "memory"
    qdrant_url: str = Field(default="", repr=False)
    qdrant_api_key: str = Field(default="", repr=False)
    qdrant_collection: str = "clouddesk_knowledge"

    approval_required_for_refunds: bool = True
    max_refund_without_approval: Decimal = Field(default=Decimal(0), ge=0)
    tool_timeout_seconds: float = Field(default=10.0, gt=0)
    rate_limit_per_minute: int = Field(default=120, gt=0)
    sample_data_dir: Path = Path("./sample_data")

    langchain_tracing_v2: bool = False
    langchain_api_key: str = Field(default="", repr=False)
    langchain_project: str = "clouddesk-support"

    @property
    def effective_jwt_secret(self) -> str:
        """The Supabase secret when set, otherwise JWT_SECRET."""
        return self.supabase_jwt_secret or self.jwt_secret

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _require_real_jwt_secret(self) -> Self:
        if self.environment == "dev":
            return self
        secret = self.effective_jwt_secret
        if secret == DEMO_JWT_SECRET or len(secret.encode()) < MIN_JWT_SECRET_BYTES:
            raise ValueError(
                f"Set JWT_SECRET or SUPABASE_JWT_SECRET to a private value of at least "
                f"{MIN_JWT_SECRET_BYTES} bytes when ENVIRONMENT={self.environment}"
            )
        return self

    @field_serializer(
        "jwt_secret", "supabase_jwt_secret", "llm_api_key", "qdrant_api_key", "langchain_api_key"
    )
    def _redact_secret(self, value: str) -> str:
        return REDACTED if value else ""

    @field_serializer("database_url", "redis_url", "qdrant_url")
    def _redact_url(self, value: str) -> str:
        return redact_url(value)


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings. Restart the process after changing `.env`."""
    return Settings()
