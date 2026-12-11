from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user, require_admin
from app.models.user import User
from app.schemas.booking import BookingCreateRequest, BookingResponse
from app.schemas.event import (
    AddSeatsRequest,
    EventCreateRequest,
    EventResponse,
    EventSearchFilters,
    EventUpdateRequest,
)
from app.services.booking_service import create_booking
from app.services.event_service import (
    add_event_seats,
    create_event,
    delete_event,
    list_upcoming_events,
    search_events,
    update_event,
)

router = APIRouter(prefix="/api/events", tags=["Events"])


@router.post(
    "",
    response_model=EventResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new event (Admin only)",
)
def create_event_endpoint(
    payload: EventCreateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> EventResponse:
    """Create a new event. Restricted to administrators."""
    event = create_event(db=db, payload=payload)
    return EventResponse.model_validate(event)


@router.get(
    "",
    response_model=list[EventResponse],
    status_code=status.HTTP_200_OK,
    summary="List upcoming events",
)
def list_events_endpoint(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[EventResponse]:
    """Return upcoming events for authenticated users."""
    events = list_upcoming_events(db=db)
    return [EventResponse.model_validate(event) for event in events]


@router.get(
    "/search",
    response_model=list[EventResponse],
    status_code=status.HTTP_200_OK,
    summary="Search and filter upcoming events",
)
def search_events_endpoint(
    filters: Annotated[EventSearchFilters, Query()],
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[EventResponse]:
    """Search upcoming events using optional name, venue, category, date, and price filters."""
    events = search_events(db=db, filters=filters)
    return [EventResponse.model_validate(event) for event in events]


@router.put(
    "/{event_id}",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
    summary="Update an existing event (Admin only)",
)
def update_event_endpoint(
    event_id: int,
    payload: EventUpdateRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> EventResponse:
    """Update an existing event. Restricted to administrators."""
    event = update_event(db=db, event_id=event_id, payload=payload)
    return EventResponse.model_validate(event)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an event (Admin only)",
)
def delete_event_endpoint(
    event_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> Response:
    """Delete an existing event. Restricted to administrators."""
    delete_event(db=db, event_id=event_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{event_id}/add-seats",
    response_model=EventResponse,
    status_code=status.HTTP_200_OK,
    summary="Add seats to an event (Admin only)",
)
def add_seats_endpoint(
    event_id: int,
    payload: AddSeatsRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
) -> EventResponse:
    """Atomically add seats to an existing event. Restricted to administrators."""
    event = add_event_seats(db=db, event_id=event_id, seats_to_add=payload.seats)
    return EventResponse.model_validate(event)


@router.post(
    "/{event_id}/book",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Book tickets for an upcoming event",
)
def book_event_endpoint(
    event_id: int,
    payload: BookingCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingResponse:
    """Book one or more tickets for an upcoming event for the authenticated user."""
    booking = create_booking(
        db=db,
        user=current_user,
        event_id=event_id,
        payload=payload,
    )
    return BookingResponse.model_validate(booking)
