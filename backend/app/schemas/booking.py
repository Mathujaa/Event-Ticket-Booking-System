from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.schemas.event import StrictPositiveInt


class BookingCreateRequest(BaseModel):
    """Incoming request payload for booking tickets to an event."""

    tickets: StrictPositiveInt


class BookingEventSummary(BaseModel):
    """Safe event details embedded inside booking responses."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    event_code: str
    name: str
    venue: str
    category: str
    date_time: datetime
    ticket_price: Decimal


class BookingResponse(BaseModel):
    """Serialized booking record returned to the authenticated owner."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    event_id: int
    tickets: int
    total_price: Decimal
    booking_time: datetime
    status: str
    event: BookingEventSummary
