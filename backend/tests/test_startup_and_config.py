import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import app


def test_app_startup_and_openapi_routes():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        paths = response.json()["paths"]

        expected_paths = [
            "/api/v1/health",
            "/api/v1/auth/register",
            "/api/v1/auth/login",
            "/api/v1/auth/refresh",
            "/api/v1/auth/logout",
            "/api/v1/auth/logout-all",
            "/api/v1/auth/me",
            "/api/v1/profile",
            "/api/v1/profile/farmer",
            "/api/v1/profile/buyer",
            "/api/v1/profile/password",
            "/api/v1/crops",
            "/api/v1/marketplace/crops",
            "/api/v1/marketplace/categories",
            "/api/v1/demand/insights",
            "/api/v1/demand/summary",
            "/api/v1/buyer/dashboard/summary",
            "/api/v1/buyer/dashboard/recent-crops",
            "/api/v1/pools",
            "/api/v1/bids/my",
            "/api/v1/farmer/bids",
            "/api/v1/orders/my",
            "/api/v1/farmer/orders",
            "/api/v1/payments/config",
            "/api/v1/payments/my",
            "/api/v1/farmer/payments",
            "/api/v1/payments/webhooks/{provider_name}",
            "/api/v1/deliveries/my",
            "/api/v1/farmer/deliveries",
            "/api/v1/transporter/deliveries",
            "/api/v1/admin/logistics/summary",
            "/api/v1/admin/deliveries",
            "/api/v1/admin/transporters",
            "/api/v1/mandis",
            "/api/v1/mandi-prices",
            "/api/v1/price-alerts",
            "/api/v1/ai/sessions",
            "/api/v1/ai/chat",
            "/api/v1/notifications",
            "/api/v1/admin",
            "/api/v1/admin/dashboard",
            "/api/v1/admin/analytics",
            "/api/v1/admin/users",
            "/api/v1/admin/farmers",
            "/api/v1/admin/buyers",
            "/api/v1/admin/crops",
            "/api/v1/admin/orders",
            "/api/v1/admin/bids",
            "/api/v1/admin/payments",
            "/api/v1/admin/audit-logs",
        ]
        for expected in expected_paths:
            assert expected in paths, f"Missing route {expected} in OpenAPI schema"


def test_cors_preflight_headers(client: TestClient):
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_config_validation_rejects_invalid_settings():
    with pytest.raises(ValidationError):
        Settings(DATABASE_URL="not-a-valid-url", _env_file=None)

    with pytest.raises(ValidationError):
        Settings(JWT_SECRET_KEY="too-short", _env_file=None)

    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="dev-only-insecure-change-me-32chars-minimum",
            _env_file=None,
        )

    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="staging",
            JWT_SECRET_KEY="dev-only-insecure-change-me-32chars-minimum",
            _env_file=None,
        )

    with pytest.raises(ValidationError):
        Settings(
            PAYMENT_MODE="live",
            PAYMENT_ALLOW_LIVE=False,
            _env_file=None,
        )

    with pytest.raises(ValidationError):
        Settings(
            PAYMENT_MODE="test",
            RAZORPAY_KEY_ID="rzp_live_forbidden123",
            _env_file=None,
        )


def test_config_parses_cors_origins_list():
    cfg = Settings(
        CORS_ORIGINS="http://localhost:5173, https://localhost, capacitor://localhost",
        _env_file=None,
    )
    assert cfg.cors_origins_list == [
        "http://localhost:5173",
        "https://localhost",
        "capacitor://localhost",
    ]
