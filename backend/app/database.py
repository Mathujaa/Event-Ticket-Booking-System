from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured for the given database URL."""
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    return create_engine(database_url, connect_args=connect_args)


def create_session_factory(db_engine: Engine) -> sessionmaker[Session]:
    """Create a configured SQLAlchemy session factory bound to an engine."""
    return sessionmaker(autocommit=False, autoflush=False, bind=db_engine)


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
