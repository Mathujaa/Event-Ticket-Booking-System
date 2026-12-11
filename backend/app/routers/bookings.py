from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.booking import BookingResponse
from app.services.booking_service import cancel_booking, list_user_bookings

router = APIRouter(prefix="/api/bookings", tags=["Bookings"])


@router.get(
    "/me",
    response_model=list[BookingResponse],
    status_code=status.HTTP_200_OK,
    summary="List personal booking history",
)
def list_my_bookings_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[BookingResponse]:
    """Return all bookings belonging to the authenticated user, newest first."""
    bookings = list_user_bookings(db=db, user_id=current_user.id)
    return [BookingResponse.model_validate(booking) for booking in bookings]


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    status_code=status.HTTP_200_OK,
    summary="Cancel a confirmed booking",
)
def cancel_booking_endpoint(
    booking_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> BookingResponse:
    """Cancel an authenticated user's confirmed booking and restore event seats."""
    booking = cancel_booking(db=db, user=current_user, booking_id=booking_id)
    return BookingResponse.model_validate(booking)
