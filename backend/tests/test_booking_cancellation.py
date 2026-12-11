from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import threading

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.booking import Booking
from app.models.event import Event
from app.models.user import User


def _create_user_and_token(
    db_session: Session,
    email: str,
    role: str = "user",
) -> tuple[User, str]:
    """Create a user in the test database and return (user, JWT token)."""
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
    event_code: str = "CANCEL-101",
    ticket_price: Decimal = Decimal("45.00"),
    available_seats: int = 20,
    hours_ahead: int = 48,
) -> Event:
    """Insert an event directly into the test database."""
    event = Event(
        event_code=event_code,
        name=f"Event {event_code}",
        venue="City Hall",
        category="Music",
        date_time=datetime.now(timezone.utc) + timedelta(hours=hours_ahead),
        ticket_price=ticket_price,
        available_seats=available_seats,
    )
    db_session.add(event)
    db_session.commit()
    db_session.refresh(event)
    return event


def _book_tickets(
    client: TestClient,
    token: str,
    event_id: int,
    tickets: int,
) -> dict[str, object]:
    """Book tickets via API and assert HTTP 201."""
    resp = client.post(
        f"/api/events/{event_id}/book",
        json={"tickets": tickets},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 201
    return resp.json()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_user_cancels_own_confirmed_booking_and_restores_seats(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Cancelling an upcoming confirmed booking sets status='cancelled' and restores seats."""
    user, token = _create_user_and_token(db_session, "cancel.own@example.com")
    event = _create_event(
        db_session,
        event_code="OWN-1",
        ticket_price=Decimal("32.50"),
        available_seats=15,
    )
    booking = _book_tickets(client, token, event.id, tickets=4)
    booking_id = booking["id"]

    db_session.expire_all()
    assert db_session.get(Event, event.id).available_seats == 11

    cancel_resp = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=_auth_header(token),
    )

    assert cancel_resp.status_code == 200
    body = cancel_resp.json()
    assert body["id"] == booking_id
    assert body["user_id"] == user.id
    assert body["event_id"] == event.id
    assert body["status"] == "cancelled"
    assert body["tickets"] == 4
    assert Decimal(str(body["total_price"])) == Decimal("130.00")
    assert body["booking_time"] == booking["booking_time"]

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event.id)
        saved_booking = verify_db.get(Booking, booking_id)
        assert saved_event is not None
        assert saved_event.available_seats == 15
        assert saved_booking is not None
        assert saved_booking.status == "cancelled"
        assert saved_booking.total_price == Decimal("130.00")


def test_other_user_and_admin_cannot_cancel_another_users_booking(
    client: TestClient,
    db_session: Session,
) -> None:
    """Neither another normal user nor an admin can cancel someone else's booking."""
    _, owner_token = _create_user_and_token(db_session, "owner@example.com", "user")
    _, other_token = _create_user_and_token(db_session, "other@example.com", "user")
    _, admin_token = _create_user_and_token(db_session, "admin@example.com", "admin")

    event = _create_event(db_session, event_code="OWNERSHIP-1", available_seats=10)
    booking = _book_tickets(client, owner_token, event.id, tickets=3)
    booking_id = booking["id"]

    other_resp = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=_auth_header(other_token),
    )
    assert other_resp.status_code == 403

    admin_resp = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=_auth_header(admin_token),
    )
    assert admin_resp.status_code == 403

    db_session.expire_all()
    assert db_session.get(Booking, booking_id).status == "confirmed"
    assert db_session.get(Event, event.id).available_seats == 7


def test_repeated_cancellation_rejected_and_does_not_double_restore_seats(
    client: TestClient,
    db_session: Session,
) -> None:
    """Cancelling an already cancelled booking returns 409 and does not restore seats twice."""
    _, token = _create_user_and_token(db_session, "repeat@example.com")
    event = _create_event(db_session, event_code="REPEAT-1", available_seats=10)
    booking = _book_tickets(client, token, event.id, tickets=3)
    booking_id = booking["id"]

    first = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=_auth_header(token),
    )
    assert first.status_code == 200

    second = client.post(
        f"/api/bookings/{booking_id}/cancel",
        headers=_auth_header(token),
    )
    assert second.status_code == 409
    assert "already cancelled" in second.json()["detail"].lower()

    db_session.expire_all()
    assert db_session.get(Event, event.id).available_seats == 10


def test_cancelling_booking_for_past_or_started_event_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    """Cancelling a booking after its event has started returns 409 without modifying DB."""
    user, token = _create_user_and_token(db_session, "past.cancel@example.com")
    past_event = _create_event(
        db_session,
        event_code="PAST-CANCEL-1",
        available_seats=10,
        hours_ahead=-1,
    )
    booking = Booking(
        user_id=user.id,
        event_id=past_event.id,
        tickets=2,
        total_price=Decimal("90.00"),
        booking_time=datetime.now(timezone.utc) - timedelta(days=2),
        status="confirmed",
    )
    db_session.add(booking)
    db_session.commit()
    db_session.refresh(booking)

    resp = client.post(
        f"/api/bookings/{booking.id}/cancel",
        headers=_auth_header(token),
    )

    assert resp.status_code == 409
    db_session.expire_all()
    assert db_session.get(Booking, booking.id).status == "confirmed"
    assert db_session.get(Event, past_event.id).available_seats == 10


def test_cancelling_booking_when_event_started_now_is_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    """Cancelling a booking once event date_time reaches now is rejected with 409."""
    user, token = _create_user_and_token(db_session, "started.cancel@example.com")
    event = _create_event(
        db_session,
        event_code="STARTED-CANCEL",
        available_seats=10,
        hours_ahead=5,
    )
    booking = _book_tickets(client, token, event.id, tickets=2)

    db_session.expire_all()
    db_event = db_session.get(Event, event.id)
    assert db_event is not None
    db_event.date_time = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()

    resp = client.post(
        f"/api/bookings/{booking['id']}/cancel",
        headers=_auth_header(token),
    )
    assert resp.status_code == 409

    db_session.expire_all()
    assert db_session.get(Booking, booking["id"]).status == "confirmed"
    assert db_session.get(Event, event.id).available_seats == 8


def test_cancelling_nonexistent_booking_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    """Cancelling a booking ID that does not exist returns HTTP 404."""
    _, token = _create_user_and_token(db_session, "missing.cancel@example.com")

    resp = client.post(
        "/api/bookings/99999/cancel",
        headers=_auth_header(token),
    )

    assert resp.status_code == 404


def test_unauthenticated_and_invalid_token_cancellation_returns_401(
    client: TestClient,
    db_session: Session,
) -> None:
    """Missing, invalid, or expired JWT tokens must return HTTP 401."""
    user, valid_token = _create_user_and_token(db_session, "auth.cancel@example.com")
    event = _create_event(db_session, event_code="AUTH-CANCEL", available_seats=10)
    booking = _book_tickets(client, valid_token, event.id, tickets=2)
    booking_id = booking["id"]

    assert client.post(f"/api/bookings/{booking_id}/cancel").status_code == 401
    assert (
        client.post(
            f"/api/bookings/{booking_id}/cancel",
            headers=_auth_header("invalid.jwt.token"),
        ).status_code
        == 401
    )

    expired_token = create_access_token(
        subject=str(user.id),
        role=user.role,
        expires_delta=timedelta(seconds=-10),
    )
    assert (
        client.post(
            f"/api/bookings/{booking_id}/cancel",
            headers=_auth_header(expired_token),
        ).status_code
        == 401
    )


def test_cancelled_booking_remains_in_history_and_seats_can_be_rebooked(
    client: TestClient,
    db_session: Session,
) -> None:
    """Cancelled bookings appear in GET /api/bookings/me and restored seats can be rebooked."""
    _, alice_token = _create_user_and_token(db_session, "alice.rebook@example.com")
    _, bob_token = _create_user_and_token(db_session, "bob.rebook@example.com")
    event = _create_event(db_session, event_code="REBOOK-1", available_seats=3)

    alice_booking = _book_tickets(client, alice_token, event.id, tickets=3)

    sold_out_resp = client.post(
        f"/api/events/{event.id}/book",
        json={"tickets": 1},
        headers=_auth_header(bob_token),
    )
    assert sold_out_resp.status_code == 409

    cancel_resp = client.post(
        f"/api/bookings/{alice_booking['id']}/cancel",
        headers=_auth_header(alice_token),
    )
    assert cancel_resp.status_code == 200

    history_resp = client.get("/api/bookings/me", headers=_auth_header(alice_token))
    assert history_resp.status_code == 200
    assert len(history_resp.json()) == 1
    assert history_resp.json()[0]["status"] == "cancelled"
    assert history_resp.json()[0]["tickets"] == 3

    rebook_resp = client.post(
        f"/api/events/{event.id}/book",
        json={"tickets": 3},
        headers=_auth_header(bob_token),
    )
    assert rebook_resp.status_code == 201

    db_session.expire_all()
    assert db_session.get(Event, event.id).available_seats == 0


def test_event_with_cancelled_booking_history_remains_protected_from_deletion(
    client: TestClient,
    db_session: Session,
) -> None:
    """Events with cancelled bookings still cannot be deleted (HTTP 409)."""
    _, user_token = _create_user_and_token(db_session, "del.user@example.com", "user")
    _, admin_token = _create_user_and_token(db_session, "del.admin@example.com", "admin")
    event = _create_event(db_session, event_code="DEL-HIST", available_seats=5)

    booking = _book_tickets(client, user_token, event.id, tickets=2)
    cancel_resp = client.post(
        f"/api/bookings/{booking['id']}/cancel",
        headers=_auth_header(user_token),
    )
    assert cancel_resp.status_code == 200

    del_resp = client.delete(
        f"/api/events/{event.id}",
        headers=_auth_header(admin_token),
    )
    assert del_resp.status_code == 409


def test_failure_during_seat_restoration_rolls_back_booking_status(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    test_session_factory: sessionmaker[Session],
) -> None:
    """A failure during seat restoration must roll back the booking status to confirmed."""
    _, token = _create_user_and_token(db_session, "rollback.cancel@example.com")
    event = _create_event(db_session, event_code="ROLLBACK-CANCEL", available_seats=10)
    booking = _book_tickets(client, token, event.id, tickets=4)
    booking_id = booking["id"]

    original_execute = Session.execute

    def fail_on_event_seat_restore(self: Session, statement: object, *args: object, **kwargs: object) -> object:
        sql_text = str(statement).lower()
        if sql_text.startswith("update events") and "available_seats=" in sql_text:
            raise RuntimeError("Simulated seat restoration failure")
        return original_execute(self, statement, *args, **kwargs)

    monkeypatch.setattr(Session, "execute", fail_on_event_seat_restore)

    with TestClient(app, raise_server_exceptions=False) as no_raise_client:
        resp = no_raise_client.post(
            f"/api/bookings/{booking_id}/cancel",
            headers=_auth_header(token),
        )
        assert resp.status_code == 500

    with test_session_factory() as verify_db:
        saved_booking = verify_db.get(Booking, booking_id)
        saved_event = verify_db.get(Event, event.id)
        assert saved_booking is not None
        assert saved_booking.status == "confirmed"
        assert saved_event is not None
        assert saved_event.available_seats == 6


def test_concurrent_cancellations_for_same_booking_restore_seats_only_once(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Concurrent cancellations for the same booking must succeed once and restore seats once."""
    from fastapi import HTTPException
    from app.services.booking_service import cancel_booking

    user, token = _create_user_and_token(db_session, "conc.cancel@example.com")
    event = _create_event(db_session, event_code="CONC-CANCEL-1", available_seats=10)
    booking = _book_tickets(client, token, event.id, tickets=4)
    booking_id = booking["id"]
    user_id = user.id

    workers = 8
    barrier = threading.Barrier(workers)

    def attempt_cancel(_: int) -> int:
        with test_session_factory() as thread_db:
            thread_user = thread_db.get(User, user_id)
            assert thread_user is not None
            barrier.wait(timeout=10)
            try:
                cancel_booking(db=thread_db, user=thread_user, booking_id=booking_id)
                return 200
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=workers) as executor:
        statuses = list(executor.map(attempt_cancel, range(workers)))

    assert statuses.count(200) == 1
    assert statuses.count(409) == workers - 1

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event.id)
        saved_booking = verify_db.get(Booking, booking_id)
        assert saved_event is not None
        assert saved_event.available_seats == 10
        assert saved_booking is not None
        assert saved_booking.status == "cancelled"


def test_concurrent_bookings_and_cancellations_preserve_seat_consistency(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Concurrent bookings and cancellations must preserve exact available_seats."""
    from app.schemas.booking import BookingCreateRequest
    from app.services.booking_service import cancel_booking, create_booking

    event = _create_event(db_session, event_code="CONC-MIX-1", available_seats=20)
    event_id = event.id

    cancel_accounts = [
        _create_user_and_token(db_session, f"mix.cancel{i}@example.com")
        for i in range(4)
    ]
    pre_bookings = [
        _book_tickets(client, tok, event_id, tickets=2)["id"]
        for _, tok in cancel_accounts
    ]
    cancel_user_ids = [usr.id for usr, _ in cancel_accounts]
    # Initial 20 - (4 * 2) = 12 available seats before concurrent phase

    book_user_ids = [
        _create_user_and_token(db_session, f"mix.book{i}@example.com")[0].id
        for i in range(5)
    ]
    # 5 concurrent bookings of 1 ticket (-5) + 4 concurrent cancellations of 2 tickets (+8) => 12 - 5 + 8 = 15

    total_workers = len(pre_bookings) + len(book_user_ids)
    barrier = threading.Barrier(total_workers)

    def run_cancel(idx: int) -> int:
        with test_session_factory() as thread_db:
            thread_user = thread_db.get(User, cancel_user_ids[idx])
            assert thread_user is not None
            barrier.wait(timeout=10)
            cancel_booking(
                db=thread_db,
                user=thread_user,
                booking_id=pre_bookings[idx],
            )
            return 200

    def run_book(uid: int) -> int:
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

    with ThreadPoolExecutor(max_workers=total_workers) as executor:
        cancel_futures = [executor.submit(run_cancel, i) for i in range(len(pre_bookings))]
        book_futures = [executor.submit(run_book, uid) for uid in book_user_ids]

        cancel_statuses = [f.result() for f in cancel_futures]
        book_statuses = [f.result() for f in book_futures]

    assert cancel_statuses.count(200) == 4
    assert book_statuses.count(201) == 5

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event_id)
        assert saved_event is not None
        assert saved_event.available_seats == 15


def test_concurrent_admin_add_seats_and_cancellations_preserve_consistency(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Concurrent admin add-seats and cancellations must preserve exact available_seats."""
    from app.services.booking_service import cancel_booking
    from app.services.event_service import add_event_seats

    event = _create_event(db_session, event_code="CONC-ADD-CANCEL", available_seats=15)
    event_id = event.id

    cancel_accounts = [
        _create_user_and_token(db_session, f"addcancel{i}@example.com")
        for i in range(3)
    ]
    pre_bookings = [
        _book_tickets(client, tok, event_id, tickets=3)["id"]
        for _, tok in cancel_accounts
    ]
    cancel_user_ids = [usr.id for usr, _ in cancel_accounts]
    # 15 - (3 * 3) = 6 available seats before concurrent phase

    # 3 cancellations (+9 seats) + 3 admin add-seats of 4 (+12 seats) => 6 + 9 + 12 = 27
    total_workers = len(pre_bookings) + 3
    barrier = threading.Barrier(total_workers)

    def run_cancel(idx: int) -> int:
        with test_session_factory() as thread_db:
            thread_user = thread_db.get(User, cancel_user_ids[idx])
            assert thread_user is not None
            barrier.wait(timeout=10)
            cancel_booking(
                db=thread_db,
                user=thread_user,
                booking_id=pre_bookings[idx],
            )
            return 200

    def run_add_seats(_: int) -> int:
        with test_session_factory() as thread_db:
            barrier.wait(timeout=10)
            add_event_seats(db=thread_db, event_id=event_id, seats_to_add=4)
            return 200

    with ThreadPoolExecutor(max_workers=total_workers) as executor:
        cancel_futures = [executor.submit(run_cancel, i) for i in range(len(pre_bookings))]
        add_futures = [executor.submit(run_add_seats, i) for i in range(3)]

        cancel_statuses = [f.result() for f in cancel_futures]
        add_statuses = [f.result() for f in add_futures]

    assert cancel_statuses.count(200) == 3
    assert add_statuses.count(200) == 3

    with test_session_factory() as verify_db:
        saved_event = verify_db.get(Event, event_id)
        assert saved_event is not None
        assert saved_event.available_seats == 27
