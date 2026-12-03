"""M18 专业版权益判断与升级申请激活测试。"""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.domain import entitlements
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def test_no_membership_is_false():
    repo = get_repository()
    user = repo.create_user("u-none", "pw", role="user")
    assert entitlements.has_pro_entitlement(user["id"]) is False


def test_active_membership_is_true():
    repo = get_repository()
    user = repo.create_user("u-active", "pw", role="user")
    entitlements.activate_pro(user["id"], days=30)
    assert entitlements.has_pro_entitlement(user["id"]) is True


def test_expired_membership_is_false():
    repo = get_repository()
    user = repo.create_user("u-exp", "pw", role="user")
    now = time.time()
    repo.upsert_plan_membership(user["id"], "pro", "active", now - 100, now - 10)
    assert entitlements.has_pro_entitlement(user["id"]) is False


def test_admin_is_unrestricted():
    repo = get_repository()
    admin = repo.create_user("boss", "pw", role="admin")
    assert entitlements.has_pro_entitlement(admin["id"]) is True


def test_empty_user_is_false():
    assert entitlements.has_pro_entitlement("") is False


def test_activate_pro_sets_active_window():
    repo = get_repository()
    user = repo.create_user("u-activate", "pw", role="user")
    now = time.time()
    record = entitlements.activate_pro(user["id"], days=30, now=now)
    assert record["status"] == "active"
    assert record["starts_at"] == now
    assert record["expires_at"] == now + 30 * 86400


def test_upgrade_request_no_longer_activates_membership(env):
    """M25 行为变更：升级申请不再自动激活专业版权益，等待管理员在后台开通。"""
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        assert _login(client, "alice", "pw123").status_code == 200
        resp = client.post(
            "/api/v1/plans/upgrade-requests",
            json={"plan_id": "pro"},
            headers={"Origin": ORIGIN},
        )
        assert resp.status_code == 200, resp.text
        user_id = client.get("/api/v1/auth/session").json()["user"]["id"]
    assert entitlements.has_pro_entitlement(user_id) is False