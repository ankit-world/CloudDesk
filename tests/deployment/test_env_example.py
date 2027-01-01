"""F14: `.env.example` is complete, safe to commit, and runs offline when copied unchanged."""

import pytest
from dotenv import dotenv_values

from app.core.config import REPO_ROOT, Settings

ENV_EXAMPLE = REPO_ROOT / ".env.example"
SECRETS = [
    "JWT_SECRET",
    "SUPABASE_JWT_SECRET",
    "LLM_API_KEY",
    "QDRANT_API_KEY",
    "LANGCHAIN_API_KEY",
]


def test_f14_lists_exactly_the_settings():
    assert set(dotenv_values(ENV_EXAMPLE)) == {name.upper() for name in Settings.model_fields}


@pytest.mark.parametrize("name", SECRETS)
def test_secrets_are_blank(name):
    assert dotenv_values(ENV_EXAMPLE)[name] == ""


def test_f14_unchanged_copy_matches_the_defaults(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    from_example = Settings(_env_file=ENV_EXAMPLE)
    defaults = Settings()
    for name in Settings.model_fields:
        assert getattr(from_example, name) == getattr(defaults, name), name
