from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session


VALID_USER_PAYLOAD = {
    "name": "Alice Johnson",
    "email": "Alice.Johnson@Example.com",
    "password": "StrongPassword123",
}


def test_register_user_success(client: TestClient) -> None:
    """POST /api/auth/register should create a user with normalized email and role 'user'."""
    response = client.post("/api/auth/register", json=VALID_USER_PAYLOAD)

    assert response.status_code == 201
    data = response.json()
    assert data["id"] >= 1
    assert data["name"] == "Alice Johnson"
    assert data["email"] == "alice.johnson@example.com"
    assert data["role"] == "user"
    assert "created_at" in data


def test_register_duplicate_email_rejected(client: TestClient) -> None:
    """POST /api/auth/register should reject duplicate emails regardless of case/spaces."""
    first = client.post("/api/auth/register", json=VALID_USER_PAYLOAD)
    assert first.status_code == 201

    duplicate_payload = {
        "name": "Another Alice",
        "email": "  ALICE.JOHNSON@example.com ",
        "password": "AnotherStrongPassword1",
    }
    second = client.post("/api/auth/register", json=duplicate_payload)

    assert second.status_code == 409
    assert "already registered" in second.json()["detail"].lower()


@pytest.mark.parametrize(
    "invalid_email",
    [
        "",
        "plainaddress",
        "@missinglocal.com",
        "alice@",
        "alice@invalid",
    ],
)
def test_register_invalid_email_rejected(
    client: TestClient,
    invalid_email: str,
) -> None:
    """POST /api/auth/register should reject malformed email addresses."""
    payload = {
        "name": "Alice Johnson",
        "email": invalid_email,
        "password": "StrongPassword123",
    }
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "weak_password",
    [
        "",
        "        ",
        "short1",
        "12345678",
        "abcdefgh",
        "OnlyLettersHere",
    ],
)
def test_register_weak_or_empty_password_rejected(
    client: TestClient,
    weak_password: str,
) -> None:
    """POST /api/auth/register should reject empty or weak passwords."""
    payload = {
        "name": "Alice Johnson",
        "email": "alice@example.com",
        "password": weak_password,
    }
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "incomplete_payload",
    [
        {"email": "alice@example.com", "password": "StrongPassword123"},
        {"name": "Alice Johnson", "password": "StrongPassword123"},
        {"name": "Alice Johnson", "email": "alice@example.com"},
        {"name": "   ", "email": "alice@example.com", "password": "StrongPassword123"},
        {},
    ],
)
def test_register_missing_required_fields_rejected(
    client: TestClient,
    incomplete_payload: dict[str, str],
) -> None:
    """POST /api/auth/register should reject requests missing required fields."""
    response = client.post("/api/auth/register", json=incomplete_payload)

    assert response.status_code == 422


def test_register_password_stored_as_secure_hash(
    client: TestClient,
    db_session: Session,
) -> None:
    """Registered user password must be stored as an Argon2 hash, never plaintext."""
    response = client.post("/api/auth/register", json=VALID_USER_PAYLOAD)
    assert response.status_code == 201

    from app.models.user import User

    user = db_session.execute(
        select(User).where(User.email == "alice.johnson@example.com")
    ).scalar_one_or_none()

    assert user is not None
    assert user.password_hash != VALID_USER_PAYLOAD["password"]
    assert user.password_hash.startswith("$argon2")


def test_register_cannot_self_assign_admin_role(
    client: TestClient,
    db_session: Session,
) -> None:
    """Public registration must always assign 'user' role even if 'admin' is sent."""
    payload = {
        **VALID_USER_PAYLOAD,
        "role": "admin",
    }
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 201
    assert response.json()["role"] == "user"

    from app.models.user import User

    user = db_session.execute(
        select(User).where(User.email == "alice.johnson@example.com")
    ).scalar_one()
    assert user.role == "user"


def test_register_and_login_responses_never_expose_password_hash(
    client: TestClient,
) -> None:
    """Neither registration nor login responses should ever contain password fields."""
    register_response = client.post("/api/auth/register", json=VALID_USER_PAYLOAD)
    assert register_response.status_code == 201
    reg_body = register_response.json()
    assert "password" not in reg_body
    assert "password_hash" not in reg_body

    login_response = client.post(
        "/api/auth/login",
        json={
            "email": VALID_USER_PAYLOAD["email"],
            "password": VALID_USER_PAYLOAD["password"],
        },
    )
    assert login_response.status_code == 200
    login_body = login_response.json()
    assert "password" not in login_body
    assert "password_hash" not in login_body
    assert "password" not in login_body.get("user", {})
    assert "password_hash" not in login_body.get("user", {})


def test_login_success_returns_jwt_token(client: TestClient) -> None:
    """POST /api/auth/login should return a valid JWT access token on valid credentials."""
    register_response = client.post("/api/auth/register", json=VALID_USER_PAYLOAD)
    assert register_response.status_code == 201

    login_response = client.post(
        "/api/auth/login",
        json={
            "email": "  alice.johnson@example.com ",
            "password": VALID_USER_PAYLOAD["password"],
        },
    )

    assert login_response.status_code == 200
    data = login_response.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str)
    assert len(data["access_token"]) > 20
    assert data["user"]["email"] == "alice.johnson@example.com"
    assert data["user"]["role"] == "user"


def test_login_incorrect_password_rejected(client: TestClient) -> None:
    """POST /api/auth/login should return 401 with generic message for wrong password."""
    register_response = client.post("/api/auth/register", json=VALID_USER_PAYLOAD)
    assert register_response.status_code == 201

    login_response = client.post(
        "/api/auth/login",
        json={
            "email": VALID_USER_PAYLOAD["email"],
            "password": "WrongPassword123",
        },
    )

    assert login_response.status_code == 401
    assert login_response.json()["detail"] == "Invalid email or password."


def test_login_unregistered_email_rejected(client: TestClient) -> None:
    """POST /api/auth/login should return 401 with generic message for unknown email."""
    login_response = client.post(
        "/api/auth/login",
        json={
            "email": "nobody@example.com",
            "password": "SomePassword123",
        },
    )

    assert login_response.status_code == 401
    assert login_response.json()["detail"] == "Invalid email or password."
