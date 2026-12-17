"""Accounts, with the real boto3 Cognito client talking to tests/fake_aws.py."""

import time
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.container import ConfigurationError, build_container
from tests.fake_aws import CODE, FakeAws

API = "/api/v1"
DADI = {"email": "dadi@example.com", "password": "Gajar-halwa-9"}
NANI = {"email": "nani@example.com", "password": "Masala-chai-7"}


@pytest.fixture
def aws(monkeypatch):
    fake = FakeAws().start()
    for key in ("AWS_PROFILE", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    for key, value in fake.env().items():
        monkeypatch.setenv(key, value)
    for person in (DADI, NANI):
        fake.users[person["email"]] = {"password": person["password"], "confirmed": True, "sub": person["email"]}
    yield fake
    fake.stop()


def settings_for(tmp_path, **overrides) -> Settings:
    values = dict(
        data_dir=tmp_path / "data", auth_backend="cognito", aws_region="ap-south-1",
        cognito_user_pool_id="ap-south-1_test", cognito_client_id="testclient",
    )
    return Settings(_env_file=None, **(values | overrides))


@contextmanager
def app_for(tmp_path, **overrides):
    with TestClient(create_app(settings_for(tmp_path, **overrides))) as client:
        yield client


@pytest.fixture
def client(aws, tmp_path):
    with app_for(tmp_path) as c:
        yield c


def sign_in(client, person=DADI) -> dict:
    r = client.post(f"{API}/auth/sign-in", json=person)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['token']}"}


def code_of(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_there_are_no_anonymous_sessions(client):
    assert code_of(client.post(f"{API}/session")) == (403, "sign_in_required")
    assert client.get(f"{API}/recipes").status_code == 401


def test_signing_in_opens_a_cookbook(client):
    r = client.get(f"{API}/recipes", headers=sign_in(client))
    assert r.status_code == 200
    assert r.json()["data"]


def test_the_same_person_gets_the_same_cookbook_every_time(client):
    first = sign_in(client)
    client.post(f"{API}/recipes/gajar-ka-halwa/favorite", headers=first, json={"favorite": True})
    assert client.get(f"{API}/recipes/gajar-ka-halwa", headers=sign_in(client)).json()["data"]["favorite"]


def test_two_people_have_separate_cookbooks(client):
    client.post(f"{API}/recipes/gajar-ka-halwa/favorite", headers=sign_in(client), json={"favorite": True})
    assert not client.get(f"{API}/recipes/gajar-ka-halwa", headers=sign_in(client, NANI)).json()["data"]["favorite"]


def test_the_email_is_not_case_sensitive(client):
    sign_in(client, {**DADI, "email": " Dadi@Example.com "})


@pytest.mark.parametrize("attempt", [{**DADI, "password": "wrong"}, {"email": "nobody@example.com", "password": "wrong"}])
def test_a_wrong_password_and_an_unknown_email_look_the_same(client, attempt):
    r = client.post(f"{API}/auth/sign-in", json=attempt)
    assert r.json()["error"] == {"code": "invalid_credentials", "message": "That email and password don’t match."}


def test_signing_out_ends_every_session(client):
    phone, laptop = sign_in(client), sign_in(client)
    assert client.post(f"{API}/auth/sign-out", headers=phone).status_code == 200
    assert client.get(f"{API}/recipes", headers=phone).status_code == 401
    assert client.get(f"{API}/recipes", headers=laptop).status_code == 401
    assert client.get(f"{API}/recipes", headers=sign_in(client)).status_code == 200


def test_sessions_expire(client, monkeypatch):
    auth = sign_in(client)
    later = time.time() + 13 * 3600
    monkeypatch.setattr(time, "time", lambda: later)
    assert client.get(f"{API}/recipes", headers=auth).status_code == 401


@pytest.mark.parametrize("tamper", [
    lambda t: t[:-1] + ("0" if t[-1] != "0" else "1"),
    lambda t: ".".join([t.split(".")[0], t.split(".")[1], "9999999999", t.split(".")[3]]),
    lambda t: t.split(".")[0],
    lambda t: "",
    lambda t: "a.b.c.d",
])
def test_a_changed_token_is_refused(client, tamper):
    token = sign_in(client)["Authorization"].removeprefix("Bearer ")
    assert client.get(f"{API}/recipes", headers={"Authorization": f"Bearer {tamper(token)}"}).status_code == 401


def test_an_anonymous_token_does_not_work_once_accounts_are_on(aws, tmp_path):
    with app_for(tmp_path, auth_backend="local") as client:
        token = client.post(f"{API}/session").json()["data"]["token"]
    with app_for(tmp_path) as client:
        assert client.get(f"{API}/recipes", headers={"Authorization": f"Bearer {token}"}).status_code == 401


# --- sign up, confirm, reset


def test_sign_up_is_closed_unless_switched_on(client, aws):
    r = client.post(f"{API}/auth/sign-up", json={"name": "Mausi", "email": "mausi@example.com", "password": "Aam-achaar-5"})
    assert code_of(r) == (403, "sign_up_closed")
    assert "mausi@example.com" not in aws.users


def test_sign_up_confirm_sign_in(aws, tmp_path):
    person = {"email": "mausi@example.com", "password": "Aam-achaar-5"}
    with app_for(tmp_path, cognito_allow_sign_up=True) as client:
        assert client.post(f"{API}/auth/sign-up", json={"name": "Mausi", **person}).status_code == 200
        assert code_of(client.post(f"{API}/auth/sign-in", json=person)) == (403, "unconfirmed")
        assert code_of(client.post(f"{API}/auth/confirm", json={"email": person["email"], "code": "000000"})) == (422, "invalid_code")
        assert client.post(f"{API}/auth/confirm", json={"email": person["email"], "code": CODE}).status_code == 200
        sign_in(client, person)


def test_signing_up_with_a_taken_address_does_not_say_so(aws, tmp_path):
    with app_for(tmp_path, cognito_allow_sign_up=True) as client:
        r = client.post(f"{API}/auth/sign-up", json={"name": "Someone", "email": DADI["email"], "password": "Another-pass-1"})
        assert r.json() == {"success": True, "data": None, "error": None}
    assert aws.users[DADI["email"]]["password"] == DADI["password"]


def test_forgot_answers_the_same_for_known_and_unknown_addresses(client):
    known = client.post(f"{API}/auth/forgot", json={"email": DADI["email"]})
    unknown = client.post(f"{API}/auth/forgot", json={"email": "nobody@example.com"})
    assert known.json() == unknown.json() == {"success": True, "data": None, "error": None}


def test_resetting_the_password(client):
    new = {"email": DADI["email"], "password": "Kesar-pista-3"}
    assert code_of(client.post(f"{API}/auth/reset", json={**new, "code": "000000"})) == (422, "invalid_code")
    assert client.post(f"{API}/auth/reset", json={**new, "code": CODE}).status_code == 200
    sign_in(client, new)


def test_resetting_the_password_signs_out_other_devices(client):
    lost_phone = sign_in(client)
    new = {"email": DADI["email"], "password": "Kesar-pista-3"}
    assert client.post(f"{API}/auth/reset", json={**new, "code": CODE}).status_code == 200
    assert client.get(f"{API}/recipes", headers=lost_phone).status_code == 401
    assert client.get(f"{API}/recipes", headers=sign_in(client, new)).status_code == 200


def test_a_weak_password_is_explained(client):
    r = client.post(f"{API}/auth/reset", json={"email": DADI["email"], "code": CODE, "password": "short"})
    assert code_of(r) == (422, "weak_password")


# --- abuse and leaks


def test_repeated_attempts_on_one_address_stop_reaching_cognito(client, aws):
    for _ in range(10):
        client.post(f"{API}/auth/sign-in", json={**DADI, "password": "guess"})
    calls = len(aws.calls)
    assert code_of(client.post(f"{API}/auth/sign-in", json=DADI)) == (429, "too_many_requests")
    assert len(aws.calls) == calls


def test_someone_elses_failures_do_not_lock_you_out(aws, tmp_path):
    app = create_app(settings_for(tmp_path))
    with TestClient(app, client=("203.0.113.9", 50000)) as stranger:
        for _ in range(11):
            stranger.post(f"{API}/auth/sign-in", json={**DADI, "password": "guess"})
        assert code_of(stranger.post(f"{API}/auth/sign-in", json=DADI)) == (429, "too_many_requests")
        family = TestClient(app, client=("198.51.100.4", 50000))
        assert family.post(f"{API}/auth/sign-in", json=DADI).status_code == 200


def test_a_malformed_request_does_not_echo_the_password(client):
    r = client.post(f"{API}/auth/sign-in", json={"email": "not-an-email", "password": "Secret-value-1"})
    assert r.status_code == 422
    assert "Secret-value-1" not in r.text


def test_passwords_are_not_logged(client, caplog):
    caplog.set_level("DEBUG", logger="app")
    client.post(f"{API}/auth/sign-in", json={**DADI, "password": "Secret-value-2"})
    assert "Secret-value-2" not in caplog.text


# --- configuration


def test_health_says_whether_there_are_accounts(client):
    data = client.get(f"{API}/health").json()["data"]
    assert (data["accounts"], data["sign_up_open"]) == (True, False)


def test_local_mode_says_it_has_no_accounts(tmp_path):
    with app_for(tmp_path, auth_backend="local") as client:
        assert code_of(client.post(f"{API}/auth/sign-in", json=DADI)) == (501, "accounts_unavailable")
        assert not client.get(f"{API}/health").json()["data"]["accounts"]


@pytest.mark.parametrize(("override", "name"), [
    ({"cognito_user_pool_id": None}, "COGNITO_USER_POOL_ID"),
    ({"cognito_client_id": None}, "COGNITO_CLIENT_ID"),
])
def test_missing_settings_are_named(tmp_path, override, name):
    with pytest.raises(ConfigurationError, match=name):
        build_container(settings_for(tmp_path, **override))
