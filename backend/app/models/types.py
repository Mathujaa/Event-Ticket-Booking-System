from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, Dialect, Integer
from sqlalchemy.types import TypeDecorator


class ExactMoney(TypeDecorator[Decimal]):
    """Store Decimal monetary values in SQLite as integer minor units (cents)."""

    impl = Integer
    cache_ok = True

    def process_bind_param(
        self,
        value: Decimal | None,
        dialect: Dialect,
    ) -> int | None:
        """Convert Decimal currency into exact integer minor units before DB write."""
        if value is None:
            return None
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
        quantized = dec.quantize(Decimal("0.01"))
        return int((quantized * Decimal("100")).to_integral_exact())

    def process_result_value(
        self,
        value: int | None,
        dialect: Dialect,
    ) -> Decimal | None:
        """Convert stored integer minor units back into a 2-decimal Decimal."""
        if value is None:
            return None
        return (Decimal(value) / Decimal("100")).quantize(Decimal("0.01"))


class UTCDateTime(TypeDecorator[datetime]):
    """Persist timezone-aware datetimes consistently as normalized UTC in SQLite."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(
        self,
        value: datetime | None,
        dialect: Dialect,
    ) -> datetime | None:
        """Convert aware or naive datetime to naive UTC for uniform SQLite sorting."""
        if value is None:
            return None
        if value.tzinfo is None:
            return value
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(
        self,
        value: datetime | None,
        dialect: Dialect,
    ) -> datetime | None:
        """Attach UTC timezone info when reading timestamps back from SQLite."""
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
