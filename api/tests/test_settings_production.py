from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from premove.settings import (
    ProductionConfigError,
    Settings,
    get_settings,
    production_problems,
)

DB_PASSWORD = "s3cret-db-password"

VALID: dict[str, Any] = {
    "app_env": "production",
    "database_url": f"postgresql://premove:{DB_PASSWORD}@db:5432/premove",
    "valkey_url": "redis://:s3cret-valkey@valkey:6379/0",
    "app_url": "https://premove.example",
    "cookie_secure": True,
    "lichess_url": "https://lichess.org",
    "lichess_client_id": "premove",
    "vapid_public_key": "real-public-key",
    "vapid_private_key": "real-private-key",
    "vapid_subject": "mailto:owner@premove.example",
    "google_client_id": "real-google-client-id",
    "google_client_secret": "real-google-client-secret",
}

# The `.env.example` values. Local dev runs on them.
PLACEHOLDER_ENV = {
    "DATABASE_URL": "postgresql://changeme:changeme@127.0.0.1:5432/premove",
    "VALKEY_URL": "redis://127.0.0.1:6379/0",
    "APP_URL": "http://127.0.0.1:3000",
    "COOKIE_SECURE": "false",
    "LICHESS_CLIENT_ID": "premove-local",
}


def settings(**changes: Any) -> Settings:
    return Settings(**{**VALID, **changes})


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[pytest.MonkeyPatch]:
    # An empty working directory, so no local .env leaks in.
    monkeypatch.chdir(tmp_path)
    for key, value in PLACEHOLDER_ENV.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


def test_valid_production_settings_pass() -> None:
    assert production_problems(settings()) == []


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"cookie_secure": False}, "cookie_secure"),
        ({"app_url": "http://premove.example"}, "app_url"),
        ({"lichess_url": "http://lichess.org"}, "lichess_url"),
        ({"lichess_client_id": "premove-local"}, "lichess_client_id"),
        ({"database_url": "postgresql://changeme:changeme@db:5432/premove"}, "database_url"),
        ({"database_url": "postgresql://premove:changeme@db:5432/premove"}, "database_url"),
        ({"valkey_url": "redis://valkey:6379/0"}, "valkey_url"),
        ({"valkey_url": "redis://:changeme@valkey:6379/0"}, "valkey_url"),
        ({"vapid_public_key": "changeme"}, "vapid_public_key"),
        ({"vapid_private_key": "changeme"}, "vapid_private_key"),
        ({"vapid_subject": "mailto:changeme@example.com"}, "vapid_subject"),
        ({"google_client_id": "changeme"}, "google_client_id"),
        ({"google_client_secret": "changeme"}, "google_client_secret"),
        ({"google_auth_url": "http://127.0.0.1:8091/auth"}, "google_auth_url"),
        ({"google_token_url": "http://127.0.0.1:8091/token"}, "google_token_url"),
        ({"google_userinfo_url": "http://127.0.0.1:8091/userinfo"}, "google_userinfo_url"),
    ],
)
def test_one_broken_rule_names_its_field(change: dict[str, Any], field: str) -> None:
    assert production_problems(settings(**change)) == [field]


def test_coach_llm_placeholders_are_allowed() -> None:
    # The LLM stays off until its eval gate passes. Template answers need no key.
    assert production_problems(settings(coach_llm_api_key="changeme")) == []


def test_local_mode_accepts_every_placeholder(env: pytest.MonkeyPatch) -> None:
    assert get_settings().app_env == "local"


def test_production_mode_refuses_placeholders(env: pytest.MonkeyPatch) -> None:
    env.setenv("APP_ENV", "production")

    with pytest.raises(ProductionConfigError) as caught:
        get_settings()

    message = str(caught.value)
    fields = (
        "cookie_secure",
        "app_url",
        "database_url",
        "valkey_url",
        "lichess_client_id",
        "google_client_id",
        "google_client_secret",
    )
    for field in fields:
        assert field in message


def test_error_names_fields_without_values(env: pytest.MonkeyPatch) -> None:
    env.setenv("APP_ENV", "production")
    env.setenv("DATABASE_URL", f"postgresql://changeme:{DB_PASSWORD}@db:5432/premove")

    with pytest.raises(ProductionConfigError) as caught:
        get_settings()

    assert "database_url" in str(caught.value)
    assert DB_PASSWORD not in str(caught.value)
