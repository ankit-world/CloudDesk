"""F14: settings run offline by default and never expose secrets."""

import pytest
from pydantic import ValidationError

from app.core.config import DEMO_JWT_SECRET, Settings, get_settings, redact_url

PRIVATE_SECRET = "private-value-" + "x" * 32


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    """Ignore the developer's own environment and `.env` file."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_f14_defaults_need_no_key_or_service():
    settings = Settings()
    assert settings.demo_mode is True
    assert settings.llm_provider == settings.embedding_provider == "fake"
    assert settings.vector_store == "memory"
    assert settings.database_url.startswith("sqlite+aiosqlite")
    assert settings.llm_api_key == settings.redis_url == ""


def test_f9_refunds_need_approval_by_default():
    settings = Settings()
    assert settings.approval_required_for_refunds is True
    assert settings.max_refund_without_approval == 0


def test_f14_reads_the_environment(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")
    settings = Settings()
    assert settings.demo_mode is False
    assert settings.llm_provider == "anthropic"
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


def test_f14_reads_env_file_and_blank_values_keep_defaults(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text("LLM_MODEL=from-file\nRATE_LIMIT_PER_MINUTE=\nUNKNOWN=1\n")
    settings = Settings(_env_file=env_file)
    assert settings.llm_model == "from-file"
    assert settings.rate_limit_per_minute == 120


def test_get_settings_is_cached(monkeypatch):
    first = get_settings()
    monkeypatch.setenv("LLM_MODEL", "changed")
    assert get_settings() is first


def test_n1_supabase_secret_takes_precedence():
    assert Settings(jwt_secret="a").effective_jwt_secret == "a"
    assert Settings(jwt_secret="a", supabase_jwt_secret="b").effective_jwt_secret == "b"


@pytest.mark.parametrize("environment", ["staging", "prod"])
@pytest.mark.parametrize("secret", [DEMO_JWT_SECRET, "too-short"])
def test_n1_deployed_environment_rejects_weak_jwt_secret(environment, secret):
    with pytest.raises(ValidationError, match="JWT_SECRET") as error:
        Settings(environment=environment, jwt_secret=secret)
    assert secret not in str(error.value)


def test_n1_deployed_environment_accepts_private_secret():
    assert Settings(environment="prod", jwt_secret=PRIVATE_SECRET).environment == "prod"


def test_secrets_are_redacted_when_dumped_but_usable_as_attributes():
    settings = Settings(
        jwt_secret="hide-1",
        supabase_jwt_secret="hide-2",
        llm_api_key="hide-3",
        qdrant_api_key="hide-4",
        langchain_api_key="hide-5",
        database_url="postgresql+asyncpg://user:hide-6@db:5432/app",
        redis_url="redis://:hide-7@redis:6379/0",
        qdrant_url="https://qdrant.test?api_key=hide-8",
    )
    for output in (str(settings.model_dump()), settings.model_dump_json(), repr(settings)):
        assert "hide-" not in output
    assert settings.llm_api_key == "hide-3"
    assert "hide-6" in settings.database_url


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql://u:p@ss/w:rd@db/app", "postgresql://u:***@db/app"),
        ("postgresql://db/app?password=x&ssl=true", "postgresql://db/app?password=***&ssl=true"),
        ("redis://redis:6379/0", "redis://redis:6379/0"),
        ("sqlite+aiosqlite:///./data/support.db", "sqlite+aiosqlite:///./data/support.db"),
        ("", ""),
    ],
)
def test_redact_url(url, expected):
    assert redact_url(url) == expected
