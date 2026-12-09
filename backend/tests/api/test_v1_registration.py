from collections import deque
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import auth
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, UsernameTakenError, get_repository, set_repository


PATH = "/api/v1/auth/register"
ORIGIN = {"Origin": "http://testserver"}
PASSWORD = "test-user-password"


@pytest.fixture(autouse=True)
def registration_env(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-configured-admin-password")
    monkeypatch.setattr(auth, "_registration_attempts", deque())


def test_registration_creates_a_normal_session_and_existing_login_still_works(client):
    assert client.get("/api/v1/auth/session").json()["registration_enabled"] is True
    response = client.post(PATH, headers=ORIGIN, json={"username": "演示卖家", "password": PASSWORD})
    assert response.status_code == 201
    assert response.headers["cache-control"] == "no-store"
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    user = response.json()["user"]
    assert user["role"] == "user"
    assert PASSWORD not in response.text and "password_hash" not in response.text
    record = get_repository().get_user_by_username(user["username"])
    assert record["password_hash"] != PASSWORD and auth.verify_password(PASSWORD, record["password_hash"])
    assert client.get("/api/v1/auth/session").json()["user"] == user
    assert client.get("/api/v1/admin/users").status_code == 403
    assert client.post(PATH, headers=ORIGIN, json={"username": "another", "password": PASSWORD}).status_code == 409
    assert client.delete("/api/v1/auth/session", headers=ORIGIN).status_code == 204
    login = client.post("/api/v1/auth/session", headers=ORIGIN, json={"username": user["username"], "password": PASSWORD})
    assert login.json()["user"] == user


def test_registration_rejects_invalid_origin_role_and_password(client):
    form = {"username": "alice", "password": PASSWORD}
    assert client.post(PATH, json=form).status_code == 403
    assert client.post(PATH, headers={"Origin": "https://different.example"}, json=form).status_code == 403
    assert client.post(PATH, headers=ORIGIN, json={**form, "role": "admin"}).status_code == 422
    assert client.post(PATH, headers=ORIGIN, json={**form, "password": "short"}).status_code == 400
    assert get_repository().get_user_by_username("alice") is None


def test_registration_suggests_available_names_and_reserves_admin(client, tmp_path):
    set_repository(SqlRepository(build_engine(f"sqlite:///{(tmp_path / 'register.db').as_posix()}")))
    auth.create_user("alice", PASSWORD)
    auth.create_user("alice_2", PASSWORD)
    response = client.post(PATH, headers=ORIGIN, json={"username": "alice", "password": PASSWORD})
    assert response.status_code == 409
    assert response.json()["error"]["details"]["suggestions"] == ["alice_3", "alice_4", "alice_5"]
    response = client.post(PATH, headers=ORIGIN, json={"username": "ＡＤＭＩＮ", "password": PASSWORD})
    assert response.status_code == 409
    assert get_repository().get_user_by_username("ＡＤＭＩＮ") is None


def test_registration_is_limited_even_on_success_and_spoofed_forwarding(client, monkeypatch):
    monkeypatch.setattr(auth, "REGISTRATION_LIMIT_PER_CLIENT", 2)
    for i in range(2):
        form = {"username": f"test{i}", "password": PASSWORD}
        assert client.post(PATH, headers=ORIGIN, json=form).status_code == 201
        assert client.delete("/api/v1/auth/session", headers=ORIGIN).status_code == 204
    response = client.post(PATH, headers={**ORIGIN, "X-Forwarded-For": "198.51.100.1"},
                           json={"username": "test2", "password": PASSWORD})
    assert response.status_code == 429
    assert get_repository().get_user_by_username("test2") is None


@pytest.mark.parametrize("sqlite", [False, True])
def test_repository_username_creation_is_atomic(sqlite, tmp_path):
    repo = SqlRepository(build_engine(f"sqlite:///{(tmp_path / 'concurrent.db').as_posix()}")) if sqlite else get_repository()

    def add():
        try:
            repo.create_user("same", "test-hash")
            return True
        except UsernameTakenError:
            return False

    with ThreadPoolExecutor(max_workers=2) as executor:
        assert sum(executor.map(lambda _: add(), range(2))) == 1
