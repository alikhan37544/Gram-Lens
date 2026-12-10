"""Application settings.

Loads `ENV_FILE`, or the repo-root `.env` followed by `apps/api/.env`
(later wins), and fails fast on unsafe or inconsistent provider configuration.
Never log secret values.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"

PLACEHOLDER_MARKERS = ("replace_me", "change_me", "changeme", "your_")

DEEPINFRA_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
MIMO_MODEL = "mimo-v2.6-flash"
OPENCODE_GO_MODEL = "deepseek-v4.1-flash"

AppEnv = Literal["development", "test", "production"]
ProviderName = Literal["deepinfra", "mimo", "opencode_go", "mock"]


def _secret_value(value: SecretStr | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, SecretStr):
        return value.get_secret_value().strip()
    return value.strip()


def _is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return not lowered or any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def _resolve_repo_path(value: Path) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve()


class Settings(BaseSettings):
    """Typed environment settings for the GramLens API."""

    model_config = SettingsConfigDict(
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_env: AppEnv = "development"
    app_name: str = "GramLens"
    app_base_url: str = "http://localhost:3000"
    api_base_url: str = "http://localhost:8000"
    timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"

    # Auth
    app_password: SecretStr | None = None
    app_password_hash: SecretStr | None = None
    session_secret: SecretStr | None = None
    session_cookie_name: str = "gramlens_session"

    # Storage
    data_dir: Path = Path("./data")
    database_url: str = "sqlite:///./data/app.db"
    nutrition_db_path: Path = Path("./data/nutrition.db")
    photo_storage_dir: Path = Path("./data/photos")

    # Uploads
    max_photos_per_meal: int = 4
    max_photos_scale_mode: int = 8
    max_upload_mb: int = 10
    label_max_edge: int = 1280
    image_max_edge: int = 1024
    image_quality: float = 0.8

    # VLM routing
    vlm_provider: ProviderName = "deepinfra"
    vlm_fallback_chain: str = "none"
    allow_fallbacks: bool = False
    allow_opencode_go: bool = False
    vlm_reasoning_effort: str = "none"
    vlm_max_output_tokens: int = 1600
    vlm_temperature: float = 0.2
    vlm_timeout_seconds: int = 20
    vlm_max_retries: int = 1
    vlm_total_timeout_seconds: int = 45

    # DeepInfra
    deepinfra_api_key: SecretStr | None = None
    deepinfra_base_url: str = "https://api.deepinfra.com/v1/openai"
    deepinfra_model: str = DEEPINFRA_MODEL
    deepinfra_service_tier: str = "standard"
    deepinfra_prompt_cache_key: str = "gramlens-stage1-v1"
    deepinfra_timeout_seconds: float = 20
    deepinfra_price_input_per_m: float = 0.20
    deepinfra_price_output_per_m: float = 0.60
    deepinfra_price_cached_per_m: float = 0.006

    # MiMo Token Plan
    mimo_api_key: SecretStr | None = None
    mimo_base_url: str = "https://token-plan-sgp.xiaomimimo.com/v1"
    mimo_model: str = MIMO_MODEL
    mimo_reasoning_effort: str = "none"
    mimo_timeout_seconds: float = 8
    # Budget-only estimate (Token Plan bills credits, not USD).
    mimo_price_input_per_m: float = 0.20
    mimo_price_output_per_m: float = 0.60

    # OpenCode Go
    opencode_go_api_key: SecretStr | None = None
    opencode_go_base_url: str = "https://opencode.ai/inference/go/openai/v1"
    opencode_go_model: str = OPENCODE_GO_MODEL
    opencode_go_reasoning_effort: str = "none"
    opencode_go_user_agent: str = "gramlens/0.1"
    opencode_go_timeout_seconds: float = 8
    # Budget-only estimate (Go bills against an allowance).
    opencode_go_price_input_per_m: float = 0.20
    opencode_go_price_output_per_m: float = 0.60

    # Search (disabled for the MVP)
    search_provider: str = "none"

    # Cost caps
    daily_cost_cap_usd: float = 0.50
    monthly_cost_cap_usd: float = 10.00
    max_cost_per_meal_usd: float = 0.005

    # Per-user analyze rate limit. Keep the shipped default at 10/hour; raise
    # it only on a throwaway local instance used for a dataset benchmark.
    analyze_rate_limit_per_hour: int = 10

    # Jobs / demo
    run_jobs_inline: bool = False
    allow_demo: bool = True

    @field_validator("data_dir", "nutrition_db_path", "photo_storage_dir", mode="after")
    @classmethod
    def _resolve_paths(cls, value: Path) -> Path:
        return _resolve_repo_path(value)

    @field_validator("log_level")
    @classmethod
    def _upper_log_level(cls, value: str) -> str:
        return value.upper()

    @field_validator("vlm_fallback_chain")
    @classmethod
    def _normalize_chain(cls, value: str) -> str:
        return (value or "none").strip()

    @model_validator(mode="after")
    def _validate_contract(self) -> Settings:
        production = self.app_env == "production"

        # --- Auth ---
        session_secret = _secret_value(self.session_secret)
        if _is_placeholder(session_secret):
            raise ValueError("SESSION_SECRET must be a non-placeholder secret of >= 32 chars")
        if len(session_secret) < 32:
            raise ValueError("SESSION_SECRET must be at least 32 characters")

        password = _secret_value(self.app_password)
        password_hash = _secret_value(self.app_password_hash)
        if production:
            if _is_placeholder(password_hash):
                raise ValueError("APP_PASSWORD_HASH is required in production")
        else:
            if not password_hash and _is_placeholder(password):
                raise ValueError(
                    "Set APP_PASSWORD (development) or APP_PASSWORD_HASH; placeholders are rejected"
                )
        if password and _is_placeholder(password):
            raise ValueError("APP_PASSWORD is a placeholder; set a real password or a hash")

        # --- Provider models (fixed by contract) ---
        if self.deepinfra_model != DEEPINFRA_MODEL:
            raise ValueError(f"DEEPINFRA_MODEL must be {DEEPINFRA_MODEL}")
        if self.mimo_model != MIMO_MODEL:
            raise ValueError(f"MIMO_MODEL must be {MIMO_MODEL}")
        if self.opencode_go_model != OPENCODE_GO_MODEL:
            raise ValueError(f"OPENCODE_GO_MODEL must be {OPENCODE_GO_MODEL}")

        if self.vlm_reasoning_effort != "none":
            raise ValueError('VLM_REASONING_EFFORT must be "none" for Stage 1/2')
        if self.mimo_reasoning_effort != "none":
            raise ValueError('MIMO_REASONING_EFFORT must be "none"')
        if self.opencode_go_reasoning_effort != "none":
            raise ValueError('OPENCODE_GO_REASONING_EFFORT must be "none"')

        if not 256 <= self.vlm_max_output_tokens <= 1600:
            raise ValueError("VLM_MAX_OUTPUT_TOKENS must be between 256 and 1600")
        if not 5 <= self.vlm_total_timeout_seconds <= 60:
            raise ValueError("VLM_TOTAL_TIMEOUT_SECONDS must be between 5 and 60")
        if not 0 <= self.vlm_max_retries <= 1:
            raise ValueError("VLM_MAX_RETRIES must be 0 or 1 (primary only, never a loop)")
        if not 0.0 <= self.vlm_temperature <= 2.0:
            raise ValueError("VLM_TEMPERATURE must be between 0 and 2")
        if self.vlm_timeout_seconds <= 0:
            raise ValueError("VLM_TIMEOUT_SECONDS must be positive")

        # --- Fallback chain ---
        chain = self.fallback_providers
        if len(set(chain)) != len(chain):
            raise ValueError("VLM_FALLBACK_CHAIN contains duplicates")
        invalid = [name for name in chain if name not in {"mimo", "opencode_go"}]
        if invalid:
            raise ValueError(
                "VLM_FALLBACK_CHAIN may only contain 'mimo,opencode_go' or 'none'"
            )
        if self.vlm_provider == "mock":
            if production:
                raise ValueError("VLM_PROVIDER=mock is not allowed in production")
            if chain:
                raise ValueError("VLM_PROVIDER=mock cannot be combined with fallbacks")
        if chain and not self.allow_fallbacks:
            raise ValueError("ALLOW_FALLBACKS must be true when VLM_FALLBACK_CHAIN is set")
        if "opencode_go" in chain and not self.allow_opencode_go:
            raise ValueError("ALLOW_OPENCODE_GO must be true to use the OpenCode Go fallback")
        if self.vlm_provider == "opencode_go" and not self.allow_opencode_go:
            raise ValueError("ALLOW_OPENCODE_GO must be true for the OpenCode Go primary")

        required = {self.vlm_provider, *chain}
        keys = {
            "deepinfra": _secret_value(self.deepinfra_api_key),
            "mimo": _secret_value(self.mimo_api_key),
            "opencode_go": _secret_value(self.opencode_go_api_key),
        }
        for name in required - {"mock"}:
            if _is_placeholder(keys[name]):
                raise ValueError(
                    f"{name.upper()}_API_KEY is required when {name} is selected or in the chain"
                )

        # --- Search ---
        if self.search_provider != "none":
            raise ValueError("SEARCH_PROVIDER must be 'none' for the MVP")

        # --- Uploads ---
        if not 0 < self.image_max_edge <= 1280:
            raise ValueError("IMAGE_MAX_EDGE must be between 1 and 1280")
        if not 0 < self.label_max_edge <= 1280:
            raise ValueError("LABEL_MAX_EDGE must be between 1 and 1280")
        if not 0 < self.max_upload_mb <= 20:
            raise ValueError("MAX_UPLOAD_MB must be between 1 and 20")
        if not 0.1 <= self.image_quality <= 1.0:
            raise ValueError("IMAGE_QUALITY must be between 0.1 and 1.0")
        if not 1 <= self.max_photos_per_meal <= 4:
            raise ValueError("MAX_PHOTOS_PER_MEAL must be between 1 and 4")
        if not self.max_photos_per_meal <= self.max_photos_scale_mode <= 8:
            raise ValueError("MAX_PHOTOS_SCALE_MODE must be between MAX_PHOTOS_PER_MEAL and 8")

        # --- Cost caps ---
        if self.daily_cost_cap_usd <= 0:
            raise ValueError("DAILY_COST_CAP_USD must be positive")
        if self.monthly_cost_cap_usd <= 0:
            raise ValueError("MONTHLY_COST_CAP_USD must be positive")
        if self.max_cost_per_meal_usd <= 0:
            raise ValueError("MAX_COST_PER_MEAL_USD must be positive")
        if self.daily_cost_cap_usd > self.monthly_cost_cap_usd:
            raise ValueError("DAILY_COST_CAP_USD cannot exceed MONTHLY_COST_CAP_USD")
        if self.max_cost_per_meal_usd > self.daily_cost_cap_usd:
            raise ValueError("MAX_COST_PER_MEAL_USD cannot exceed DAILY_COST_CAP_USD")
        if not 1 <= self.analyze_rate_limit_per_hour <= 1000:
            raise ValueError("ANALYZE_RATE_LIMIT_PER_HOUR must be between 1 and 1000")
        for name in (
            "deepinfra_price_input_per_m",
            "deepinfra_price_output_per_m",
            "deepinfra_price_cached_per_m",
        ):
            if getattr(self, name) < 0:
                raise ValueError(f"{name.upper()} cannot be negative")

        if not self.app_base_url.startswith(("http://", "https://")):
            raise ValueError("APP_BASE_URL must be an http(s) URL")

        # Demo is a development convenience only.
        if production and self.allow_demo:
            self.allow_demo = False

        return self

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def fallback_providers(self) -> list[str]:
        raw = (self.vlm_fallback_chain or "none").strip().lower()
        if raw in {"", "none"}:
            return []
        return [part.strip() for part in raw.split(",") if part.strip()]

    @property
    def primary_model(self) -> str:
        return {
            "deepinfra": self.deepinfra_model,
            "mimo": self.mimo_model,
            "opencode_go": self.opencode_go_model,
            "mock": "mock-stage1-v1",
        }[self.vlm_provider]

    @property
    def demo_allowed(self) -> bool:
        return bool(self.allow_demo) and not self.is_production

    def redacted_provider_config(self) -> dict[str, object]:
        """Provider config safe to return in admin health responses."""

        return {
            "primary": self.vlm_provider,
            "primary_model": self.primary_model,
            "fallback_chain": self.fallback_providers,
            "allow_fallbacks": self.allow_fallbacks,
            "allow_opencode_go": self.allow_opencode_go,
            "search_provider": self.search_provider,
            "keys_configured": {
                "deepinfra": bool(_secret_value(self.deepinfra_api_key)),
                "mimo": bool(_secret_value(self.mimo_api_key)),
                "opencode_go": bool(_secret_value(self.opencode_go_api_key)),
            },
            "models": {
                "deepinfra": self.deepinfra_model,
                "mimo": self.mimo_model,
                "opencode_go": self.opencode_go_model,
            },
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings loaded from `ENV_FILE` or the repo-root `.env`."""

    env_file = os.environ.get("ENV_FILE")
    if env_file:
        path = Path(env_file).expanduser()
        if not path.exists():
            raise RuntimeError(f"ENV_FILE does not exist: {path}")
        return Settings(_env_file=path)
    files = tuple(
        path
        for path in (DEFAULT_ENV_FILE, REPO_ROOT / "apps/api/.env")
        if path.exists()
    )
    return Settings(_env_file=files or None)
