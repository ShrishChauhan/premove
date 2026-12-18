"""API and worker settings from the environment and `.env`."""

from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import PostgresDsn, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict

# The `.env.example` value of a secret that has no real value yet.
PLACEHOLDER = "changeme"


# Google's OAuth endpoints. Production refuses any other URL. E2E points them at a fake.
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

# The `.env.example` Lichess client id. Production names the app properly.
LOCAL_LICHESS_CLIENT_ID = "premove-local"


class ProductionConfigError(RuntimeError):
    """Production mode found placeholder or unsafe settings."""


class AppMode(BaseSettings):
    """The run mode alone. It has no required fields, so it reads without a database URL."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "production" hides the API docs and refuses placeholder settings at startup.
    app_env: Literal["local", "production"] = "local"


class Settings(AppMode):
    """Settings from the environment and `.env`.

    Reads `.env` from the working directory. Run the API from the repo root.
    """

    database_url: PostgresDsn
    valkey_url: RedisDsn
    healthz_timeout_s: float = 2.0
    # /healthz checks Postgres at most once per this many seconds per process.
    healthz_cache_s: float = 5.0
    # SQLAlchemy pool per process. docs/reference/connection-budget.md sums them.
    db_pool_size: int = 5
    db_max_overflow: int = 5
    # Requests per user per fixed minute on signed-in routes. Above it the API answers 429.
    rate_limit_per_minute: int = 120
    # The web app's origin. Sign-in and sign-out redirect here.
    app_url: str = "http://127.0.0.1:3000"
    # Secure cookies need https. Local dev on http sets this to false in `.env`.
    cookie_secure: bool = True
    lichess_url: str = "https://lichess.org"
    # A free string that names the app on the Lichess consent screen. No registration.
    lichess_client_id: str = "premove"
    # Google sign-in (OAuth web client). Sign-in with Google stays off while either is the
    # placeholder. Production refuses the placeholders.
    google_client_id: str = PLACEHOLDER
    google_client_secret: str = PLACEHOLDER
    google_auth_url: str = GOOGLE_AUTH_URL
    google_token_url: str = GOOGLE_TOKEN_URL
    google_userinfo_url: str = GOOGLE_USERINFO_URL
    # Web push (VAPID) keys. Push stays off while either key is the placeholder.
    vapid_public_key: str = PLACEHOLDER
    vapid_private_key: str = PLACEHOLDER
    vapid_subject: str = "mailto:changeme@example.com"
    # Coach LLM gateway: an OpenAI-compatible chat endpoint. Off while the key or model is
    # the placeholder. Then every answer is the template text.
    coach_llm_base_url: str = "https://api.groq.com/openai/v1"
    coach_llm_api_key: str = PLACEHOLDER
    coach_llm_model: str = PLACEHOLDER
    coach_llm_timeout_s: float = 10.0
    # Daily budgets in UTC days. Cache hits are free.
    coach_user_daily_answers: int = 20
    coach_daily_tokens: int = 150_000
    coach_daily_requests: int = 900
    # Row G13: offer a loss review to the review arm. Off hides the offer. Both arms still log.
    loss_review_enabled: bool = False
    # c9 PR A: store the graded score of own-game solves. Off ignores the sent score.
    graded_scoring_enabled: bool = False
    # c8 PR 4: one slide item per daily session in the G14 slide arm. Both arms still log.
    slide_items_enabled: bool = False
    # c12c: send the idea of the slide item. Off clears it. The build logs it either way.
    slide_ideas_enabled: bool = False

    @property
    def push_enabled(self) -> bool:
        """True when both VAPID keys hold real values."""
        return PLACEHOLDER not in (self.vapid_public_key, self.vapid_private_key)

    @property
    def google_enabled(self) -> bool:
        """True when the Google client id and secret hold real values."""
        return PLACEHOLDER not in (self.google_client_id, self.google_client_secret)

    @property
    def coach_llm_enabled(self) -> bool:
        """True when the coach LLM key and model hold real values."""
        return PLACEHOLDER not in (self.coach_llm_api_key, self.coach_llm_model)


def production_problems(settings: Settings) -> list[str]:
    """Return the names of the fields that break a production rule.

    Applies the rules whatever `app_env` says. Names only, never values, because
    the URLs hold passwords. Coach LLM placeholders pass: the LLM stays off until
    its eval gate passes.
    """
    db = urlsplit(str(settings.database_url))
    valkey = urlsplit(str(settings.valkey_url))
    failed = {
        "cookie_secure": not settings.cookie_secure,
        "app_url": not settings.app_url.startswith("https://"),
        "lichess_url": not settings.lichess_url.startswith("https://"),
        "lichess_client_id": settings.lichess_client_id == LOCAL_LICHESS_CLIENT_ID
        or PLACEHOLDER in settings.lichess_client_id,
        "database_url": PLACEHOLDER in (db.username, db.password),
        "valkey_url": valkey.password in (None, "", PLACEHOLDER),
        "vapid_public_key": PLACEHOLDER in settings.vapid_public_key,
        "vapid_private_key": PLACEHOLDER in settings.vapid_private_key,
        "vapid_subject": PLACEHOLDER in settings.vapid_subject,
        "google_client_id": PLACEHOLDER in settings.google_client_id,
        "google_client_secret": PLACEHOLDER in settings.google_client_secret,
        "google_auth_url": settings.google_auth_url != GOOGLE_AUTH_URL,
        "google_token_url": settings.google_token_url != GOOGLE_TOKEN_URL,
        "google_userinfo_url": settings.google_userinfo_url != GOOGLE_USERINFO_URL,
    }
    return [field for field, bad in failed.items() if bad]


@lru_cache
def get_settings() -> Settings:
    """Return the settings, read once.

    Used as a FastAPI dependency, so tests replace it with `dependency_overrides`.

    Raises:
        ProductionConfigError: `APP_ENV=production` and a production rule fails.
    """
    settings = Settings()
    # Not a Pydantic validator: its errors print the input, which holds passwords.
    if settings.app_env == "production" and (problems := production_problems(settings)):
        raise ProductionConfigError(f"Production settings fail: {', '.join(problems)}")
    return settings
