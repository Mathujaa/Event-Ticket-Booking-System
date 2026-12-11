from fastapi.testclient import TestClient
import pytest


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
)
def test_cors_allows_configured_frontend_origins(
    client: TestClient,
    origin: str,
) -> None:
    """Allowed frontend origins should receive Access-Control-Allow-Origin."""
    response = client.get("/api/health", headers={"Origin": origin})

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == origin


def test_cors_preflight_allows_methods_and_authorization_header(
    client: TestClient,
) -> None:
    """Preflight OPTIONS requests from allowed origins must permit auth headers and methods."""
    response = client.options(
        "/api/events",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Authorization, Content-Type",
        },
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
    allowed_headers = response.headers.get("access-control-allow-headers", "").lower()
    assert "authorization" in allowed_headers
    assert "content-type" in allowed_headers


def test_cors_rejects_unapproved_origin(client: TestClient) -> None:
    """Unapproved origins must not receive Access-Control-Allow-Origin."""
    response = client.get(
        "/api/health",
        headers={"Origin": "https://evil.example.com"},
    )

    assert "access-control-allow-origin" not in response.headers
