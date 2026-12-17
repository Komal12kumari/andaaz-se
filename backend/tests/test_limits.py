"""Oversized bodies are refused before authentication, whether or not the client declares a length."""

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

JSON = {"Content-Type": "application/json"}


def client_for(tmp_path):
    return TestClient(create_app(Settings(_env_file=None, data_dir=tmp_path)))


def test_a_large_declared_body_is_refused(tmp_path):
    with client_for(tmp_path) as client:
        r = client.post("/api/v1/auth/sign-in", content=b"a" * 2_000_000, headers=JSON)
    assert (r.status_code, r.json()["error"]["code"]) == (413, "request_too_large")


def test_a_large_body_with_no_declared_length_is_refused(tmp_path):
    with client_for(tmp_path) as client:
        r = client.post("/api/v1/auth/sign-in", content=(b"a" * 100_000 for _ in range(20)), headers=JSON)
    assert r.status_code == 413


def test_the_photo_route_allows_a_photo(tmp_path):
    with client_for(tmp_path) as client:
        r = client.post("/api/v1/recipes/x/compare?step=1", content=b"a" * 3_000_000, headers={"Content-Type": "image/jpeg"})
        assert r.status_code == 401
        r = client.post("/api/v1/recipes/x/compare?step=1", content=b"a" * 7_000_000, headers={"Content-Type": "image/jpeg"})
        assert r.status_code == 413


def test_ordinary_requests_are_untouched(tmp_path):
    with client_for(tmp_path) as client:
        assert client.post("/api/v1/session").status_code == 201
