from fastapi.testclient import TestClient

from app.api.v1 import health as health_router


def test_health_endpoint_connected(client: TestClient):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["version"] == "0.1.0"


def test_health_endpoint_returns_503_when_db_unavailable(client: TestClient, monkeypatch):
    monkeypatch.setattr(health_router, "check_database_connection", lambda _db: False)
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "unavailable"


def test_standard_not_found_error_format(client: TestClient):
    response = client.get("/api/v1/nonexistent-endpoint")
    assert response.status_code == 404
    body = response.json()
    assert body["code"] == "NOT_FOUND"
    assert "detail" in body
    assert body["errors"] is None


def test_standard_validation_error_format(client: TestClient):
    response = client.post("/api/v1/auth/register", json={"phone": "123"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["detail"] == "Request validation failed."
    assert isinstance(body["errors"], list)
    assert len(body["errors"]) > 0
