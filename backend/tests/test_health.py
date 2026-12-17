import pytest
from fastapi.testclient import TestClient

from app.core.config import AppMode, Settings, get_settings
from app.main import app


@pytest.fixture
def client():
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, app_mode=AppMode.DEMO)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_reports_demo_mode(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {
        "success": True,
        "data": {
            "status": "ok",
            "service": "virasat-ai",
            "version": "0.1.0",
            "mode": "demo",
            "ai_processing_available": False,
            "accounts": False,
            "sign_up_open": False,
        },
        "error": None,
    }


def test_health_reports_ai_switched_on_in_aws_mode(client):
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None, app_mode=AppMode.AWS)
    data = client.get("/api/v1/health").json()["data"]
    assert data["mode"] == "aws"
    assert data["ai_processing_available"] is True


def test_unknown_route_uses_error_envelope(client):
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["success"] is False
    assert response.json()["error"]["code"] == "http_404"


def test_wrong_method_uses_error_envelope(client):
    response = client.post("/api/v1/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "http_405"


def test_cors_allows_local_frontend(client):
    response = client.get("/api/v1/health", headers={"Origin": "http://localhost:3000"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_cors_origins_parse_from_comma_separated_env(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "https://a.example, https://b.example")
    assert Settings(_env_file=None).cors_origins == ["https://a.example", "https://b.example"]
