"""Config validation tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.config import REPO_ROOT, Settings
from pydantic import ValidationError

from tests.conftest import TEST_HASH, write_env


@pytest.fixture(autouse=True)
def _hermetic_provider_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "VLM_PROVIDER",
        "VLM_FALLBACK_CHAIN",
        "ALLOW_FALLBACKS",
        "ALLOW_OPENCODE_GO",
        "DEEPINFRA_API_KEY",
        "MIMO_API_KEY",
        "OPENCODE_GO_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)


def _settings(tmp_path: Path, **extra: str) -> Settings:
    return Settings(_env_file=write_env(tmp_path, extra=extra))


def test_defaults_and_prices(settings: Settings) -> None:
    assert settings.vlm_provider == "mock"
    assert settings.deepinfra_price_input_per_m == 0.20
    assert settings.deepinfra_price_output_per_m == 0.60
    assert settings.deepinfra_price_cached_per_m == 0.006
    assert settings.run_jobs_inline is True
    assert settings.demo_allowed is True
    assert settings.database_url.startswith("sqlite:///")
    assert settings.data_dir.is_absolute()


def test_placeholder_session_secret_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="SESSION_SECRET"):
        _settings(tmp_path, SESSION_SECRET="replace_me_with_32_byte_random_hex")


def test_short_session_secret_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        _settings(tmp_path, SESSION_SECRET="short-secret")


def test_production_requires_password_hash(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="APP_PASSWORD_HASH"):
        _settings(
            tmp_path,
            APP_ENV="production",
            APP_PASSWORD="a-real-dev-password",
            APP_PASSWORD_HASH="",
        )


def test_production_rejects_mock(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="mock"):
        _settings(tmp_path, APP_ENV="production")


def test_fallback_requires_allow_flag(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="ALLOW_FALLBACKS"):
        _settings(
            tmp_path,
            VLM_PROVIDER="deepinfra",
            DEEPINFRA_API_KEY="test-key",
            VLM_FALLBACK_CHAIN="mimo",
            MIMO_API_KEY="test-key",
        )


def test_opencode_fallback_requires_flag(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="ALLOW_OPENCODE_GO"):
        _settings(
            tmp_path,
            VLM_PROVIDER="deepinfra",
            DEEPINFRA_API_KEY="test-key",
            VLM_FALLBACK_CHAIN="opencode_go",
            ALLOW_FALLBACKS="true",
            OPENCODE_GO_API_KEY="test-key",
        )


def test_primary_key_required(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="DEEPINFRA_API_KEY"):
        _settings(tmp_path, VLM_PROVIDER="deepinfra", DEEPINFRA_API_KEY="replace_me")


def test_model_ids_are_fixed(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="DEEPINFRA_MODEL"):
        _settings(tmp_path, DEEPINFRA_MODEL="some-other-model")
    with pytest.raises(ValidationError, match="MIMO_MODEL"):
        _settings(tmp_path, MIMO_MODEL="mimo-2.6-flash")
    with pytest.raises(ValidationError, match="OPENCODE_GO_MODEL"):
        _settings(tmp_path, OPENCODE_GO_MODEL="gpt-5")


def test_token_and_timeout_bounds(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="VLM_MAX_OUTPUT_TOKENS"):
        _settings(tmp_path, VLM_MAX_OUTPUT_TOKENS="0")
    with pytest.raises(ValidationError, match="VLM_MAX_OUTPUT_TOKENS"):
        _settings(tmp_path, VLM_MAX_OUTPUT_TOKENS="2000")
    with pytest.raises(ValidationError, match="VLM_TOTAL_TIMEOUT_SECONDS"):
        _settings(tmp_path, VLM_TOTAL_TIMEOUT_SECONDS="4")


def test_search_provider_is_allowlisted(tmp_path: Path) -> None:
    # ADR-015 keeps search off by default; an unknown provider name is still a
    # hard error, and selecting one without a key is refused.
    with pytest.raises(ValidationError, match="search_provider"):
        _settings(tmp_path, SEARCH_PROVIDER="deepseek")
    with pytest.raises(ValidationError, match="SEARCH_API_KEY"):
        _settings(tmp_path, SEARCH_PROVIDER="brave", SEARCH_ENABLED="true")
    with pytest.raises(ValidationError, match="SEARCH_ENABLED"):
        _settings(tmp_path, SEARCH_PROVIDER="brave", SEARCH_API_KEY="k")
    settings = _settings(tmp_path)
    assert settings.search_provider == "none"
    assert settings.search_active is False


def test_google_auth_requires_client_and_allowlist(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="GOOGLE_CLIENT_ID"):
        _settings(tmp_path, AUTH_MODE="google")
    with pytest.raises(ValidationError, match="GOOGLE_CLIENT_SECRET"):
        _settings(
            tmp_path, AUTH_MODE="google", GOOGLE_CLIENT_ID="client.apps.googleusercontent.com"
        )
    with pytest.raises(ValidationError, match="GOOGLE_ALLOWED_EMAILS"):
        _settings(
            tmp_path,
            AUTH_MODE="google",
            GOOGLE_CLIENT_ID="client.apps.googleusercontent.com",
            GOOGLE_CLIENT_SECRET="secret",
        )
    settings = _settings(
        tmp_path,
        AUTH_MODE="both",
        GOOGLE_CLIENT_ID="client.apps.googleusercontent.com",
        GOOGLE_CLIENT_SECRET="secret",
        GOOGLE_ALLOWED_EMAILS="Friend@Example.com, second@example.com",
    )
    assert settings.google_enabled is True
    assert settings.allowed_emails == {"friend@example.com", "second@example.com"}
    assert settings.resolved_oauth_redirect_uri.endswith("/api/auth/google/callback")


def test_numeric_cost_cap_required(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _settings(tmp_path, DAILY_COST_CAP_USD="not-a-number")


def test_upload_limits(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="MAX_UPLOAD_MB"):
        _settings(tmp_path, MAX_UPLOAD_MB="21")
    with pytest.raises(ValidationError, match="IMAGE_MAX_EDGE"):
        _settings(tmp_path, IMAGE_MAX_EDGE="2000")


def test_relative_paths_resolve_to_repo_root(tmp_path: Path) -> None:
    settings = _settings(tmp_path, DATA_DIR="./data/test-relative")
    assert settings.data_dir == (REPO_ROOT / "data" / "test-relative").resolve()


def test_production_disables_demo(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path,
        APP_ENV="production",
        APP_PASSWORD="",
        APP_PASSWORD_HASH=TEST_HASH,
        ALLOW_DEMO="true",
        VLM_PROVIDER="deepinfra",
        DEEPINFRA_API_KEY="test-key",
    )
    assert settings.demo_allowed is False
