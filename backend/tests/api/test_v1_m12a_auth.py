"""M12a 登录会话与管理员模型权限 API 测试。

覆盖：登录成功/失败/限流/Cookie 属性/过期/注销/轮换、管理员能力三态、
普通用户与访客演示路径、提权防护、同源校验、机器兼容、初始化幂等。
"""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.agents import llm_config
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
LLM_ENV_KEYS = (
    "API_BASE_URL",
    "API_KEY",
    "MODEL",
    "VISION_BASE_URL",
    "VISION_API_KEY",
    "VISION_MODEL",
    "IMAGE_BASE_URL",
    "IMAGE_API_KEY",
    "IMAGE_MODEL",
)
EVIL_HEADERS = {
    "X-Force-Mode": "real",
    "X-LLM-Base-Url": "https://evil.example/v1",
    "X-LLM-Key": "attacker-key",
    "X-LLM-Model": "attacker-model",
}


@pytest.fixture(autouse=True)
def _reset_login_attempts():
    auth.reset_login_attempts()
    yield
    auth.reset_login_attempts()


@pytest.fixture
def admin_env(monkeypatch):
    """启用账号系统（配置管理员密码），并清空 app-key，避免干扰 Origin 分支。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SAILCOMPASS_LOGIN_MAX_ATTEMPTS", raising=False)
    return monkeypatch


def _configure_models(monkeypatch, text=False, vision=False, image=False):
    """设置服务端 .env 模型配置（先清空所有，避免受本机 .env 影响）。"""
    for key in LLM_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    if text:
        monkeypatch.setenv("API_BASE_URL", "https://server.example/v1")
        monkeypatch.setenv("API_KEY", "sk-server")
        monkeypatch.setenv("MODEL", "srv-model")
    if vision:
        monkeypatch.setenv("VISION_BASE_URL", "https://vision.example/v1")
        monkeypatch.setenv("VISION_API_KEY", "sk-vision")
        monkeypatch.setenv("VISION_MODEL", "vision-model")
    if image:
        monkeypatch.setenv("IMAGE_BASE_URL", "https://image.example/v1")
        monkeypatch.setenv("IMAGE_API_KEY", "sk-image")
        monkeypatch.setenv("IMAGE_MODEL", "image-model")


def _new_client(base_url: str = ORIGIN) -> TestClient:
    return TestClient(app, base_url=base_url)


def _login(client: TestClient, username: str = "admin", password: str = "secret", origin: str = ORIGIN):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": origin},
    )


# ---------------------------------------------------------------------------
# 未启用账号系统
# ---------------------------------------------------------------------------
def test_get_session_visitor_when_disabled(monkeypatch):
    monkeypatch.delenv("SAILCOMPASS_ADMIN_PASSWORD", raising=False)
    _configure_models(monkeypatch, text=True)
    with _new_client() as client:
        resp = client.get("/api/v1/auth/session")
    assert resp.status_code == 200
    assert resp.json() == {"user": None, "ai": {"text": False, "vision": False, "image": False}}
    assert resp.headers.get("cache-control") == "no-store"


def test_post_session_disabled_returns_401(monkeypatch):
    monkeypatch.delenv("SAILCOMPASS_ADMIN_PASSWORD", raising=False)
    with _new_client() as client:
        resp = client.post("/api/v1/auth/session", json={"username": "admin", "password": "x"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_DISABLED"


# ---------------------------------------------------------------------------
# 登录成功与 Cookie 属性
# ---------------------------------------------------------------------------
def test_login_sets_httponly_strict_cookie_on_http(admin_env):
    with _new_client() as client:
        resp = _login(client)
    assert resp.status_code == 200
    assert resp.json()["user"]["username"] == "admin"
    assert resp.json()["user"]["role"] == "admin"
    cookie = resp.headers.get("set-cookie", "")
    lowered = cookie.lower()
    assert "httponly" in lowered
    assert "samesite=strict" in lowered
    assert "path=/" in lowered
    assert "secure" not in lowered  # http 开发环境放宽 Secure


def test_login_sets_secure_cookie_on_https(admin_env):
    with _new_client(base_url="https://testserver") as client:
        resp = _login(client, origin="https://testserver")
    assert resp.status_code == 200
    assert "secure" in resp.headers.get("set-cookie", "").lower()


def test_login_response_has_no_store(admin_env):
    with _new_client() as client:
        resp = _login(client)
    assert resp.headers.get("cache-control") == "no-store"


def test_get_session_with_cookie_returns_admin_capabilities(admin_env):
    _configure_models(admin_env, text=True)
    with _new_client() as client:
        _login(client)
        resp = client.get("/api/v1/auth/session")
    body = resp.json()
    assert body["user"]["role"] == "admin"
    assert body["ai"] == {"text": True, "vision": False, "image": False}


# ---------------------------------------------------------------------------
# 登录失败与限流
# ---------------------------------------------------------------------------
def test_wrong_password_returns_invalid_credentials(admin_env):
    with _new_client() as client:
        resp = _login(client, password="wrong")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_unknown_user_uses_same_invalid_credentials(admin_env):
    with _new_client() as client:
        resp = _login(client, username="nobody", password="x")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_login_rate_limit_returns_429(admin_env):
    admin_env.setenv("SAILCOMPASS_LOGIN_MAX_ATTEMPTS", "3")
    with _new_client() as client:
        codes = [_login(client, password="bad").status_code for _ in range(4)]
    assert codes[:3] == [401, 401, 401]
    assert codes[3] == 429


# ---------------------------------------------------------------------------
# 注销 / 过期 / 轮换 / 存哈希
# ---------------------------------------------------------------------------
def test_logout_204_then_get_returns_visitor(admin_env):
    with _new_client() as client:
        _login(client)
        resp = client.delete("/api/v1/auth/session", headers={"Origin": ORIGIN})
        assert resp.status_code == 204
        after = client.get("/api/v1/auth/session").json()
    assert after["user"] is None


def test_logout_is_idempotent_without_cookie(admin_env):
    with _new_client() as client:
        resp = client.delete("/api/v1/auth/session", headers={"Origin": ORIGIN})
    assert resp.status_code == 204


def test_login_rotates_and_revokes_old_session(admin_env):
    with _new_client() as client:
        _login(client)
        old_token = client.cookies.get(auth.SESSION_COOKIE_NAME)
        assert old_token
        _login(client)  # 再次登录应撤销旧会话并换新 token

    fresh = _new_client()
    resp = fresh.get(
        "/api/v1/auth/session",
        headers={"Cookie": f"{auth.SESSION_COOKIE_NAME}={old_token}"},
    )
    assert resp.json()["user"] is None


def test_expired_session_treated_as_visitor(admin_env):
    admin = auth.ensure_admin_seeded()
    token = "expired-token-value"
    get_repository().create_session(
        token_hash=auth.hash_token(token),
        user_id=admin["id"],
        created_at=time.time() - 100,
        expires_at=time.time() - 1,
    )
    with _new_client() as client:
        resp = client.get(
            "/api/v1/auth/session",
            headers={"Cookie": f"{auth.SESSION_COOKIE_NAME}={token}"},
        )
    assert resp.json()["user"] is None


def test_session_stored_as_hash_not_plaintext(admin_env):
    with _new_client() as client:
        _login(client)
        token = client.cookies.get(auth.SESSION_COOKIE_NAME)
    sessions = get_repository()._auth_sessions
    assert token not in sessions
    assert auth.hash_token(token) in sessions


# ---------------------------------------------------------------------------
# 提权防护：请求头不得提权
# ---------------------------------------------------------------------------
def test_visitor_ignores_force_mode_and_llm_headers(admin_env):
    _configure_models(admin_env, text=True)
    with _new_client() as client:
        resp = client.get("/api/v1/health", headers=EVIL_HEADERS)
    body = resp.json()
    assert body["mode"]["demo"] is True
    assert body["models"]["text"]["provider"] == "server.example"


def test_normal_user_ignores_force_mode_and_llm_headers(admin_env):
    """M30 行为变更：普通账号也能用平台 AI（不再强制演示）。

    仍保留的安全约束：请求头里的 EVIL_HEADERS（伪造模型配置）不被采纳，
    实际使用的是服务端配置的 provider。
    """
    _configure_models(admin_env, text=True)
    auth.create_user("alice", "pw123", role="user")
    with _new_client() as client:
        login = _login(client, username="alice", password="pw123")
        assert login.json()["user"]["role"] == "user"
        # 普通账号也能用平台已配置的能力（M30 变更）
        assert login.json()["ai"] == {"text": True, "vision": False, "image": False}
        resp = client.get("/api/v1/health", headers=EVIL_HEADERS)
    body = resp.json()
    assert body["mode"]["demo"] is False
    # 安全：仍忽略请求头伪造的 provider
    assert body["models"]["text"]["provider"] == "server.example"


def test_admin_uses_server_config_not_request_headers(admin_env):
    _configure_models(admin_env, text=True)
    with _new_client() as client:
        _login(client)
        resp = client.get("/api/v1/health", headers=EVIL_HEADERS)
    body = resp.json()
    assert body["mode"]["demo"] is False
    assert body["models"]["text"]["provider"] == "server.example"


# ---------------------------------------------------------------------------
# 管理员能力三态
# ---------------------------------------------------------------------------
def test_admin_capabilities_all_false_when_unconfigured(admin_env):
    _configure_models(admin_env)
    with _new_client() as client:
        login = _login(client)
    assert login.json()["ai"] == {"text": False, "vision": False, "image": False}


def test_admin_capabilities_text_only(admin_env):
    _configure_models(admin_env, text=True)
    with _new_client() as client:
        login = _login(client)
    assert login.json()["ai"] == {"text": True, "vision": False, "image": False}


def test_admin_capabilities_all_three(admin_env):
    _configure_models(admin_env, text=True, vision=True, image=True)
    with _new_client() as client:
        login = _login(client)
    assert login.json()["ai"] == {"text": True, "vision": True, "image": True}


# ---------------------------------------------------------------------------
# 同源校验
# ---------------------------------------------------------------------------
def test_login_missing_origin_forbidden(admin_env):
    with _new_client() as client:
        resp = client.post("/api/v1/auth/session", json={"username": "admin", "password": "secret"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_login_untrusted_origin_forbidden(admin_env):
    with _new_client() as client:
        resp = _login(client, origin="http://evil.example")
    assert resp.status_code == 403


def test_cookie_write_request_requires_trusted_origin(admin_env):
    _configure_models(admin_env, text=True)
    with _new_client() as client:
        _login(client)
        blocked = client.post("/api/v1/tasks", json={"product": "x"})
        allowed = client.post("/api/v1/tasks", json={"product": "x"}, headers={"Origin": ORIGIN})
    assert blocked.status_code == 403
    assert allowed.status_code == 200


# ---------------------------------------------------------------------------
# 旧 X-App-Key 机器调用兼容
# ---------------------------------------------------------------------------
def test_machine_appkey_keeps_legacy_llm_headers(admin_env):
    admin_env.setenv("SECURITY_APP_KEY", "machine-key")
    _configure_models(admin_env, text=True)
    headers = dict(EVIL_HEADERS)
    headers["X-App-Key"] = "machine-key"
    with _new_client() as client:
        resp = client.get("/api/v1/health", headers=headers)
        created = client.post("/api/v1/tasks", json={"product": "x"}, headers={"X-App-Key": "machine-key"})
    assert resp.json()["models"]["text"]["provider"] == "evil.example"
    assert created.status_code == 200


# ---------------------------------------------------------------------------
# 模型连通测试门控
# ---------------------------------------------------------------------------
def test_settings_test_forbidden_for_visitor(admin_env):
    _configure_models(admin_env, text=True)
    with _new_client() as client:
        resp = client.post("/api/v1/settings/test", json={"base_url": "https://x/v1", "api_key": "k", "model": "m"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_settings_test_admin_uses_server_config(admin_env, monkeypatch):
    _configure_models(admin_env, text=True)
    captured = {}

    def fake_test(base_url, api_key, model):
        captured.update(base_url=base_url, api_key=api_key, model=model)
        return {"ok": True, "latency_ms": 7}

    monkeypatch.setattr(llm_config, "test_llm_config", fake_test)
    with _new_client() as client:
        _login(client)
        resp = client.post(
            "/api/v1/settings/test",
            json={"base_url": "https://evil.example/v1", "api_key": "attacker", "model": "evil"},
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 200
    assert captured["base_url"] == "https://server.example/v1"
    assert captured["api_key"] == "sk-server"
    assert captured["model"] == "srv-model"


# ---------------------------------------------------------------------------
# 初始化幂等
# ---------------------------------------------------------------------------
def test_admin_seeding_is_idempotent(admin_env):
    first = auth.ensure_admin_seeded()
    second = auth.ensure_admin_seeded()
    assert first["id"] == second["id"]
    assert len(get_repository()._users) == 1