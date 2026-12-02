"""M18 专业版 AI 模型选择接口与运行时接入测试（/api/v1/plans/ai-models）。"""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.agents import llm_config
from app.domain import entitlements
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
AI_MODELS = "/api/v1/plans/ai-models"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    monkeypatch.setenv("API_BASE_URL", "https://platform.example/v1")
    monkeypatch.setenv("API_KEY", "sk-platform")
    monkeypatch.setenv("MODEL", "text-m")
    monkeypatch.setenv("VISION_BASE_URL", "https://vision.example/v1")
    monkeypatch.setenv("VISION_API_KEY", "sk-vision")
    monkeypatch.setenv("VISION_MODEL", "vision-m")
    monkeypatch.setenv("IMAGE_BASE_URL", "https://image.example/v1")
    monkeypatch.setenv("IMAGE_API_KEY", "sk-image")
    monkeypatch.setenv("IMAGE_MODEL", "image-m")
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _pro_client(username: str = "alice", password: str = "pw123") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    assert _login(client, username, password).status_code == 200
    entitlements.activate_pro(_uid(client), days=30)
    return client


def _plain_client(username: str = "bob", password: str = "pw456") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    assert _login(client, username, password).status_code == 200
    return client


def _patch(client: TestClient, selections):
    return client.patch(AI_MODELS, json={"selections": selections}, headers={"Origin": ORIGIN})


def test_get_requires_login(env):
    with _client() as client:
        resp = client.get(AI_MODELS)
    assert resp.status_code == 401


def test_no_entitlement_returns_empty_catalog(env):
    with _plain_client() as client:
        resp = client.get(AI_MODELS)
    assert resp.status_code == 200
    body = resp.json()
    assert body["can_select"] is False
    assert body["options"] == {"text": [], "vision": [], "image": []}
    assert body["selections"] == {"text": None, "vision": None, "image": None}
    assert resp.headers.get("cache-control") == "private, no-store"


def test_entitled_get_lists_platform_options(env):
    with _pro_client() as client:
        resp = client.get(AI_MODELS)
    body = resp.json()
    assert body["can_select"] is True
    assert body["options"]["text"] == [{"id": "text-m", "label": "text-m"}]
    assert body["options"]["vision"] == [{"id": "vision-m", "label": "vision-m"}]
    assert body["options"]["image"] == [{"id": "image-m", "label": "image-m"}]
    assert body["selections"] == {"text": None, "vision": None, "image": None}


def test_patch_saves_selections(env):
    with _pro_client() as client:
        resp = _patch(client, {"text": "text-m", "vision": "vision-m", "image": "image-m"})
        assert resp.status_code == 200, resp.text
        assert resp.json()["selections"] == {
            "text": "text-m", "vision": "vision-m", "image": "image-m",
        }
        # 重新读取应保持一致
        again = client.get(AI_MODELS).json()
    assert again["selections"] == {"text": "text-m", "vision": "vision-m", "image": "image-m"}


def test_patch_missing_key_422(env):
    with _pro_client() as client:
        resp = _patch(client, {"text": "text-m"})
    assert resp.status_code == 422


def test_patch_invalid_value_422(env):
    with _pro_client() as client:
        resp = _patch(client, {"text": 123, "vision": None, "image": None})
    assert resp.status_code == 422


def test_patch_wrong_capability_422(env):
    with _pro_client() as client:
        resp = _patch(client, {"text": "vision-m", "vision": None, "image": None})
    assert resp.status_code == 422


def test_patch_delisted_model_409(env):
    with _pro_client() as client:
        resp = _patch(client, {"text": "ghost-m", "vision": None, "image": None})
    assert resp.status_code == 409


def test_patch_without_entitlement_403(env):
    with _plain_client() as client:
        resp = _patch(client, {"text": None, "vision": None, "image": None})
    assert resp.status_code == 403


def test_expired_membership_returns_null_selections(env):
    with _pro_client() as client:
        assert _patch(client, {"text": "text-m", "vision": None, "image": None}).status_code == 200
        user_id = _uid(client)
        now = time.time()
        get_repository().upsert_plan_membership(user_id, "pro", "active", now - 100, now - 10)
        body = client.get(AI_MODELS).json()
    assert body["can_select"] is False
    assert body["selections"] == {"text": None, "vision": None, "image": None}
    assert body["options"] == {"text": [], "vision": [], "image": []}


def test_runtime_uses_selected_plan_model_for_user(env):
    with _pro_client() as client:
        user_id = _uid(client)
        assert _patch(client, {"text": "text-m", "vision": None, "image": None}).status_code == 200
    cfg = llm_config._user_capability_config(user_id)
    assert cfg["text_model"] == "text-m"
    assert cfg["base_url"] == "https://platform.example/v1"
    assert cfg["api_key"] == "sk-platform"


def test_runtime_falls_back_to_personal_when_no_selection(env):
    with _pro_client() as client:
        user_id = _uid(client)
        # 仅选择 text，vision 未选择 -> 回落个人配置
        assert _patch(client, {"text": "text-m", "vision": None, "image": None}).status_code == 200
    repo = get_repository()
    repo.save_personal_model(user_id, "vision", "https://mine.example/v1", "my-vision", "enc")
    cfg = llm_config._user_capability_config(user_id)
    assert cfg["text_model"] == "text-m"
    assert cfg["vision_model"] == "my-vision"


def test_runtime_expired_membership_ignores_selection(env):
    with _pro_client() as client:
        user_id = _uid(client)
        assert _patch(client, {"text": "text-m", "vision": None, "image": None}).status_code == 200
        now = time.time()
        get_repository().upsert_plan_membership(user_id, "pro", "active", now - 100, now - 10)
    cfg = llm_config._user_capability_config(user_id)
    assert cfg["text_model"] == ""


def test_admin_runtime_uses_platform_config(env, monkeypatch):
    with _client() as client:
        assert _login(client, "admin", "secret").status_code == 200
        admin_id = _uid(client)
    # 即便管理员写入选择，运行时仍用平台配置
    get_repository().save_plan_model_selection(admin_id, "text", "text-m")
    monkeypatch.setattr(llm_config, "principal", lambda request: "admin")
    cfg = llm_config.resolve_capability_config(request=None)
    assert cfg["text_model"] == "text-m"
    assert cfg["base_url"] == "https://platform.example/v1"