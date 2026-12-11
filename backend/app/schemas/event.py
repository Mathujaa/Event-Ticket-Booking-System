from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
)


def normalize_event_code(code: str) -> str:
    """Normalize event codes by trimming whitespace and uppercasing."""
    return code.strip().upper()


def _validate_strict_int(value: object) -> int:
    """Ensure seat counts are strict integers, rejecting booleans, strings, and floats."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(
            "Seat count must be a whole integer (booleans, strings, and decimals are not allowed)."
        )
    return value


def _validate_ticket_price(value: object) -> Decimal:
    """Parse and validate exact non-negative Decimal monetary values (max 2 decimals)."""
    if isinstance(value, bool):
        raise ValueError("Ticket price cannot be a boolean.")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Ticket price must be a valid decimal number.") from exc

    if not dec.is_finite():
        raise ValueError("Ticket price must be a finite number.")
    if dec < Decimal("0"):
        raise ValueError("Ticket price cannot be negative.")
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Ticket price cannot have more than 2 decimal places.")
    return dec.quantize(Decimal("0.01"))


def _normalize_utc_datetime(value: datetime) -> datetime:
    """Normalize parsed datetime values into timezone-aware UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


StrictNonNegativeInt = Annotated[
    int,
    BeforeValidator(_validate_strict_int),
    Field(ge=0),
]
StrictPositiveInt = Annotated[
    int,
    BeforeValidator(_validate_strict_int),
    Field(gt=0),
]
MoneyDecimal = Annotated[Decimal, BeforeValidator(_validate_ticket_price)]
UTCDatetime = Annotated[datetime, AfterValidator(_normalize_utc_datetime)]


class EventBase(BaseModel):
    """Shared validated fields for creating and updating events.

    Expected date_time format: ISO 8601 UTC timestamp (e.g. '2026-12-25T18:30:00Z').
    """

    event_code: str
    name: str
    venue: str
    category: str
    date_time: UTCDatetime
    ticket_price: MoneyDecimal
    available_seats: StrictNonNegativeInt

    @field_validator("event_code")
    @classmethod
    def validate_event_code(cls, value: str) -> str:
        """Ensure event_code is non-blank and normalized."""
        cleaned = normalize_event_code(value)
        if not cleaned:
            raise ValueError("Event code must not be empty.")
        if len(cleaned) > 50:
            raise ValueError("Event code must not exceed 50 characters.")
        return cleaned

    @field_validator("name", "venue", "category")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        """Ensure required text fields are non-blank after trimming."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be empty.")
        return cleaned


class EventCreateRequest(EventBase):
    """Request payload for creating a new event."""


class EventUpdateRequest(EventBase):
    """Request payload for updating an existing event."""


class AddSeatsRequest(BaseModel):
    """Request payload for adding seats to an event."""

    seats: StrictPositiveInt


class EventResponse(BaseModel):
    """Serialized event representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_code: str
    name: str
    venue: str
    category: str
    date_time: datetime
    ticket_price: Decimal
    available_seats: int
    created_at: datetime
    updated_at: datetime
