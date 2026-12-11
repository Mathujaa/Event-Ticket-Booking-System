import argparse
from collections.abc import Sequence
import getpass
import sys

from fastapi import HTTPException
from pydantic import ValidationError

from app.database import SessionLocal, init_db
from app.services.auth_service import create_admin_user


def _build_parser() -> argparse.ArgumentParser:
    """Build CLI argument parser without accepting passwords as arguments."""
    parser = argparse.ArgumentParser(
        description="Securely create an administrator account.",
    )
    parser.add_argument(
        "--name",
        type=str,
        help="Full name of the administrator.",
    )
    parser.add_argument(
        "--email",
        type=str,
        help="Email address of the administrator.",
    )
    return parser


def _prompt_non_empty(value: str | None, prompt_text: str) -> str:
    """Return provided value or prompt interactively until non-empty input is given."""
    if value is not None and value.strip():
        return value.strip()
    return input(prompt_text).strip()


def main(argv: Sequence[str] | None = None) -> int:
    """Create an admin account via safe inputs and getpass password prompts."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    name = _prompt_non_empty(args.name, "Admin name: ")
    email = _prompt_non_empty(args.email, "Admin email: ")

    password = getpass.getpass("Admin password: ")
    confirm_password = getpass.getpass("Confirm admin password: ")
    if password != confirm_password:
        print("Error: Passwords do not match.", file=sys.stderr)
        return 1

    init_db()
    db = SessionLocal()
    try:
        admin = create_admin_user(
            db=db,
            name=name,
            email=email,
            password=password,
        )
    except ValidationError as exc:
        print(f"Validation error: {exc.errors()[0]['msg']}", file=sys.stderr)
        return 1
    except HTTPException as exc:
        print(
            f"Error: {exc.detail} Existing accounts are not promoted.",
            file=sys.stderr,
        )
        return 1
    finally:
        db.close()

    print(f"Admin account created successfully for {admin.email}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
