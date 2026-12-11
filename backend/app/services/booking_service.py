from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, joinedload

from app.database import run_with_sqlite_retry
from app.models.booking import Booking
from app.models.event import Event
from app.models.user import User
from app.schemas.booking import BookingCreateRequest


def _diagnose_booking_failure(
    db: Session,
    event_id: int,
    now_utc: datetime,
) -> HTTPException:
    """Determine the exact 404/409 reason when an atomic seat decrement updates 0 rows."""
    event = db.get(Event, event_id)
    if event is None:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Event not found.",
        )
    if event.date_time <= now_utc:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot book tickets for an event that has already started.",
        )
    if event.available_seats == 0:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Event is sold out.",
        )
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Not enough available seats for this event.",
    )


def _diagnose_cancellation_failure(
    db: Session,
    booking_id: int,
    user_id: int,
    now_utc: datetime,
) -> HTTPException:
    """Determine the exact 403/404/409 reason when an atomic cancellation updates 0 rows."""
    booking = db.get(Booking, booking_id)
    if booking is None:
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Booking not found.",
        )
    if booking.user_id != user_id:
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to cancel another user's booking.",
        )
    if booking.status != "confirmed":
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Booking is already cancelled.",
        )
    event = db.get(Event, booking.event_id)
    if event is None or event.date_time <= now_utc:
        return HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot cancel a booking for an event that has already started.",
        )
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Booking cannot be cancelled.",
    )


def create_booking(
    db: Session,
    user: User,
    event_id: int,
    payload: BookingCreateRequest,
) -> Booking:
    """Atomically decrement seats, compute total price, and record a confirmed booking."""

    def _execute_booking_tx() -> Booking:
        now_utc = datetime.now(timezone.utc)
        decrement_stmt = (
            update(Event)
            .where(
                Event.id == event_id,
                Event.available_seats >= payload.tickets,
                Event.date_time > now_utc,
            )
            .values(
                available_seats=Event.available_seats - payload.tickets,
                updated_at=now_utc,
            )
            .returning(Event.ticket_price)
        )
        unit_price = db.execute(decrement_stmt).scalar_one_or_none()
        if unit_price is None:
            error = _diagnose_booking_failure(db, event_id, now_utc)
            db.rollback()
            raise error

        total_price = (unit_price * Decimal(payload.tickets)).quantize(Decimal("0.01"))
        booking = Booking(
            user_id=user.id,
            event_id=event_id,
            tickets=payload.tickets,
            total_price=total_price,
            booking_time=now_utc,
            status="confirmed",
        )
        try:
            db.add(booking)
            db.commit()
        except Exception:
            db.rollback()
            raise

        db.refresh(booking)
        _ = booking.event
        return booking

    return run_with_sqlite_retry(db, _execute_booking_tx)


def cancel_booking(db: Session, user: User, booking_id: int) -> Booking:
    """Atomically cancel a user's confirmed booking and restore event seats."""

    def _execute_cancel_tx() -> Booking:
        now_utc = datetime.now(timezone.utc)
        upcoming_event_exists = (
            select(Event.id)
            .where(Event.id == Booking.event_id, Event.date_time > now_utc)
            .exists()
        )
        cancel_stmt = (
            update(Booking)
            .where(
                Booking.id == booking_id,
                Booking.user_id == user.id,
                Booking.status == "confirmed",
                upcoming_event_exists,
            )
            .values(status="cancelled")
            .returning(Booking.event_id, Booking.tickets)
        )
        cancelled_row = db.execute(cancel_stmt).first()
        if cancelled_row is None:
            error = _diagnose_cancellation_failure(db, booking_id, user.id, now_utc)
            db.rollback()
            raise error

        event_id, tickets = cancelled_row
        try:
            restore_stmt = (
                update(Event)
                .where(Event.id == event_id)
                .values(
                    available_seats=Event.available_seats + tickets,
                    updated_at=now_utc,
                )
            )
            restore_result = db.execute(restore_stmt)
            if restore_result.rowcount == 0:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Event not found.",
                )
            db.commit()
        except Exception:
            db.rollback()
            raise

        db.expire_all()
        stmt = (
            select(Booking)
            .options(joinedload(Booking.event))
            .where(Booking.id == booking_id)
        )
        return db.execute(stmt).scalar_one()

    return run_with_sqlite_retry(db, _execute_cancel_tx)


def list_user_bookings(db: Session, user_id: int) -> list[Booking]:
    """Return all bookings belonging to the authenticated user, newest first."""
    stmt = (
        select(Booking)
        .options(joinedload(Booking.event))
        .where(Booking.user_id == user_id)
        .order_by(Booking.booking_time.desc(), Booking.id.desc())
    )
    return list(db.execute(stmt).scalars().all())
