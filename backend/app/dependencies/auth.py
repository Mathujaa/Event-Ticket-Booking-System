from collections.abc import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized_exception(detail: str = "Could not validate credentials.") -> HTTPException:
    """Build a standard 401 Unauthorized HTTPException for Bearer authentication."""
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate the Bearer JWT token and return the authenticated User."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized_exception("Authentication credentials were not provided.")

    try:
        payload = decode_access_token(credentials.credentials)
        subject = payload.get("sub")
        if not isinstance(subject, str):
            raise ValueError("Invalid token subject type.")
        user_id = int(subject)
    except (jwt.InvalidTokenError, TypeError, ValueError) as exc:
        raise _unauthorized_exception("Invalid or expired authentication token.") from exc

    user = db.get(User, user_id)
    if user is None:
        raise _unauthorized_exception("Authenticated user no longer exists.")

    return user


def require_role(required_role: str) -> Callable[[User], User]:
    """Create a reusable dependency that enforces a required user role."""

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role != required_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return current_user

    return role_checker


require_admin = require_role("admin")
