"""M6a 安全加固：App-Key 401 / LLM 路径限流 429 / 上传魔数 400 / CORS 白名单。"""
from __future__ import annotations

import pytest

from app.security import (
    check_app_key,
    check_rate_limit,
    client_ip,
    is_llm_path,
    reset_rate_limits,
    resolve_cors_origins,
    sniff_image_kind,
)

PNG_HEAD = b"\x89PNG\r\n\x1a\n"
JPEG_HEAD = b"\xff\xd8\xff\xe0\x00\x10JFIF"


@pytest.fixture(autouse=True)
def _clean_security_state(monkeypatch):
    """每个用例清空限流计数与安全开关，避免用例间串扰（默认全部关闭）。"""
    reset_rate_limits()
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    monkeypatch.delenv("SECURITY_CORS_ORIGINS", raising=False)
    yield
    reset_rate_limits()


# ---------- App-Key ----------

def test_missing_app_key_rejects_write_with_401(client, monkeypatch):
    monkeypatch.setenv("SECURITY_APP_KEY", "test")

    resp = client.post("/api/v1/intent/parse", json={"text": "保温杯卖到美国"})

    assert resp.status_code == 401
    body = resp.json()
    assert body["error"]["code"] == "UNAUTHORIZED"
    assert body["error"]["message"] == "缺少或错误的 X-App-Key"


def test_app_key_enforced_for_legacy_write_with_legacy_shape(client, monkeypatch):
    monkeypatch.setenv("SECURITY_APP_KEY", "test")

    resp = client.post("/api/generate", json={"product": "保温杯"})
    assert resp.status_code == 401
    assert resp.json() == {"error": "缺少或错误的 X-App-Key"}


def test_correct_app_key_passes_and_reads_are_never_blocked(client, monkeypatch):
    monkeypatch.setenv("SECURITY_APP_KEY", "test")

    ok = client.post(
        "/api/v1/intent/parse",
        json={"text": "保温杯卖到美国"},
        headers={"X-App-Key": "test", "X-Force-Mode": "demo"},
    )
    assert ok.status_code == 200
    assert ok.json()["demo"] is True

    assert client.get("/api/v1/health").status_code == 200
    assert check_app_key("GET", "/api/v1/intent/parse", {"X-App-Key": "wrong"}) is None


# ---------- 限流 ----------

def test_eleventh_llm_request_is_rate_limited_429(client, monkeypatch):
    monkeypatch.setenv("SECURITY_RATE_LIMIT", "10/120")

    assert is_llm_path("/api/v1/intent/parse")
    assert is_llm_path("/api/v1/tasks/abc/chat")
    assert is_llm_path("/api/v1/tasks/abc/quality/recheck")
    assert not is_llm_path("/api/v1/health")

    for i in range(10):
        resp = client.post("/api/v1/intent/parse", json={"text": "保温杯卖到美国"})
        assert resp.status_code == 200, f"第 {i + 1} 次不应被限流"

    blocked = client.post("/api/v1/intent/parse", json={"text": "保温杯卖到美国"})
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "RATE_LIMITED"

    # 非 LLM 路径使用 other 档（120），不受 LLM 档影响
    assert client.get("/api/v1/health").status_code == 200


def test_rate_limit_disabled_when_env_empty(client):
    for _ in range(12):
        assert client.post("/api/v1/intent/parse", json={"text": "保温杯卖到美国"}).status_code == 200
    assert check_rate_limit("1.2.3.4", "/api/v1/ask") is None


def test_rate_limit_reset_clears_counters(monkeypatch):
    monkeypatch.setenv("SECURITY_RATE_LIMIT", "1/10")

    assert check_rate_limit("9.9.9.9", "/api/v1/ask") is None
    assert check_rate_limit("9.9.9.9", "/api/v1/ask")[0] == 429
    reset_rate_limits()
    assert check_rate_limit("9.9.9.9", "/api/v1/ask") is None


def test_client_ip_prefers_forwarded_header():
    class _Req:
        headers = {"X-Forwarded-For": "203.0.113.9, 10.0.0.1"}
        client = type("C", (), {"host": "10.0.0.1"})()

    assert client_ip(_Req()) == "203.0.113.9"


# ---------- 上传魔数 ----------

def test_forged_non_image_bytes_rejected_with_400(client):
    files = {"file": ("x.png", b"this-is-not-an-image", "image/png")}
    resp = client.post("/api/v1/images/analyze", files=files)

    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "只支持 JPG / PNG 图片"


def test_real_image_headers_are_accepted(client):
    assert sniff_image_kind(PNG_HEAD) == "png"
    assert sniff_image_kind(JPEG_HEAD) == "jpeg"
    assert sniff_image_kind(b"GIF89a") is None

    resp = client.post(
        "/api/v1/images/analyze",
        files={"file": ("x.png", PNG_HEAD, "image/png")},
    )
    assert resp.status_code == 200
    assert resp.json()["demo"] is True


# ---------- CORS 白名单 ----------

def test_cors_defaults_to_empty_and_parses_whitelist():
    assert resolve_cors_origins({}) == []
    assert resolve_cors_origins({"SECURITY_CORS_ORIGINS": ""}) == []
    assert resolve_cors_origins({"SECURITY_CORS_ORIGINS": "  "}) == []
    assert resolve_cors_origins(
        {"SECURITY_CORS_ORIGINS": "https://a.example.com, https://b.example.com ,"}
    ) == ["https://a.example.com", "https://b.example.com"]


def test_cors_never_falls_back_to_wildcard(monkeypatch):
    monkeypatch.setenv("SECURITY_CORS_ORIGINS", "")
    assert "*" not in resolve_cors_origins()