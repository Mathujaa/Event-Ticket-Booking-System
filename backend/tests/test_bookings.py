from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import threading

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.event import Event
from app.models.user import User


def _create_user_and_token(
    db_session: Session,
    email: str,
    role: str = "user",
) -> tuple[User, str]:
    """Create a user in the test DB and return (user, JWT token)."""
    user = User(
        name=f"{role.title()} Tester",
        email=email,
        password_hash=hash_password("StrongPass123"),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token(subject=str(user.id), role=user.role)
    return user, token


def _create_event(
    db_session: Session,
    event_code: str = "BOOK-101",
    ticket_price: Decimal = Decimal("49.99"),
    available_seats: int = 20,
    hours_ahead: int = 48,
) -> Event:
    """Insert an event directly into the test database."""
    event = Event(
        event_code=event_code,
        name=f"Event {event_code}",
        venue="Main Stadium",
        category="Music",
        date_time=datetime.now(timezone.utc) + timedelta(hours=hours_ahead),
        ticket_price=ticket_price,
        available_seats=available_seats,
    )
    db_session.add(event)
    db_session.commit()
    db_session.refresh(event)
    return event


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_authenticated_user_books_single_ticket_successfully(
    client: TestClient,
    db_session: Session,
) -> None:
    """POST /api/events/{id}/book books 1 ticket, decrements seats, and computes total."""
    user, token = _create_user_and_token(db_session, "book1@example.com")
    event = _create_event(
        db_session,
        event_code="SINGLE-1",
        ticket_price=Decimal("35.50"),
        available_seats=10,
    )

    response = client.post(
        f"/api/events/{event.id}/book",
        json={"tickets": 1},
        headers=_auth_header(token),
    )

    assert response.status_code == 201
    data = response.json()
    assert data["id"] >= 1
    assert data["user_id"] == user.id
    assert data["event_id"] == event.id
    assert data["tickets"] == 1
    assert Decimal(str(data["total_price"])) == Decimal("35.50")
    assert data["status"] == "confirmed"
    assert "booking_time" in data

    db_session.expire_all()
    refreshed_event = db_session.get(Event, event.id)
    assert refreshed_event is not None
    assert refreshed_event.available_seats == 9


def test_authenticated_user_books_multiple_tickets_and_all_remaining_seats(
    client: TestClient,
    db_session: Session,
) -> None:
    """Booking multiple tickets and all remaining seats succeeds with exact Decimal total."""
    _, token = _create_user_and_token(db_session, "book.multi@example.com")
    event = _create_event(
        db_session,
        event_code="MULTI-1",
        ticket_price=Decimal("19.99"),
        available_seats=5,
    )

    first = client.post(
        f"/api/events/{event.id}/book",
        json={"tickets": 3},
        headers=_auth_header(token),
    )
    assert first.status_code == 201
    assert Decimal(str(first.json()["total_price"])) == Decimal("59.97")

    second = client.post(
        f"/api/events/{event.id}/book",
        json={"tickets": 2},
        headers=_auth_header(token),
    )
    assert second.status_code == 201
    assert Decimal(str(second.json()["total_price"])) == Decimal("39.98")

    db_session.expire_all()
    refreshed_event = db_session.get(Event, event.id)
    assert refreshed_event is not None
    assert refreshed_event.available_seats == 0


def test_booking_more_than_available_or_sold_out_rejected_without_changes(
    client: TestClient,
    db_session: Session,
) -> None:
    """Over-booking and booking sold-out events return 409 without modifying DB."""
    _, token = _create_user_and_token(db_session, "book.over@example.com")
    partial_event = _create_event(
        db_session,
        event_code="PARTIAL-1",
        available_seats=3,
    )
    sold_out_event = _create_event(
        db_session,
        event_code="SOLDOUT-1",
        available_seats=0,
    )

    over_resp = client.post(
        f"/api/events/{partial_event.id}/book",
        json={"tickets": 4},
        headers=_auth_header(token),
    )
    assert over_resp.status_code == 409

    sold_out_resp = client.post(
        f"/api/events/{sold_out_event.id}/book",
        json={"tickets": 1},
        headers=_auth_header(token),
    )
    assert sold_out_resp.status_code == 409

    db_session.expire_all()
    assert db_session.get(Event, partial_event.id).available_seats == 3
    assert db_session.get(Event, sold_out_event.id).available_seats == 0

    from app.models.booking import Booking

    count = db_session.execute(select(func.count(Booking.id))).scalar_one()
    assert count == 0


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"tickets": 0},
        {"tickets": -2},
        {"tickets": 1.5},
        {"tickets": 1.0},
        {"tickets": True},
        {"tickets": False},
        {"tickets": "2"},
        {},
    ],
)
def test_booking_invalid_ticket_quantities_rejected_without_changes(
    client: TestClient,
    db_session: Session,
    bad_payload: dict[str, object],
) -> None:
    """Zero, negative, fractional, boolean, string, and missing ticket counts return 422."""
    _, token = _create_user_and_token(db_session, "book.badqty@example.com")
    event = _create_event(db_session, event_code="BADQTY-1", available_seats=10)

    response = client.post(
        f"/api/events/{event.id}/book",
        json=bad_payload,
        headers=_auth_header(token),
    )

    assert response.status_code == 422
    db_session.expire_all()
    assert db_session.get(Event, event.id).available_seats == 10


def test_booking_nonexistent_event_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    """Booking a nonexistent event ID must return HTTP 404."""
    _, token = _create_user_and_token(db_session, "book.404@example.com")

    response = client.post(
        "/api/events/99999/book",
        json={"tickets": 2},
        headers=_auth_header(token),
    )

    assert response.status_code == 404


def test_booking_past_or_started_event_rejected_without_changes(
    client: TestClient,
    db_session: Session,
) -> None:
    """Booking an event that has already started must be rejected without modifying seats."""
    _, token = _create_user_and_token(db_session, "book.past@example.com")
    past_event = _create_event(
        db_session,
        event_code="STARTED-1",
        available_seats=25,
        hours_ahead=-2,
    )

    response = client.post(
        f"/api/events/{past_event.id}/book",
        json={"tickets": 2},
        headers=_auth_header(token),
    )

    assert response.status_code == 409
    db_session.expire_all()
    assert db_session.get(Event, past_event.id).available_seats == 25


def test_unauthenticated_booking_and_history_requests_return_401(
    client: TestClient,
    db_session: Session,
) -> None:
    """Booking and personal booking history endpoints must reject unauthenticated requests."""
    event = _create_event(db_session, event_code="UNAUTH-1", available_seats=10)

    assert (
        client.post(f"/api/events/{event.id}/book", json={"tickets": 1}).status_code
        == 401
    )
    assert client.get("/api/bookings/me").status_code == 401


def test_booking_ignores_client_supplied_user_id_and_preserves_booking_price_after_event_update(
    client: TestClient,
    db_session: Session,
) -> None:
    """Booking uses JWT user identity and retains original total_price after event price updates."""
    user, user_token = _create_user_and_token(db_session, "buyer@example.com", "user")
    other_user, _ = _create_user_and_token(db_session, "other@example.com", "user")
    _, admin_token = _create_user_and_token(db_session, "admin@example.com", "admin")

    event = _create_event(
        db_session,
        event_code="PRICE-LOCK",
        ticket_price=Decimal("40.00"),
        available_seats=10,
    )

    book_resp = client.post(
        f"/api/events/{event.id}/book",
        json={"tickets": 2, "user_id": other_user.id},
        headers=_auth_header(user_token),
    )
    assert book_resp.status_code == 201
    assert book_resp.json()["user_id"] == user.id
    assert Decimal(str(book_resp.json()["total_price"])) == Decimal("80.00")

    update_resp = client.put(
        f"/api/events/{event.id}",
        json={
            "event_code": event.event_code,
            "name": event.name,
            "venue": event.venue,
            "category": event.category,
            "date_time": (datetime.now(timezone.utc) + timedelta(days=5))
            .isoformat()
            .replace("+00:00", "Z"),
            "ticket_price": "99.00",
            "available_seats": 8,
        },
        headers=_auth_header(admin_token),
    )
    assert update_resp.status_code == 200

    history_resp = client.get("/api/bookings/me", headers=_auth_header(user_token))
    assert history_resp.status_code == 200
    assert len(history_resp.json()) == 1
    assert Decimal(str(history_resp.json()[0]["total_price"])) == Decimal("80.00")


def test_failed_booking_insertion_rolls_back_seat_decrement(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    test_session_factory: sessionmaker[Session],
) -> None:
    """If inserting the booking record fails, the seat decrement must roll back."""
    _, token = _create_user_and_token(db_session, "rollback@example.com")
    event = _create_event(db_session, event_code="ROLLBACK-1", available_seats=10)

    def fail_on_booking_add(self: Session, instance: object) -> None:
        from app.models.booking import Booking

        if isinstance(instance, Booking):
            raise RuntimeError("Simulated booking persistence failure")

    monkeypatch.setattr(Session, "add", fail_on_booking_add)

    with TestClient(app, raise_server_exceptions=False) as no_raise_client:
        resp = no_raise_client.post(
            f"/api/events/{event.id}/book",
            json={"tickets": 3},
            headers=_auth_header(token),
        )
        assert resp.status_code == 500

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event.id)
        assert saved_event is not None
        assert saved_event.available_seats == 10

        from app.models.booking import Booking

        booking_count = verify_db.execute(select(func.count(Booking.id))).scalar_one()
        assert booking_count == 0


def test_personal_booking_history_isolation_empty_state_and_persistence(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Users only see their own bookings with event details, persisted across sessions."""
    user_a, token_a = _create_user_and_token(db_session, "alice.hist@example.com")
    _, token_b = _create_user_and_token(db_session, "bob.hist@example.com")
    _, token_empty = _create_user_and_token(db_session, "empty.hist@example.com")

    event_1 = _create_event(db_session, event_code="HIST-1", ticket_price=Decimal("25.00"))
    event_2 = _create_event(db_session, event_code="HIST-2", ticket_price=Decimal("60.00"))

    r1 = client.post(
        f"/api/events/{event_1.id}/book",
        json={"tickets": 2},
        headers=_auth_header(token_a),
    )
    r2 = client.post(
        f"/api/events/{event_2.id}/book",
        json={"tickets": 1},
        headers=_auth_header(token_b),
    )
    assert r1.status_code == 201
    assert r2.status_code == 201

    empty_resp = client.get("/api/bookings/me", headers=_auth_header(token_empty))
    assert empty_resp.status_code == 200
    assert empty_resp.json() == []

    alice_resp = client.get("/api/bookings/me", headers=_auth_header(token_a))
    assert alice_resp.status_code == 200
    alice_bookings = alice_resp.json()
    assert len(alice_bookings) == 1
    entry = alice_bookings[0]
    assert entry["user_id"] == user_a.id
    assert entry["event_id"] == event_1.id
    assert entry["tickets"] == 2
    assert Decimal(str(entry["total_price"])) == Decimal("50.00")
    assert entry["status"] == "confirmed"
    assert entry["event"]["event_code"] == "HIST-1"
    assert entry["event"]["name"] == event_1.name
    assert entry["event"]["venue"] == event_1.venue
    assert "password_hash" not in entry

    from app.models.booking import Booking

    with test_session_factory() as fresh_db:
        persisted = fresh_db.execute(
            select(Booking).where(Booking.user_id == user_a.id)
        ).scalar_one_or_none()
        assert persisted is not None
        assert persisted.tickets == 2
        assert persisted.total_price == Decimal("50.00")


def test_event_deletion_and_put_seat_overwrite_protected_once_bookings_exist(
    client: TestClient,
    db_session: Session,
) -> None:
    """Events with bookings cannot be deleted or have seats overwritten via PUT, but add-seats works."""
    _, user_token = _create_user_and_token(db_session, "protect.user@example.com", "user")
    _, admin_token = _create_user_and_token(db_session, "protect.admin@example.com", "admin")

    booked_event = _create_event(
        db_session,
        event_code="PROTECT-1",
        ticket_price=Decimal("30.00"),
        available_seats=10,
    )
    unbooked_event = _create_event(
        db_session,
        event_code="UNBOOKED-1",
        ticket_price=Decimal("30.00"),
        available_seats=10,
    )

    book_resp = client.post(
        f"/api/events/{booked_event.id}/book",
        json={"tickets": 2},
        headers=_auth_header(user_token),
    )
    assert book_resp.status_code == 201

    del_booked_resp = client.delete(
        f"/api/events/{booked_event.id}",
        headers=_auth_header(admin_token),
    )
    assert del_booked_resp.status_code == 409

    del_unbooked_resp = client.delete(
        f"/api/events/{unbooked_event.id}",
        headers=_auth_header(admin_token),
    )
    assert del_unbooked_resp.status_code == 204

    future_dt = (datetime.now(timezone.utc) + timedelta(days=5)).isoformat().replace(
        "+00:00", "Z"
    )

    overwrite_seats_resp = client.put(
        f"/api/events/{booked_event.id}",
        json={
            "event_code": booked_event.event_code,
            "name": "Updated Name Rejected",
            "venue": booked_event.venue,
            "category": booked_event.category,
            "date_time": future_dt,
            "ticket_price": "35.00",
            "available_seats": 500,
        },
        headers=_auth_header(admin_token),
    )
    assert overwrite_seats_resp.status_code == 409

    unchanged_seats_resp = client.put(
        f"/api/events/{booked_event.id}",
        json={
            "event_code": booked_event.event_code,
            "name": "Updated Name Allowed",
            "venue": booked_event.venue,
            "category": booked_event.category,
            "date_time": future_dt,
            "ticket_price": "35.00",
            "available_seats": 8,
        },
        headers=_auth_header(admin_token),
    )
    assert unchanged_seats_resp.status_code == 200
    assert unchanged_seats_resp.json()["name"] == "Updated Name Allowed"
    assert unchanged_seats_resp.json()["available_seats"] == 8

    add_seats_resp = client.post(
        f"/api/events/{booked_event.id}/add-seats",
        json={"seats": 12},
        headers=_auth_header(admin_token),
    )
    assert add_seats_resp.status_code == 200
    assert add_seats_resp.json()["available_seats"] == 20


def test_concurrent_bookings_cannot_oversell_available_seats(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Concurrent booking requests across independent sessions must never oversell seats."""
    from fastapi import HTTPException
    from app.schemas.booking import BookingCreateRequest
    from app.services.booking_service import create_booking

    event = _create_event(
        db_session,
        event_code="CONC-BOOK-1",
        ticket_price=Decimal("50.00"),
        available_seats=5,
    )
    event_id = event.id
    user_ids = [
        _create_user_and_token(db_session, f"conc.user{i}@example.com")[0].id
        for i in range(10)
    ]

    barrier = threading.Barrier(len(user_ids))

    def attempt_booking(uid: int) -> int:
        with test_session_factory() as thread_db:
            thread_user = thread_db.get(User, uid)
            assert thread_user is not None
            barrier.wait(timeout=10)
            try:
                create_booking(
                    db=thread_db,
                    user=thread_user,
                    event_id=event_id,
                    payload=BookingCreateRequest(tickets=1),
                )
                return 201
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=len(user_ids)) as executor:
        statuses = list(executor.map(attempt_booking, user_ids))

    assert statuses.count(201) == 5
    assert statuses.count(409) == 5

    from app.models.booking import Booking

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event_id)
        assert saved_event is not None
        assert saved_event.available_seats == 0

        total_tickets = verify_db.execute(
            select(func.coalesce(func.sum(Booking.tickets), 0)).where(
                Booking.event_id == event_id
            )
        ).scalar_one()
        assert total_tickets == 5


def test_concurrent_bookings_and_admin_add_seats_preserve_consistency(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Concurrent booking decrements and admin seat additions must produce exact final inventory."""
    from app.schemas.booking import BookingCreateRequest
    from app.services.booking_service import create_booking
    from app.services.event_service import add_event_seats

    event = _create_event(
        db_session,
        event_code="CONC-INV-1",
        ticket_price=Decimal("20.00"),
        available_seats=10,
    )
    event_id = event.id
    user_ids = [
        _create_user_and_token(db_session, f"conc.inv{i}@example.com")[0].id
        for i in range(6)
    ]

    total_workers = len(user_ids) + 4
    barrier = threading.Barrier(total_workers)

    def book_one(uid: int) -> int:
        with test_session_factory() as thread_db:
            thread_user = thread_db.get(User, uid)
            assert thread_user is not None
            barrier.wait(timeout=10)
            create_booking(
                db=thread_db,
                user=thread_user,
                event_id=event_id,
                payload=BookingCreateRequest(tickets=1),
            )
            return 201

    def add_five(_: int) -> int:
        with test_session_factory() as thread_db:
            barrier.wait(timeout=10)
            add_event_seats(db=thread_db, event_id=event_id, seats_to_add=5)
            return 200

    with ThreadPoolExecutor(max_workers=total_workers) as executor:
        book_futures = [executor.submit(book_one, uid) for uid in user_ids]
        add_futures = [executor.submit(add_five, idx) for idx in range(4)]

        book_statuses = [f.result() for f in book_futures]
        add_statuses = [f.result() for f in add_futures]

    assert book_statuses.count(201) == 6
    assert add_statuses.count(200) == 4

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event_id)
        assert saved_event is not None
        assert saved_event.available_seats == 24
