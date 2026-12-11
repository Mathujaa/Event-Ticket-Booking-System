from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models.event import Event
from app.models.user import User


def _create_user_token(db_session: Session, email: str, role: str = "user") -> str:
    """Seed a user and return a valid JWT access token."""
    user = User(
        name="Search Tester",
        email=email,
        password_hash=hash_password("StrongPass123"),
        role=role,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return create_access_token(subject=str(user.id), role=user.role)


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _seed_sample_events(db_session: Session) -> dict[str, Event]:
    """Seed a deterministic set of past and upcoming events for search tests."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    events = [
        Event(
            event_code="PAST-ROCK",
            name="Past Rock Concert",
            venue="Grand Arena",
            category="Music",
            date_time=now - timedelta(days=3),
            ticket_price=Decimal("45.00"),
            available_seats=50,
        ),
        Event(
            event_code="UP-TECH-1",
            name="Python & AI Summit",
            venue="Convention Hall North",
            category="Technology",
            date_time=now + timedelta(days=5),
            ticket_price=Decimal("49.99"),
            available_seats=120,
        ),
        Event(
            event_code="UP-MUSIC-1",
            name="Indie Jazz Night",
            venue="Blue Note Club",
            category="Music",
            date_time=now + timedelta(days=2),
            ticket_price=Decimal("19.99"),
            available_seats=80,
        ),
        Event(
            event_code="UP-MUSIC-2",
            name="Symphony Gala 100% Live",
            venue="Grand Arena Downtown",
            category="Music",
            date_time=now + timedelta(days=10),
            ticket_price=Decimal("120.50"),
            available_seats=200,
        ),
        Event(
            event_code="UP-ART-1",
            name="Modern_Art Expo",
            venue="City Gallery",
            category="Art",
            date_time=now + timedelta(days=7),
            ticket_price=Decimal("0.00"),
            available_seats=300,
        ),
    ]
    db_session.add_all(events)
    db_session.commit()
    return {event.event_code: event for event in events}


def test_unauthenticated_search_returns_401(client: TestClient) -> None:
    """GET /api/events/search must reject unauthenticated requests with HTTP 401."""
    response = client.get("/api/events/search")

    assert response.status_code == 401


def test_search_without_filters_returns_all_upcoming_events_chronologically(
    client: TestClient,
    db_session: Session,
) -> None:
    """Searching without filters returns upcoming events only, ordered by date_time."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search1@example.com")

    response = client.get("/api/events/search", headers=_auth_header(token))

    assert response.status_code == 200
    codes = [item["event_code"] for item in response.json()]
    assert codes == ["UP-MUSIC-1", "UP-TECH-1", "UP-ART-1", "UP-MUSIC-2"]
    assert "PAST-ROCK" not in codes


def test_search_by_name_partial_and_case_insensitive(
    client: TestClient,
    db_session: Session,
) -> None:
    """Search by name supports partial and case-insensitive matching."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search2@example.com")

    exact_resp = client.get(
        "/api/events/search",
        params={"name": "Python & AI Summit"},
        headers=_auth_header(token),
    )
    assert exact_resp.status_code == 200
    assert [e["event_code"] for e in exact_resp.json()] == ["UP-TECH-1"]

    partial_resp = client.get(
        "/api/events/search",
        params={"name": "jAzZ"},
        headers=_auth_header(token),
    )
    assert partial_resp.status_code == 200
    assert [e["event_code"] for e in partial_resp.json()] == ["UP-MUSIC-1"]


def test_search_by_venue_partial_and_case_insensitive(
    client: TestClient,
    db_session: Session,
) -> None:
    """Search by venue supports partial and case-insensitive matching and excludes past events."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search3@example.com")

    response = client.get(
        "/api/events/search",
        params={"venue": "grand arena"},
        headers=_auth_header(token),
    )

    assert response.status_code == 200
    assert [e["event_code"] for e in response.json()] == ["UP-MUSIC-2"]


def test_search_by_category_case_insensitive(
    client: TestClient,
    db_session: Session,
) -> None:
    """Search by category matches case-insensitively across upcoming events."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search4@example.com")

    response = client.get(
        "/api/events/search",
        params={"category": "mUsIc"},
        headers=_auth_header(token),
    )

    assert response.status_code == 200
    assert [e["event_code"] for e in response.json()] == ["UP-MUSIC-1", "UP-MUSIC-2"]


def test_search_by_min_max_and_price_range_with_exact_decimal_boundaries(
    client: TestClient,
    db_session: Session,
) -> None:
    """Price filters use inclusive boundaries and exact Decimal ExactMoney comparisons."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search5@example.com")

    min_resp = client.get(
        "/api/events/search",
        params={"min_price": "49.99"},
        headers=_auth_header(token),
    )
    assert min_resp.status_code == 200
    assert [e["event_code"] for e in min_resp.json()] == ["UP-TECH-1", "UP-MUSIC-2"]

    max_resp = client.get(
        "/api/events/search",
        params={"max_price": "19.99"},
        headers=_auth_header(token),
    )
    assert max_resp.status_code == 200
    assert [e["event_code"] for e in max_resp.json()] == ["UP-MUSIC-1", "UP-ART-1"]

    range_resp = client.get(
        "/api/events/search",
        params={"min_price": "19.99", "max_price": "49.99"},
        headers=_auth_header(token),
    )
    assert range_resp.status_code == 200
    assert [e["event_code"] for e in range_resp.json()] == ["UP-MUSIC-1", "UP-TECH-1"]


def test_search_by_start_date_end_date_and_date_range(
    client: TestClient,
    db_session: Session,
) -> None:
    """Date filters support start_date, end_date, and combined inclusive UTC date ranges."""
    seeded = _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search6@example.com")

    start_iso = seeded["UP-TECH-1"].date_time.isoformat().replace("+00:00", "Z")
    end_iso = seeded["UP-ART-1"].date_time.isoformat().replace("+00:00", "Z")

    start_resp = client.get(
        "/api/events/search",
        params={"start_date": start_iso},
        headers=_auth_header(token),
    )
    assert start_resp.status_code == 200
    assert [e["event_code"] for e in start_resp.json()] == [
        "UP-TECH-1",
        "UP-ART-1",
        "UP-MUSIC-2",
    ]

    end_resp = client.get(
        "/api/events/search",
        params={"end_date": end_iso},
        headers=_auth_header(token),
    )
    assert end_resp.status_code == 200
    assert [e["event_code"] for e in end_resp.json()] == [
        "UP-MUSIC-1",
        "UP-TECH-1",
        "UP-ART-1",
    ]

    range_resp = client.get(
        "/api/events/search",
        params={"start_date": start_iso, "end_date": end_iso},
        headers=_auth_header(token),
    )
    assert range_resp.status_code == 200
    assert [e["event_code"] for e in range_resp.json()] == ["UP-TECH-1", "UP-ART-1"]


def test_search_date_only_boundaries_and_past_start_date_still_excludes_past_events(
    client: TestClient,
    db_session: Session,
) -> None:
    """Date-only bounds include the full UTC day and past events remain excluded."""
    seeded = _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search7@example.com")

    target_day = seeded["UP-ART-1"].date_time.date().isoformat()
    day_resp = client.get(
        "/api/events/search",
        params={"start_date": target_day, "end_date": target_day},
        headers=_auth_header(token),
    )
    assert day_resp.status_code == 200
    assert [e["event_code"] for e in day_resp.json()] == ["UP-ART-1"]

    past_start = (datetime.now(timezone.utc) - timedelta(days=30)).date().isoformat()
    past_filter_resp = client.get(
        "/api/events/search",
        params={"start_date": past_start},
        headers=_auth_header(token),
    )
    assert past_filter_resp.status_code == 200
    codes = [e["event_code"] for e in past_filter_resp.json()]
    assert "PAST-ROCK" not in codes


def test_search_multiple_filters_combined_with_and_logic(
    client: TestClient,
    db_session: Session,
) -> None:
    """Combining multiple query parameters must apply AND logic across all filters."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search8@example.com")

    response = client.get(
        "/api/events/search",
        params={
            "category": "music",
            "venue": "arena",
            "min_price": "100.00",
            "max_price": "150.00",
        },
        headers=_auth_header(token),
    )

    assert response.status_code == 200
    assert [e["event_code"] for e in response.json()] == ["UP-MUSIC-2"]


def test_search_no_matches_returns_empty_list(
    client: TestClient,
    db_session: Session,
) -> None:
    """Search with no matching events must return HTTP 200 and an empty list."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search9@example.com")

    response = client.get(
        "/api/events/search",
        params={"name": "Nonexistent Festival 999"},
        headers=_auth_header(token),
    )

    assert response.status_code == 200
    assert response.json() == []


def test_search_blank_text_parameters_handled_consistently(
    client: TestClient,
    db_session: Session,
) -> None:
    """Blank whitespace-only text parameters should behave consistently as unset filters."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search10@example.com")

    response = client.get(
        "/api/events/search",
        params={"name": "   ", "venue": "", "category": "  "},
        headers=_auth_header(token),
    )

    assert response.status_code == 200
    assert [e["event_code"] for e in response.json()] == [
        "UP-MUSIC-1",
        "UP-TECH-1",
        "UP-ART-1",
        "UP-MUSIC-2",
    ]


def test_search_special_characters_and_sql_injection_inputs_handled_safely(
    client: TestClient,
    db_session: Session,
) -> None:
    """LIKE wildcards and SQL-injection payloads must be treated as literal search text."""
    _seed_sample_events(db_session)
    token = _create_user_token(db_session, "search11@example.com")

    percent_resp = client.get(
        "/api/events/search",
        params={"name": "100%"},
        headers=_auth_header(token),
    )
    assert percent_resp.status_code == 200
    assert [e["event_code"] for e in percent_resp.json()] == ["UP-MUSIC-2"]

    underscore_resp = client.get(
        "/api/events/search",
        params={"name": "Modern_Art"},
        headers=_auth_header(token),
    )
    assert underscore_resp.status_code == 200
    assert [e["event_code"] for e in underscore_resp.json()] == ["UP-ART-1"]

    sqli_resp = client.get(
        "/api/events/search",
        params={"name": "' OR '1'='1'; DROP TABLE events; --"},
        headers=_auth_header(token),
    )
    assert sqli_resp.status_code == 200
    assert sqli_resp.json() == []

    after_sqli_resp = client.get("/api/events/search", headers=_auth_header(token))
    assert after_sqli_resp.status_code == 200
    assert len(after_sqli_resp.json()) == 4


@pytest.mark.parametrize(
    "params",
    [
        {"min_price": "-1"},
        {"max_price": "-0.01"},
        {"min_price": "50.00", "max_price": "20.00"},
        {"min_price": "not-a-price"},
        {"max_price": "10.999"},
        {"start_date": "not-a-date"},
        {"end_date": "2026-13-45"},
        {"start_date": "2026-12-25T10:00:00Z", "end_date": "2026-12-20T10:00:00Z"},
        {"start_date": "2026-12-25", "end_date": "2026-12-20"},
    ],
)
def test_search_rejects_invalid_price_and_date_filters(
    client: TestClient,
    db_session: Session,
    params: dict[str, str],
) -> None:
    """Negative prices, inverted ranges, and malformed dates/prices must return HTTP 422."""
    token = _create_user_token(db_session, "search12@example.com")

    response = client.get(
        "/api/events/search",
        params=params,
        headers=_auth_header(token),
    )

    assert response.status_code == 422
