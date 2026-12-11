from collections.abc import Callable, Generator
import random
import time
from typing import Any, TypeVar

from sqlalchemy import Engine, NullPool, create_engine, event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

T = TypeVar("T")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured with SQLite FK and concurrency pragmas."""
    is_sqlite = database_url.startswith("sqlite")
    connect_args: dict[str, object] = {}
    engine_kwargs: dict[str, object] = {}
    if is_sqlite:
        connect_args["check_same_thread"] = False
        connect_args["timeout"] = 30.0
        if ":memory:" not in database_url:
            engine_kwargs["poolclass"] = NullPool

    db_engine = create_engine(
        database_url,
        connect_args=connect_args,
        **engine_kwargs,
    )

    if is_sqlite:

        @event.listens_for(db_engine, "connect")
        def _configure_sqlite_connection(dbapi_connection: Any, _: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return db_engine


def create_session_factory(db_engine: Engine) -> sessionmaker[Session]:
    """Create a configured SQLAlchemy session factory bound to an engine."""
    return sessionmaker(autocommit=False, autoflush=False, bind=db_engine)


def run_with_sqlite_retry(
    db: Session,
    operation: Callable[[], T],
    max_attempts: int = 6,
) -> T:
    """Execute a transactional operation, retrying transient SQLite lock errors."""
    for attempt in range(max_attempts):
        try:
            return operation()
        except OperationalError as exc:
            db.rollback()
            message = str(exc).lower()
            is_lock_error = "locked" in message or "busy" in message
            if not is_lock_error or attempt == max_attempts - 1:
                raise
            time.sleep(0.015 * (attempt + 1) + random.uniform(0.0, 0.01))

    raise RuntimeError("Unreachable retry loop termination")


engine = create_db_engine(get_settings().database_url)
SessionLocal = create_session_factory(engine)


def init_db(target_engine: Engine | None = None) -> None:
    """Import ORM models and create database tables if they do not exist."""
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=target_engine or engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session per request and ensure it closes afterward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
