from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import re
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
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


_DATE_ONLY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _normalize_optional_search_text(value: object) -> object:
    """Convert blank search strings to None and trim non-empty search terms."""
    if value is None:
        return None
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned if cleaned else None
    return value


def _parse_search_date_bound(value: object, end_of_day: bool) -> object:
    """Expand date-only YYYY-MM-DD query strings to full UTC day boundaries."""
    if value is None or not isinstance(value, str):
        return value
    stripped = value.strip()
    if _DATE_ONLY_PATTERN.match(stripped):
        parsed = datetime.strptime(stripped, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if end_of_day:
            return parsed.replace(hour=23, minute=59, second=59, microsecond=999999)
        return parsed
    return stripped


def _parse_start_date(value: object) -> object:
    """Normalize start_date query input, expanding date-only values to 00:00:00Z."""
    return _parse_search_date_bound(value, end_of_day=False)


def _parse_end_date(value: object) -> object:
    """Normalize end_date query input, expanding date-only values to 23:59:59.999999Z."""
    return _parse_search_date_bound(value, end_of_day=True)


def _normalize_optional_utc_datetime(value: datetime | None) -> datetime | None:
    """Normalize optional parsed datetime values into timezone-aware UTC."""
    if value is None:
        return None
    return _normalize_utc_datetime(value)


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
OptionalSearchText = Annotated[
    str | None,
    BeforeValidator(_normalize_optional_search_text),
]
OptionalStartDatetime = Annotated[
    datetime | None,
    BeforeValidator(_parse_start_date),
    AfterValidator(_normalize_optional_utc_datetime),
]
OptionalEndDatetime = Annotated[
    datetime | None,
    BeforeValidator(_parse_end_date),
    AfterValidator(_normalize_optional_utc_datetime),
]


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


class EventSearchFilters(BaseModel):
    """Validated query parameters for searching and filtering upcoming events.

    Accepted date formats:
    - ISO 8601 UTC timestamp (e.g. '2026-12-20T18:30:00Z')
    - Date-only string 'YYYY-MM-DD' (start_date expands to 00:00:00Z;
      end_date expands to 23:59:59.999999Z)
    """

    name: OptionalSearchText = None
    venue: OptionalSearchText = None
    category: OptionalSearchText = None
    start_date: OptionalStartDatetime = None
    end_date: OptionalEndDatetime = None
    min_price: MoneyDecimal | None = None
    max_price: MoneyDecimal | None = None

    @model_validator(mode="after")
    def validate_ranges(self) -> "EventSearchFilters":
        """Ensure min_price <= max_price and start_date <= end_date."""
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price cannot be greater than max_price.")
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.start_date > self.end_date
        ):
            raise ValueError("start_date cannot be greater than end_date.")
        return self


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
