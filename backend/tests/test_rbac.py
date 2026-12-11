from collections.abc import Generator
from datetime import timedelta

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.dependencies.auth import require_role
from app.models.user import User


@pytest.fixture()
def rbac_client(
    test_session_factory: sessionmaker[Session],
) -> Generator[TestClient, None, None]:
    """Build a test-only FastAPI app with an admin-protected endpoint."""
    test_app = FastAPI()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_factory()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = override_get_db

    @test_app.get("/_test/admin-only")
    def admin_only_endpoint(
        current_admin: User = Depends(require_role("admin")),
    ) -> dict[str, object]:
        return {
            "id": current_admin.id,
            "email": current_admin.email,
            "role": current_admin.role,
        }

    with TestClient(test_app) as client:
        yield client


def _seed_user(db_session: Session, email: str, role: str) -> User:
    """Insert a user with a specified role directly into the test database."""
    user = User(
        name="Test Account",
        email=email,
        password_hash=hash_password("StrongPassword123"),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def test_admin_jwt_allows_access_to_admin_route(
    rbac_client: TestClient,
    db_session: Session,
) -> None:
    """A valid JWT belonging to an admin user should access an admin-protected route."""
    admin = _seed_user(db_session, "admin@example.com", role="admin")
    token = create_access_token(subject=str(admin.id), role="admin")

    response = rbac_client.get(
        "/_test/admin-only",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "admin@example.com"
    assert response.json()["role"] == "admin"


def test_normal_user_receives_403_on_admin_route(
    rbac_client: TestClient,
    db_session: Session,
) -> None:
    """A normal user JWT must receive HTTP 403 when accessing an admin-protected route."""
    normal_user = _seed_user(db_session, "user@example.com", role="user")
    token = create_access_token(subject=str(normal_user.id), role="user")

    response = rbac_client.get(
        "/_test/admin-only",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403


def test_unauthenticated_request_receives_401(rbac_client: TestClient) -> None:
    """Requests without Authorization credentials must receive HTTP 401."""
    response = rbac_client.get("/_test/admin-only")

    assert response.status_code == 401


@pytest.mark.parametrize(
    "token_mode",
    ["malformed", "tampered", "expired"],
)
def test_invalid_expired_or_tampered_jwt_rejected(
    rbac_client: TestClient,
    db_session: Session,
    token_mode: str,
) -> None:
    """Invalid, expired, and tampered JWT tokens must be rejected with HTTP 401."""
    admin = _seed_user(db_session, "admin.jwt@example.com", role="admin")

    if token_mode == "malformed":
        token = "not.a.valid.jwt"
    elif token_mode == "tampered":
        valid_token = create_access_token(subject=str(admin.id), role="admin")
        token = f"{valid_token}tampered"
    else:
        token = create_access_token(
            subject=str(admin.id),
            role="admin",
            expires_delta=timedelta(seconds=-10),
        )

    response = rbac_client.get(
        "/_test/admin-only",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_deleted_or_nonexistent_user_token_rejected(
    rbac_client: TestClient,
    db_session: Session,
) -> None:
    """A valid JWT for a deleted or nonexistent user must be rejected with HTTP 401."""
    admin = _seed_user(db_session, "deleted.admin@example.com", role="admin")
    token = create_access_token(subject=str(admin.id), role="admin")

    db_session.delete(admin)
    db_session.commit()

    response = rbac_client.get(
        "/_test/admin-only",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_authorization_checks_database_role_not_jwt_claim(
    rbac_client: TestClient,
    db_session: Session,
) -> None:
    """RBAC must enforce the user's current database role rather than the JWT claim."""
    normal_user = _seed_user(db_session, "forged.claim@example.com", role="user")
    forged_role_token = create_access_token(
        subject=str(normal_user.id),
        role="admin",
    )

    response = rbac_client.get(
        "/_test/admin-only",
        headers={"Authorization": f"Bearer {forged_role_token}"},
    )

    assert response.status_code == 403


def test_public_registration_cannot_create_admin_account(
    client: TestClient,
    db_session: Session,
) -> None:
    """Public registration must never create an admin or expose an admin register route."""
    reg_response = client.post(
        "/api/auth/register",
        json={
            "name": "Wannabe Admin",
            "email": "wannabe@example.com",
            "password": "StrongPassword123",
            "role": "admin",
        },
    )
    assert reg_response.status_code == 201
    assert reg_response.json()["role"] == "user"

    admin_route_response = client.post(
        "/api/auth/admin/register",
        json={
            "name": "Direct Admin",
            "email": "direct.admin@example.com",
            "password": "StrongPassword123",
        },
    )
    assert admin_route_response.status_code == 404
