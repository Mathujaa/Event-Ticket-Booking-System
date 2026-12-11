from fastapi import HTTPException
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import verify_password
from app.models.user import User


def test_admin_creation_service_creates_admin_with_hashed_password(
    db_session: Session,
) -> None:
    """Admin creation service must create an admin account with an Argon2 hash."""
    from app.services.auth_service import create_admin_user

    admin = create_admin_user(
        db=db_session,
        name="Site Admin",
        email="  Admin.Owner@Example.com ",
        password="AdminStrongPass123",
    )

    assert admin.id >= 1
    assert admin.name == "Site Admin"
    assert admin.email == "admin.owner@example.com"
    assert admin.role == "admin"
    assert admin.password_hash != "AdminStrongPass123"
    assert admin.password_hash.startswith("$argon2")
    assert verify_password("AdminStrongPass123", admin.password_hash)


def test_admin_creation_rejects_duplicate_admin_email(
    db_session: Session,
) -> None:
    """Duplicate admin emails must be rejected safely without creating duplicates."""
    from app.services.auth_service import create_admin_user

    create_admin_user(
        db=db_session,
        name="Primary Admin",
        email="admin@example.com",
        password="AdminStrongPass123",
    )

    with pytest.raises(HTTPException) as exc_info:
        create_admin_user(
            db=db_session,
            name="Duplicate Admin",
            email="ADMIN@example.com",
            password="AnotherStrongPass123",
        )

    assert exc_info.value.status_code == 409
    admins = db_session.execute(
        select(User).where(User.email == "admin@example.com")
    ).scalars().all()
    assert len(admins) == 1


def test_admin_creation_does_not_promote_existing_normal_user(
    db_session: Session,
) -> None:
    """Admin creation must fail safely and never promote an existing normal user."""
    from app.schemas.auth import UserRegisterRequest
    from app.services.auth_service import create_admin_user, register_user

    normal_user = register_user(
        db=db_session,
        payload=UserRegisterRequest(
            name="Normal User",
            email="normal@example.com",
            password="NormalUserPass123",
        ),
    )
    assert normal_user.role == "user"

    with pytest.raises(HTTPException) as exc_info:
        create_admin_user(
            db=db_session,
            name="Escalated User",
            email="NORMAL@example.com",
            password="AdminStrongPass123",
        )

    assert exc_info.value.status_code == 409
    db_session.refresh(normal_user)
    assert normal_user.role == "user"


def test_admin_cli_script_creates_admin_using_getpass(
    monkeypatch: pytest.MonkeyPatch,
    test_session_factory: sessionmaker[Session],
) -> None:
    """CLI admin script should prompt securely with getpass and persist admin."""
    from app.scripts import create_admin

    passwords = iter(["AdminCliPass123", "AdminCliPass123"])
    monkeypatch.setattr(
        "app.scripts.create_admin.getpass.getpass",
        lambda _prompt: next(passwords),
    )
    monkeypatch.setattr("app.scripts.create_admin.init_db", lambda: None)
    monkeypatch.setattr(
        "app.scripts.create_admin.SessionLocal",
        test_session_factory,
    )

    exit_code = create_admin.main(
        ["--name", "CLI Admin", "--email", "cli.admin@example.com"]
    )
    assert exit_code == 0

    with test_session_factory() as verify_session:
        created = verify_session.execute(
            select(User).where(User.email == "cli.admin@example.com")
        ).scalar_one_or_none()
        assert created is not None
        assert created.role == "admin"
        assert verify_password("AdminCliPass123", created.password_hash)


def test_admin_cli_script_does_not_accept_password_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CLI admin script must reject passing passwords via command-line arguments."""
    from app.scripts import create_admin

    with pytest.raises(SystemExit) as exc_info:
        create_admin.main(
            [
                "--name",
                "CLI Admin",
                "--email",
                "cli.admin@example.com",
                "--password",
                "ExposedPassword123",
            ]
        )

    assert exc_info.value.code != 0
