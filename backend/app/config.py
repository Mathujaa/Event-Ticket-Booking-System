from dataclasses import dataclass
from functools import lru_cache
import os
from pathlib import Path
import secrets

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env", override=False)

_PLACEHOLDER_SECRETS = {
    "",
    "replace-with-a-strong-random-secret-key",
    "change-me-in-local-env",
}


def _parse_bool(value: str | None, default: bool = False) -> bool:
    """Convert an environment string into a boolean value."""
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_secret_key(environment: str) -> str:
    """Load SECRET_KEY from environment and forbid insecure defaults in production."""
    configured = os.getenv("SECRET_KEY", "").strip()
    if environment.lower() == "production":
        if configured in _PLACEHOLDER_SECRETS:
            raise ValueError(
                "SECRET_KEY environment variable must be configured with a strong "
                "random secret in production."
            )
        return configured

    if configured in _PLACEHOLDER_SECRETS:
        return secrets.token_urlsafe(32)
    return configured


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    app_name: str
    app_version: str
    environment: str
    debug: bool
    database_url: str
    secret_key: str
    jwt_algorithm: str
    access_token_expire_minutes: int


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings loaded from environment variables."""
    environment = os.getenv("ENVIRONMENT", "development").strip() or "development"
    return Settings(
        app_name=os.getenv("APP_NAME", "Event Ticket Booking System"),
        app_version=os.getenv("APP_VERSION", "0.1.0"),
        environment=environment,
        debug=_parse_bool(os.getenv("DEBUG"), default=False),
        database_url=os.getenv("DATABASE_URL", "sqlite:///./event_booking.db"),
        secret_key=_resolve_secret_key(environment),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        access_token_expire_minutes=int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
        ),
    )
