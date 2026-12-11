from datetime import timedelta

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
import jwt
import pytest
from sqlalchemy.orm import Session


def test_jwt_token_creation_and_validation() -> None:
    """Valid JWT access tokens should encode user identity, role, and expiration."""
    from app.core.security import create_access_token, decode_access_token

    token = create_access_token(subject="42", role="user")
    payload = decode_access_token(token)

    assert payload["sub"] == "42"
    assert payload["role"] == "user"
    assert "exp" in payload


def test_jwt_expired_token_rejected() -> None:
    """Expired JWT tokens must fail validation."""
    from app.core.security import create_access_token, decode_access_token

    expired_token = create_access_token(
        subject="42",
        role="user",
        expires_delta=timedelta(seconds=-10),
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)


def test_jwt_tampered_token_rejected() -> None:
    """Tampered or malformed JWT tokens must fail validation."""
    from app.core.security import create_access_token, decode_access_token

    token = create_access_token(subject="42", role="user")
    tampered_token = f"{token}tampered"

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered_token)


def test_get_current_user_dependency_valid_and_invalid_tokens(
    db_session: Session,
) -> None:
    """Reusable auth dependency should resolve valid tokens and reject missing/invalid ones."""
    from app.core.security import create_access_token, hash_password
    from app.dependencies.auth import get_current_user
    from app.models.user import User

    user = User(
        name="Token User",
        email="token.user@example.com",
        password_hash=hash_password("StrongPass123"),
        role="user",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    valid_token = create_access_token(subject=str(user.id), role=user.role)
    resolved_user = get_current_user(
        credentials=HTTPAuthorizationCredentials(
            scheme="Bearer", credentials=valid_token
        ),
        db=db_session,
    )
    assert resolved_user.id == user.id
    assert resolved_user.email == "token.user@example.com"

    with pytest.raises(HTTPException) as missing_exc:
        get_current_user(credentials=None, db=db_session)
    assert missing_exc.value.status_code == 401

    expired_token = create_access_token(
        subject=str(user.id),
        role=user.role,
        expires_delta=timedelta(seconds=-5),
    )
    with pytest.raises(HTTPException) as expired_exc:
        get_current_user(
            credentials=HTTPAuthorizationCredentials(
                scheme="Bearer", credentials=expired_token
            ),
            db=db_session,
        )
    assert expired_exc.value.status_code == 401
