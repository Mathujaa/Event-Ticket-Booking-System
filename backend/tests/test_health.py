from fastapi.testclient import TestClient


def test_health_check_returns_ok(client: TestClient) -> None:
    """GET /api/health should return HTTP 200 and {'status': 'ok'}."""
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
