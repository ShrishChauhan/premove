from pathlib import Path

import pytest
from test_settings_production import DB_PASSWORD, PLACEHOLDER_ENV, VALID

from premove import config_check


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> pytest.MonkeyPatch:
    # An empty working directory, so no local .env leaks in.
    monkeypatch.chdir(tmp_path)
    return monkeypatch


def test_valid_production_config_passes(
    env: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for key, value in VALID.items():
        env.setenv(key.upper(), str(value))

    assert config_check.main() == 0
    assert capsys.readouterr().out.strip() == "Production config OK"


def test_placeholders_fail_even_in_local_mode(
    env: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for key, value in PLACEHOLDER_ENV.items():
        env.setenv(key, value)
    env.setenv("APP_ENV", "local")

    assert config_check.main() == 1
    out = capsys.readouterr().out
    assert "cookie_secure" in out.splitlines()
    assert "database_url" in out.splitlines()
    assert "changeme" not in out


def test_missing_setting_names_field_without_values(
    env: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env.setenv("DATABASE_URL", f"postgresql://premove:{DB_PASSWORD}@db:5432/premove")
    env.delenv("VALKEY_URL", raising=False)

    assert config_check.main() == 1
    out = capsys.readouterr().out
    assert "valkey_url" in out
    assert DB_PASSWORD not in out
