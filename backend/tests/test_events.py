from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token, hash_password
from app.models.user import User


def _create_user_token(db_session: Session, email: str, role: str) -> str:
    """Seed a user in the test DB and return a valid JWT Bearer token."""
    user = User(
        name=f"{role.title()} User",
        email=email,
        password_hash=hash_password("StrongPass123"),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return create_access_token(subject=str(user.id), role=user.role)


def _future_iso(days: int = 10) -> str:
    """Return an ISO 8601 UTC timestamp in the future."""
    dt = (datetime.now(timezone.utc) + timedelta(days=days)).replace(microsecond=0)
    return dt.isoformat().replace("+00:00", "Z")


def _valid_event_payload(
    event_code: str = "TECH-2026",
    days_ahead: int = 10,
) -> dict[str, object]:
    """Return a valid event creation payload."""
    return {
        "event_code": event_code,
        "name": "Tech Summit 2026",
        "venue": "Grand Convention Center",
        "category": "Conference",
        "date_time": _future_iso(days=days_ahead),
        "ticket_price": "49.99",
        "available_seats": 100,
    }


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_admin_creates_event_successfully(
    client: TestClient,
    db_session: Session,
) -> None:
    """POST /api/events should allow an admin to create an event with exact Decimal price."""
    admin_token = _create_user_token(db_session, "admin@example.com", "admin")

    response = client.post(
        "/api/events",
        json=_valid_event_payload(),
        headers=_auth_header(admin_token),
    )

    assert response.status_code == 201
    data = response.json()
    assert data["id"] >= 1
    assert data["event_code"] == "TECH-2026"
    assert data["name"] == "Tech Summit 2026"
    assert data["venue"] == "Grand Convention Center"
    assert data["category"] == "Conference"
    assert Decimal(str(data["ticket_price"])) == Decimal("49.99")
    assert data["available_seats"] == 100


def test_admin_can_create_sold_out_event_with_zero_seats(
    client: TestClient,
    db_session: Session,
) -> None:
    """Zero available_seats should be permitted for sold-out events."""
    admin_token = _create_user_token(db_session, "admin.zero@example.com", "admin")
    payload = {**_valid_event_payload("SOLD-001"), "available_seats": 0}

    response = client.post(
        "/api/events",
        json=payload,
        headers=_auth_header(admin_token),
    )

    assert response.status_code == 201
    assert response.json()["available_seats"] == 0


def test_normal_user_cannot_create_event(
    client: TestClient,
    db_session: Session,
) -> None:
    """Normal users must receive HTTP 403 when attempting to create an event."""
    user_token = _create_user_token(db_session, "user@example.com", "user")

    response = client.post(
        "/api/events",
        json=_valid_event_payload(),
        headers=_auth_header(user_token),
    )

    assert response.status_code == 403


def test_unauthenticated_requests_rejected_on_all_event_endpoints(
    client: TestClient,
) -> None:
    """All event endpoints must reject unauthenticated requests with HTTP 401."""
    assert client.post("/api/events", json=_valid_event_payload()).status_code == 401
    assert client.get("/api/events").status_code == 401
    assert client.put("/api/events/1", json=_valid_event_payload()).status_code == 401
    assert client.delete("/api/events/1").status_code == 401
    assert (
        client.post("/api/events/1/add-seats", json={"seats": 10}).status_code == 401
    )


def test_duplicate_event_code_rejected(
    client: TestClient,
    db_session: Session,
) -> None:
    """Creating an event with a duplicate event_code (even different case) returns 409."""
    admin_token = _create_user_token(db_session, "admin.dup@example.com", "admin")

    first = client.post(
        "/api/events",
        json=_valid_event_payload("CONF-101"),
        headers=_auth_header(admin_token),
    )
    assert first.status_code == 201

    second = client.post(
        "/api/events",
        json=_valid_event_payload("  conf-101 "),
        headers=_auth_header(admin_token),
    )
    assert second.status_code == 409
    assert "event_code" in second.json()["detail"].lower() or "already exists" in second.json()["detail"].lower()


@pytest.mark.parametrize(
    "field_override",
    [
        {"event_code": ""},
        {"event_code": "   "},
        {"name": ""},
        {"name": "   "},
        {"venue": ""},
        {"category": ""},
    ],
)
def test_blank_required_event_fields_rejected(
    client: TestClient,
    db_session: Session,
    field_override: dict[str, object],
) -> None:
    """Blank required string fields must be rejected with HTTP 422."""
    admin_token = _create_user_token(db_session, "admin.blank@example.com", "admin")
    payload = {**_valid_event_payload(), **field_override}

    response = client.post(
        "/api/events",
        json=payload,
        headers=_auth_header(admin_token),
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "missing_field",
    [
        "event_code",
        "name",
        "venue",
        "category",
        "date_time",
        "ticket_price",
        "available_seats",
    ],
)
def test_missing_required_event_fields_rejected(
    client: TestClient,
    db_session: Session,
    missing_field: str,
) -> None:
    """Missing required event fields must be rejected with HTTP 422."""
    admin_token = _create_user_token(db_session, "admin.miss@example.com", "admin")
    payload = _valid_event_payload()
    payload.pop(missing_field)

    response = client.post(
        "/api/events",
        json=payload,
        headers=_auth_header(admin_token),
    )
    assert response.status_code == 422


@pytest.mark.parametrize("bad_price", [-0.01, -50, "-10.00", True])
def test_negative_or_boolean_ticket_prices_rejected(
    client: TestClient,
    db_session: Session,
    bad_price: object,
) -> None:
    """Negative or boolean ticket prices must be rejected with HTTP 422."""
    admin_token = _create_user_token(db_session, "admin.price@example.com", "admin")
    payload = {**_valid_event_payload(), "ticket_price": bad_price}

    response = client.post(
        "/api/events",
        json=payload,
        headers=_auth_header(admin_token),
    )
    assert response.status_code == 422


@pytest.mark.parametrize("bad_seats", [-1, -100, 10.5, 10.0, True, False, "10"])
def test_negative_fractional_or_boolean_seat_counts_rejected(
    client: TestClient,
    db_session: Session,
    bad_seats: object,
) -> None:
    """Negative, fractional, or boolean seat counts must be rejected with HTTP 422."""
    admin_token = _create_user_token(db_session, "admin.seats@example.com", "admin")
    payload = {**_valid_event_payload(), "available_seats": bad_seats}

    response = client.post(
        "/api/events",
        json=payload,
        headers=_auth_header(admin_token),
    )
    assert response.status_code == 422


@pytest.mark.parametrize(
    "bad_datetime",
    ["not-a-date", "2026-13-45T10:00:00Z", "25/12/2026 18:00", ""],
)
def test_invalid_event_datetime_formats_rejected(
    client: TestClient,
    db_session: Session,
    bad_datetime: str,
) -> None:
    """Invalid date_time formats must be rejected with HTTP 422."""
    admin_token = _create_user_token(db_session, "admin.dt@example.com", "admin")
    payload = {**_valid_event_payload(), "date_time": bad_datetime}

    response = client.post(
        "/api/events",
        json=payload,
        headers=_auth_header(admin_token),
    )
    assert response.status_code == 422


def test_authenticated_user_retrieves_upcoming_events_excluding_past_events(
    client: TestClient,
    db_session: Session,
) -> None:
    """GET /api/events must return upcoming events and exclude past events."""
    admin_token = _create_user_token(db_session, "admin.list@example.com", "admin")
    user_token = _create_user_token(db_session, "user.list@example.com", "user")

    create_resp = client.post(
        "/api/events",
        json=_valid_event_payload("UPCOMING-1", days_ahead=5),
        headers=_auth_header(admin_token),
    )
    assert create_resp.status_code == 201

    from app.models.event import Event

    past_event = Event(
        event_code="PAST-1",
        name="Past Concert",
        venue="Old Arena",
        category="Music",
        date_time=datetime.now(timezone.utc) - timedelta(days=2),
        ticket_price=Decimal("25.00"),
        available_seats=50,
    )
    db_session.add(past_event)
    db_session.commit()

    list_resp = client.get("/api/events", headers=_auth_header(user_token))

    assert list_resp.status_code == 200
    events = list_resp.json()
    codes = [item["event_code"] for item in events]
    assert "UPCOMING-1" in codes
    assert "PAST-1" not in codes


def test_admin_updates_event_with_same_and_new_details(
    client: TestClient,
    db_session: Session,
) -> None:
    """Admin can update an event without changing its own event_code."""
    admin_token = _create_user_token(db_session, "admin.upd@example.com", "admin")
    created = client.post(
        "/api/events",
        json=_valid_event_payload("UPD-100"),
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    update_payload = {
        "event_code": "UPD-100",
        "name": "Tech Summit 2026 - Updated",
        "venue": "Main Hall B",
        "category": "Technology",
        "date_time": _future_iso(days=20),
        "ticket_price": "79.50",
        "available_seats": 150,
    }
    updated = client.put(
        f"/api/events/{event_id}",
        json=update_payload,
        headers=_auth_header(admin_token),
    )

    assert updated.status_code == 200
    body = updated.json()
    assert body["event_code"] == "UPD-100"
    assert body["name"] == "Tech Summit 2026 - Updated"
    assert body["venue"] == "Main Hall B"
    assert Decimal(str(body["ticket_price"])) == Decimal("79.50")
    assert body["available_seats"] == 150


def test_updating_event_to_another_events_code_rejected_without_mutation(
    client: TestClient,
    db_session: Session,
) -> None:
    """Updating event A to event B's code returns 409 and leaves A unchanged."""
    admin_token = _create_user_token(db_session, "admin.upddup@example.com", "admin")

    resp_a = client.post(
        "/api/events",
        json=_valid_event_payload("EVT-A"),
        headers=_auth_header(admin_token),
    )
    resp_b = client.post(
        "/api/events",
        json=_valid_event_payload("EVT-B"),
        headers=_auth_header(admin_token),
    )
    assert resp_a.status_code == 201
    assert resp_b.status_code == 201
    event_a_id = resp_a.json()["id"]

    conflict_resp = client.put(
        f"/api/events/{event_a_id}",
        json={**_valid_event_payload("EVT-B"), "name": "Mutated Name"},
        headers=_auth_header(admin_token),
    )
    assert conflict_resp.status_code == 409

    list_resp = client.get("/api/events", headers=_auth_header(admin_token))
    event_a = next(e for e in list_resp.json() if e["id"] == event_a_id)
    assert event_a["event_code"] == "EVT-A"
    assert event_a["name"] == "Tech Summit 2026"


def test_normal_user_cannot_update_or_delete_event(
    client: TestClient,
    db_session: Session,
) -> None:
    """Normal users must receive HTTP 403 when updating or deleting an event."""
    admin_token = _create_user_token(db_session, "admin.perm@example.com", "admin")
    user_token = _create_user_token(db_session, "user.perm@example.com", "user")

    created = client.post(
        "/api/events",
        json=_valid_event_payload("PERM-1"),
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    assert (
        client.put(
            f"/api/events/{event_id}",
            json=_valid_event_payload("PERM-1"),
            headers=_auth_header(user_token),
        ).status_code
        == 403
    )
    assert (
        client.delete(
            f"/api/events/{event_id}",
            headers=_auth_header(user_token),
        ).status_code
        == 403
    )


def test_admin_deletes_event_successfully(
    client: TestClient,
    db_session: Session,
) -> None:
    """Admin can delete an existing event and it is removed from upcoming list."""
    admin_token = _create_user_token(db_session, "admin.del@example.com", "admin")
    created = client.post(
        "/api/events",
        json=_valid_event_payload("DEL-1"),
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    del_resp = client.delete(
        f"/api/events/{event_id}",
        headers=_auth_header(admin_token),
    )
    assert del_resp.status_code == 204

    list_resp = client.get("/api/events", headers=_auth_header(admin_token))
    assert all(e["id"] != event_id for e in list_resp.json())


def test_update_or_delete_nonexistent_event_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    """Updating or deleting a missing event ID must return HTTP 404."""
    admin_token = _create_user_token(db_session, "admin.404@example.com", "admin")

    assert (
        client.put(
            "/api/events/99999",
            json=_valid_event_payload("NONE-1"),
            headers=_auth_header(admin_token),
        ).status_code
        == 404
    )
    assert (
        client.delete(
            "/api/events/99999",
            headers=_auth_header(admin_token),
        ).status_code
        == 404
    )


def test_admin_adds_seats_successfully(
    client: TestClient,
    db_session: Session,
) -> None:
    """POST /api/events/{id}/add-seats atomically increments available_seats."""
    admin_token = _create_user_token(db_session, "admin.add@example.com", "admin")
    created = client.post(
        "/api/events",
        json={**_valid_event_payload("SEATS-1"), "available_seats": 25},
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    resp = client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": 15},
        headers=_auth_header(admin_token),
    )

    assert resp.status_code == 200
    assert resp.json()["available_seats"] == 40


@pytest.mark.parametrize("bad_seats", [0, -5, 2.5, 2.0, True, False, "5"])
def test_add_seats_rejects_invalid_counts_without_modifying_event(
    client: TestClient,
    db_session: Session,
    bad_seats: object,
) -> None:
    """Zero, negative, fractional, or boolean seat additions return 422 and leave seats unchanged."""
    admin_token = _create_user_token(db_session, "admin.addbad@example.com", "admin")
    created = client.post(
        "/api/events",
        json={**_valid_event_payload("SEATS-BAD"), "available_seats": 20},
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    bad_resp = client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": bad_seats},
        headers=_auth_header(admin_token),
    )
    assert bad_resp.status_code == 422

    list_resp = client.get("/api/events", headers=_auth_header(admin_token))
    saved = next(e for e in list_resp.json() if e["id"] == event_id)
    assert saved["available_seats"] == 20


def test_normal_user_cannot_add_seats(
    client: TestClient,
    db_session: Session,
) -> None:
    """Normal users must receive HTTP 403 when attempting to add seats."""
    admin_token = _create_user_token(db_session, "admin.addperm@example.com", "admin")
    user_token = _create_user_token(db_session, "user.addperm@example.com", "user")
    created = client.post(
        "/api/events",
        json=_valid_event_payload("SEATS-PERM"),
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    resp = client.post(
        f"/api/events/{event_id}/add-seats",
        json={"seats": 10},
        headers=_auth_header(user_token),
    )
    assert resp.status_code == 403


def test_add_seats_to_nonexistent_event_returns_404(
    client: TestClient,
    db_session: Session,
) -> None:
    """Adding seats to a nonexistent event ID must return HTTP 404."""
    admin_token = _create_user_token(db_session, "admin.add404@example.com", "admin")

    resp = client.post(
        "/api/events/99999/add-seats",
        json={"seats": 10},
        headers=_auth_header(admin_token),
    )
    assert resp.status_code == 404


def test_created_and_updated_events_persist_in_sqlite_database(
    client: TestClient,
    db_session: Session,
    test_session_factory: sessionmaker[Session],
) -> None:
    """Created and updated events with exact Decimal prices persist across sessions."""
    admin_token = _create_user_token(db_session, "admin.persist@example.com", "admin")
    created = client.post(
        "/api/events",
        json={**_valid_event_payload("PERSIST-1"), "ticket_price": "19.95"},
        headers=_auth_header(admin_token),
    )
    assert created.status_code == 201
    event_id = created.json()["id"]

    updated = client.put(
        f"/api/events/{event_id}",
        json={
            **_valid_event_payload("PERSIST-1"),
            "name": "Persisted Updated Event",
            "ticket_price": "123.45",
            "available_seats": 75,
        },
        headers=_auth_header(admin_token),
    )
    assert updated.status_code == 200

    from app.models.event import Event

    with test_session_factory() as verify_session:
        saved = verify_session.execute(
            select(Event).where(Event.id == event_id)
        ).scalar_one_or_none()
        assert saved is not None
        assert saved.name == "Persisted Updated Event"
        assert saved.ticket_price == Decimal("123.45")
        assert isinstance(saved.ticket_price, Decimal)
        assert saved.available_seats == 75
