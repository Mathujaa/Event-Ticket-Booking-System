from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator


def normalize_email(email: str) -> str:
    """Normalize email addresses by trimming whitespace and lowercasing."""
    return email.strip().lower()


class UserRegisterRequest(BaseModel):
    """Incoming request payload for public user registration."""

    name: str
    email: EmailStr
    password: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Ensure name is non-empty after trimming whitespace."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Name must not be empty.")
        if len(cleaned) > 100:
            raise ValueError("Name must not exceed 100 characters.")
        return cleaned

    @field_validator("email", mode="before")
    @classmethod
    def normalize_input_email(cls, value: object) -> object:
        """Normalize email string before Pydantic email validation."""
        if isinstance(value, str):
            return normalize_email(value)
        return value

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        """Enforce minimum password length and character complexity."""
        if not value or not value.strip():
            raise ValueError("Password must not be empty.")
        if len(value) < 8:
            raise ValueError("Password must be at least 8 characters long.")
        has_letter = any(char.isalpha() for char in value)
        has_digit = any(char.isdigit() for char in value)
        if not (has_letter and has_digit):
            raise ValueError(
                "Password must contain at least one letter and one digit."
            )
        return value


class UserLoginRequest(BaseModel):
    """Incoming request payload for user login."""

    email: EmailStr
    password: str

    @field_validator("email", mode="before")
    @classmethod
    def normalize_input_email(cls, value: object) -> object:
        """Normalize email string before Pydantic email validation."""
        if isinstance(value, str):
            return normalize_email(value)
        return value

    @field_validator("password")
    @classmethod
    def validate_password_present(cls, value: str) -> str:
        """Ensure a non-empty password is supplied for login."""
        if not value:
            raise ValueError("Password must not be empty.")
        return value


class UserResponse(BaseModel):
    """Safe user representation that never exposes password hashes."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: str
    created_at: datetime


class TokenResponse(BaseModel):
    """Authentication response containing the JWT access token and safe user info."""

    access_token: str
    token_type: str = "bearer"
    user: UserResponse
