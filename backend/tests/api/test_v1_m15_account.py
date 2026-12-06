"""M15 第1轮：个人 API 配置（/api/v1/account/models）测试。

覆盖：权限（管理员 403 / 访客 401）、三类能力摘要、密钥只写不读、换地址强制新密钥、
同地址改模型保留密钥、地址与长度校验、删除幂等、串号隔离、连通测试。
"""
import pytest
from fastapi.testclient import TestClient

from app import auth
from app.agents import llm_config
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
KIND_TEXT = "/api/v1/account/models/text"


@pytest.fixture
def env(monkeypatch):
    """启用账号系统并清空机器 App-Key / 限流，避免干扰。"""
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


def _user_client(username: str = "alice", password: str = "pw123") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    resp = _login(client, username, password)
    assert resp.status_code == 200, resp.text
    return client


def _put(client: TestClient, kind: str, base_url: str, model: str, api_key=None):
    body = {"base_url": base_url, "model": model}
    if api_key is not None:
        body["api_key"] = api_key
    return client.put(f"/api/v1/account/models/{kind}", json=body, headers={"Origin": ORIGIN})


# ---------------------------------------------------------------------------
# 权限
# ---------------------------------------------------------------------------
def test_visitor_get_returns_401(env):
    with _client() as client:
        resp = client.get("/api/v1/account/models")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_admin_get_returns_403(env):
    with _client() as client:
        _login(client, "admin", "secret")
        resp = client.get("/api/v1/account/models")
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_admin_put_returns_403(env):
    with _client() as client:
        _login(client, "admin", "secret")
        resp = _put(client, "text", "https://api.example.com/v1", "m", "sk-x")
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# 读取与新建
# ---------------------------------------------------------------------------
def test_initial_summary_all_unconfigured(env):
    with _user_client() as client:
        resp = client.get("/api/v1/account/models")
    body = resp.json()
    assert resp.status_code == 200
    assert body["ai"] == {"text": False, "vision": False, "image": False}
    for kind in ("text", "vision", "image"):
        assert body["providers"][kind] == {"base_url": "", "model": "", "configured": False}
    assert resp.headers.get("cache-control") == "no-store"


def test_put_new_without_key_returns_400(env):
    with _user_client() as client:
        resp = _put(client, "text", "https://api.example.com/v1", "m1")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "API_KEY_REQUIRED"


def test_put_new_with_key_configures_and_hides_key(env):
    with _user_client() as client:
        resp = _put(client, "text", "https://api.example.com/v1", "m1", "sk-very-secret")
        body = resp.json()
    assert resp.status_code == 200
    assert body["providers"]["text"]["configured"] is True
    assert body["providers"]["text"]["model"] == "m1"
    assert body["ai"]["text"] is True
    # 密钥永不出现在响应
    assert "sk-very-secret" not in resp.text
    # 落库为密文，不是明文
    stored = get_repository().get_personal_model(_uid(client), "text")
    assert stored["api_key_enc"] and stored["api_key_enc"] != "sk-very-secret"


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


# ---------------------------------------------------------------------------
# 同地址保留密钥 / 换地址强制新密钥
# ---------------------------------------------------------------------------
def test_put_same_url_change_model_keeps_key(env):
    with _user_client() as client:
        _put(client, "text", "https://api.example.com/v1", "old-model", "sk-keep")
        resp = _put(client, "text", "https://api.example.com/v1", "new-model")
    assert resp.status_code == 200
    assert resp.json()["providers"]["text"]["model"] == "new-model"
    assert resp.json()["providers"]["text"]["configured"] is True


def test_put_changed_url_without_key_returns_400(env):
    with _user_client() as client:
        _put(client, "text", "https://api.example.com/v1", "m", "sk-1")
        resp = _put(client, "text", "https://other.example.com/v1", "m")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "API_KEY_REQUIRED"


def test_put_changed_url_with_key_ok(env):
    with _user_client() as client:
        _put(client, "text", "https://api.example.com/v1", "m", "sk-1")
        resp = _put(client, "text", "https://other.example.com/v1", "m2", "sk-2")
    assert resp.status_code == 200
    assert resp.json()["providers"]["text"]["base_url"] == "https://other.example.com/v1"


# ---------------------------------------------------------------------------
# 字段校验
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.com/v1",
        "https://api.example.com/v1?x=1",
        "https://user:pass@api.example.com/v1",
        "https://api.example.com/v1#frag",
    ],
)
def test_put_invalid_url_rejected(env, url):
    with _user_client() as client:
        resp = _put(client, "text", url, "m", "sk")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_put_model_too_long_rejected(env):
    with _user_client() as client:
        resp = _put(client, "text", "https://api.example.com/v1", "x" * 161, "sk")
    assert resp.status_code == 400


def test_put_unknown_kind_rejected(env):
    with _user_client() as client:
        resp = _put(client, "audio", "https://api.example.com/v1", "m", "sk")
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# 删除幂等
# ---------------------------------------------------------------------------
def test_delete_is_idempotent(env):
    with _user_client() as client:
        _put(client, "vision", "https://api.example.com/v1", "vm", "sk-v")
        first = client.delete(f"/api/v1/account/models/vision", headers={"Origin": ORIGIN})
        second = client.delete(f"/api/v1/account/models/vision", headers={"Origin": ORIGIN})
    assert first.status_code == 200 and second.status_code == 200
    assert second.json()["providers"]["vision"]["configured"] is False


# ---------------------------------------------------------------------------
# 串号隔离
# ---------------------------------------------------------------------------
def test_cross_account_isolation(env):
    auth.create_user("alice", "pw123", role="user")
    auth.create_user("bob", "pw456", role="user")
    with _client() as ca:
        _login(ca, "alice", "pw123")
        _put(ca, "text", "https://alice.example/v1", "am", "sk-alice")
    with _client() as cb:
        _login(cb, "bob", "pw456")
        resp = cb.get("/api/v1/account/models")
    assert resp.json()["providers"]["text"]["configured"] is False
    assert resp.json()["ai"]["text"] is False


# ---------------------------------------------------------------------------
# 连通测试
# ---------------------------------------------------------------------------
def test_test_model_not_configured_returns_400(env):
    with _user_client() as client:
        resp = client.post("/api/v1/account/models/text/test", headers={"Origin": ORIGIN})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "MODEL_NOT_CONFIGURED"


def test_test_model_ok_uses_stored_config(env, monkeypatch):
    captured = {}

    def fake_test(base_url, api_key, model, *, personal_kind):
        captured.update(base_url=base_url, api_key=api_key, model=model, kind=personal_kind)
        return {"ok": True, "latency_ms": 9}

    monkeypatch.setattr(llm_config, "test_llm_config", fake_test)
    with _user_client() as client:
        _put(client, "text", "https://api.example.com/v1", "m1", "sk-stored")
        resp = client.post("/api/v1/account/models/text/test", headers={"Origin": ORIGIN})
    assert resp.status_code == 200
    assert resp.json() == {"ok": True, "latency_ms": 9}
    assert captured["api_key"] == "sk-stored"
    assert captured["model"] == "m1"
    assert captured["kind"] == "text"


def test_saved_text_config_reaches_ask_stream_and_other_capabilities_keep_platform_defaults(env, monkeypatch):
    import json

    from app.api.v1 import ask_v1

    monkeypatch.setenv("IMAGE_BASE_URL", "https://platform.example/v1")
    monkeypatch.setenv("IMAGE_API_KEY", "platform-key")
    monkeypatch.setenv("IMAGE_MODEL", "platform-image")
    captured = []

    async def stream(messages, cfg=None):
        captured.append((messages, cfg))
        yield "小罗盘"
        yield "在回复。"

    monkeypatch.setattr(ask_v1, "stream_llm_messages", stream)
    with _user_client() as client:
        saved = _put(client, "text", "https://models.example/v1", "my-text", "user-key")
        assert saved.json()["effective_ai"]["image"] is True
        assert client.get("/api/v1/auth/session").json()["ai"]["text"] is True
        response = client.post("/api/v1/ask", json={"question": "核对库存"}, headers={
            "Origin": ORIGIN, "Accept": "text/event-stream, application/json",
        })

    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    events = [(event[7:], json.loads(data[6:])) for event, data in (
        block.splitlines() for block in response.text.strip().split("\n\n")
    )]
    assert events == [
        ("answer_delta", {"text": "小罗盘", "demo": False}),
        ("answer_delta", {"text": "在回复。", "demo": False}),
        ("done", {"answer": "小罗盘在回复。", "demo": False}),
    ]
    messages, config = captured[0]
    assert messages[-1] == {"role": "user", "content": "核对库存"}
    assert config["base_url"] == "https://models.example/v1" and config["text_model"] == "my-text"
    assert config["personal_kinds"] == ("text",) and config["image_model"] == "platform-image"
