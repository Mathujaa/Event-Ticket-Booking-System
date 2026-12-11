from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import Select, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.event import Event
from app.schemas.event import (
    EventCreateRequest,
    EventSearchFilters,
    EventUpdateRequest,
)

_DUPLICATE_EVENT_CODE_DETAIL = "An event with this event_code already exists."


def _get_event_or_404(db: Session, event_id: int) -> Event:
    """Fetch an event by ID or raise HTTP 404 if it does not exist."""
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found.",
        )
    return event


def _ensure_unique_event_code(
    db: Session,
    event_code: str,
    exclude_event_id: int | None = None,
) -> None:
    """Raise HTTP 409 if another event already uses the given event_code."""
    stmt = select(Event).where(Event.event_code == event_code)
    if exclude_event_id is not None:
        stmt = stmt.where(Event.id != exclude_event_id)

    existing = db.execute(stmt).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_DUPLICATE_EVENT_CODE_DETAIL,
        )


def _commit_with_conflict_check(db: Session) -> None:
    """Commit the current transaction and convert IntegrityError to HTTP 409."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_DUPLICATE_EVENT_CODE_DETAIL,
        ) from exc


def create_event(db: Session, payload: EventCreateRequest) -> Event:
    """Create and persist a new event after verifying event_code uniqueness."""
    _ensure_unique_event_code(db, payload.event_code)

    event = Event(**payload.model_dump())
    db.add(event)
    _commit_with_conflict_check(db)
    db.refresh(event)
    return event


def _upcoming_events_query() -> Select[tuple[Event]]:
    """Build base query selecting only events that have not started yet."""
    now_utc = datetime.now(timezone.utc)
    return select(Event).where(Event.date_time > now_utc)


def list_upcoming_events(db: Session) -> list[Event]:
    """Return all upcoming events ordered chronologically."""
    stmt = _upcoming_events_query().order_by(Event.date_time.asc(), Event.id.asc())
    return list(db.execute(stmt).scalars().all())


def search_events(db: Session, filters: EventSearchFilters) -> list[Event]:
    """Search upcoming events in SQLite using parameterized database-level filters."""
    stmt = _upcoming_events_query()

    if filters.name is not None:
        stmt = stmt.where(Event.name.icontains(filters.name, autoescape=True))
    if filters.venue is not None:
        stmt = stmt.where(Event.venue.icontains(filters.venue, autoescape=True))
    if filters.category is not None:
        stmt = stmt.where(func.lower(Event.category) == filters.category.lower())
    if filters.start_date is not None:
        stmt = stmt.where(Event.date_time >= filters.start_date)
    if filters.end_date is not None:
        stmt = stmt.where(Event.date_time <= filters.end_date)
    if filters.min_price is not None:
        stmt = stmt.where(Event.ticket_price >= filters.min_price)
    if filters.max_price is not None:
        stmt = stmt.where(Event.ticket_price <= filters.max_price)

    stmt = stmt.order_by(Event.date_time.asc(), Event.id.asc())
    return list(db.execute(stmt).scalars().all())


def update_event(
    db: Session,
    event_id: int,
    payload: EventUpdateRequest,
) -> Event:
    """Update an existing event while enforcing event_code uniqueness."""
    event = _get_event_or_404(db, event_id)
    _ensure_unique_event_code(db, payload.event_code, exclude_event_id=event_id)

    for field_name, field_value in payload.model_dump().items():
        setattr(event, field_name, field_value)

    _commit_with_conflict_check(db)
    db.refresh(event)
    return event


def delete_event(db: Session, event_id: int) -> None:
    """Delete an existing event by ID."""
    event = _get_event_or_404(db, event_id)
    db.delete(event)
    db.commit()


def add_event_seats(db: Session, event_id: int, seats_to_add: int) -> Event:
    """Atomically increment an event's available_seats in the database."""
    stmt = (
        update(Event)
        .where(Event.id == event_id)
        .values(
            available_seats=Event.available_seats + seats_to_add,
            updated_at=datetime.now(timezone.utc),
        )
    )
    result = db.execute(stmt)
    if result.rowcount == 0:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found.",
        )

    db.commit()
    db.expire_all()
    return _get_event_or_404(db, event_id)
