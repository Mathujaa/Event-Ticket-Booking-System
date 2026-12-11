from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
    )

    @application.get("/api/health", tags=["Health"])
    def health_check(db: Session = Depends(get_db)) -> dict[str, str]:
        """Verify application readiness and database connectivity."""
        db.execute(text("SELECT 1"))
        return {"status": "ok"}

    return application


app = create_app()
