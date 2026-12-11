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


def _parse_cors_origins(value: str | None, environment: str) -> tuple[str, ...]:
    """Parse comma-separated CORS origins and forbid wildcard '*' in production."""
    raw = (
        value
        if value is not None
        else "http://localhost:5173,http://127.0.0.1:5173"
    )
    origins = tuple(item.strip() for item in raw.split(",") if item.strip())
    if environment.lower() == "production" and "*" in origins:
        raise ValueError("Wildcard '*' CORS origin is not allowed in production.")
    return origins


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
    cors_allowed_origins: tuple[str, ...]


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
        cors_allowed_origins=_parse_cors_origins(
            os.getenv("CORS_ALLOWED_ORIGINS"),
            environment,
        ),
    )
