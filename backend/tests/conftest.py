from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

import app.models  # noqa: F401
from app.database import Base, create_db_engine, create_session_factory, get_db
from app.main import app


@pytest.fixture()
def test_db_path(tmp_path: Path) -> Path:
    """Provide an isolated temporary SQLite database file path per test."""
    return tmp_path / "test_event_booking.db"


@pytest.fixture()
def test_database_url(test_db_path: Path) -> str:
    """Build the SQLAlchemy SQLite URL for the temporary test database."""
    return f"sqlite:///{test_db_path.as_posix()}"


@pytest.fixture()
def test_engine(test_database_url: str) -> Generator[Engine, None, None]:
    """Create and tear down an isolated SQLAlchemy engine for tests."""
    engine = create_db_engine(test_database_url)
    Base.metadata.create_all(bind=engine)
    try:
        yield engine
    finally:
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def test_session_factory(test_engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to the isolated test engine."""
    return create_session_factory(test_engine)


@pytest.fixture()
def db_session(
    test_session_factory: sessionmaker[Session],
) -> Generator[Session, None, None]:
    """Provide a transactional database session for direct DB tests."""
    session = test_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(
    monkeypatch: pytest.MonkeyPatch,
    test_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient using the isolated test database."""

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr("app.main.init_db", lambda: None)
    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
