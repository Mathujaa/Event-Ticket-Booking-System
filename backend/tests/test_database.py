from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, String, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import Base, engine as app_engine, get_db
from app.main import app


class PersistenceProbe(Base):
    """Temporary ORM model used solely to verify SQLite persistence in tests."""

    __tablename__ = "persistence_probes"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String(100), nullable=False)


def test_database_connectivity(db_session: Session) -> None:
    """Database session should execute a basic SQLite query successfully."""
    result = db_session.execute(text("SELECT 1")).scalar_one()

    assert result == 1


def test_database_persistence_across_sessions(
    test_session_factory: sessionmaker[Session],
    test_db_path: Path,
) -> None:
    """Data committed in one session should persist in a separate session on disk."""
    writer_session = test_session_factory()
    try:
        probe = PersistenceProbe(label="persisted-record")
        writer_session.add(probe)
        writer_session.commit()
        saved_id = probe.id
    finally:
        writer_session.close()

    reader_session = test_session_factory()
    try:
        fetched = reader_session.get(PersistenceProbe, saved_id)
        assert fetched is not None
        assert fetched.label == "persisted-record"
    finally:
        reader_session.close()

    assert test_db_path.exists()


def test_testing_database_is_isolated_from_application_database(
    client: TestClient,
    test_database_url: str,
    test_db_path: Path,
) -> None:
    """Test database must point to a temporary file distinct from the app database."""
    settings = get_settings()

    assert settings.database_url.startswith("sqlite:///")
    assert str(app_engine.url) == settings.database_url
    assert test_database_url != settings.database_url
    assert get_db in app.dependency_overrides

    app_db_relative = settings.database_url.removeprefix("sqlite:///")
    app_db_path = Path(app_db_relative).resolve()
    assert test_db_path.resolve() != app_db_path

    response = client.get("/api/health")
    assert response.status_code == 200
    assert test_db_path.exists()
