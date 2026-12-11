from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import (
    UserLoginRequest,
    UserRegisterRequest,
    normalize_email,
)


def _get_user_by_email(db: Session, email: str) -> User | None:
    """Look up a user record by normalized email address."""
    normalized_email = normalize_email(email)
    return db.execute(
        select(User).where(User.email == normalized_email)
    ).scalar_one_or_none()


def _create_user_with_role(
    db: Session,
    payload: UserRegisterRequest,
    role: str,
) -> User:
    """Create a user with the specified role while enforcing unique emails."""
    normalized_email = normalize_email(str(payload.email))
    if _get_user_by_email(db, normalized_email) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        )

    user = User(
        name=payload.name,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role=role,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered.",
        ) from exc

    db.refresh(user)
    return user


def register_user(db: Session, payload: UserRegisterRequest) -> User:
    """Register a new public user account with the default 'user' role."""
    return _create_user_with_role(db=db, payload=payload, role="user")


def create_admin_user(
    db: Session,
    name: str,
    email: str,
    password: str,
) -> User:
    """Validate and create a new admin account without promoting existing users."""
    payload = UserRegisterRequest(name=name, email=email, password=password)
    return _create_user_with_role(db=db, payload=payload, role="admin")


def authenticate_user(db: Session, payload: UserLoginRequest) -> tuple[User, str]:
    """Authenticate user credentials and issue a signed JWT access token."""
    user = _get_user_by_email(db, str(payload.email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(subject=str(user.id), role=user.role)
    return user, access_token
