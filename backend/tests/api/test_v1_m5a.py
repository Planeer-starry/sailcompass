"""M5a: 5 个 /api/v1 端点（translate / images generate+list / settings test+get）契约测试。"""
from __future__ import annotations

from app.settings import get_settings

LEGACY_ERROR = "请先粘贴要翻译的原文"


def _translate(client, **overrides):
    payload = {
        "text": "316 不锈钢保温杯，容量 500ml，保温 12 小时。",
        "doc_type": "商品上架文案",
        "languages": ["English"],
        "terms": "",
    }
    payload.update(overrides)
    return client.post("/api/v1/translate", json=payload)


def _generate(client, **overrides):
    payload = {
        "product": "316 不锈钢保温杯",
        "scene": "outdoor",
        "description": "户外露营场景，自然光",
        "image_kind": "scene",
        "reference_image": "",
        "count": 1,
    }
    payload.update(overrides)
    return client.post("/api/v1/images/generate", json=payload)


# ---------- POST /api/v1/translate ----------

def test_v1_translate_demo_three_languages(client):
    resp = _translate(client, languages=["English", "Deutsch", "日本語"])
    assert resp.status_code == 200, resp.text

    body = resp.json()
    assert set(body) == {"translation", "demo"}
    assert body["demo"] is True
    assert "English" in body["translation"]
    assert "Deutsch" in body["translation"]
    assert "日本語" in body["translation"]


def test_v1_translate_validation_errors(client):
    cases = [
        ({"text": "  "}, LEGACY_ERROR),
        ({"text": "长" * 12001}, "原文太长了，请控制在 12000 字以内"),
        ({"languages": []}, "请选择至少 1 种目标语言"),
        ({"languages": ["  "]}, "请选择至少 1 种目标语言"),
    ]
    for overrides, message in cases:
        resp = _translate(client, **overrides)
        assert resp.status_code == 400, resp.text
        error = resp.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert error["message"] == message


# ---------- POST /api/v1/images/generate + GET /api/v1/images ----------

def test_v1_generate_images_persist_and_list(client):
    resp = _generate(client, count=2)
    assert resp.status_code == 200, resp.text

    body = resp.json()
    assert body["demo"] is True
    assert len(body["images"]) == 2
    # M33：响应条目 {"id", "url"}，url 为应用同源内容地址（filename 与资产格式一致）
    for item in body["images"]:
        assert set(item) == {"id", "url"}
        assert item["url"] == f"/api/v1/images/{item['id']}/content/original.png"


    listed = client.get("/api/v1/images?limit=10")
    assert listed.status_code == 200, listed.text
    images = listed.json()["images"]
    # 倒序：图集 url 与生成响应 url 一致（同源，不随供应商签名过期）
    assert [item["url"] for item in images] == [item["url"] for item in reversed(body["images"])]
    for item in images:
        assert set(item) == {"id", "kind", "scene", "url", "demo", "created_at"}
        assert item["id"]
        assert item["kind"] == "scene"
        assert item["scene"] == "outdoor"
        assert item["demo"] is True
        assert isinstance(item["created_at"], float)


def test_v1_list_images_empty(client):
    resp = client.get("/api/v1/images")
    assert resp.status_code == 200
    assert resp.json() == {"images": []}


def test_v1_list_images_limit_clamped(client):
    _generate(client, count=2)
    assert len(client.get("/api/v1/images?limit=0").json()["images"]) == 1
    assert len(client.get("/api/v1/images?limit=999").json()["images"]) == 2


def test_v1_generate_count_clamped(client):
    assert len(_generate(client, count=99).json()["images"]) == 6
    assert len(_generate(client, count=0).json()["images"]) == 1


def test_v1_generate_validation_errors(client):
    cases = [
        ({"scene": "moon"}, "非法场景：moon"),
        ({"image_kind": "banner"}, "非法图片类型：banner"),
        ({"product": "  "}, "请先填写产品名称"),
    ]
    for overrides, message in cases:
        resp = _generate(client, **overrides)
        assert resp.status_code == 400, resp.text
        error = resp.json()["error"]
        assert error["code"] == "VALIDATION_ERROR"
        assert error["message"] == message

    # 非法请求不应产生任何 image_asset 记录
    assert client.get("/api/v1/images").json()["images"] == []


# ---------- POST /api/v1/settings/test ----------

def test_v1_settings_test_success(client, monkeypatch):
    monkeypatch.setattr(
        "app.api.v1.settings_v1.llm_config.test_llm_config",
        lambda base_url, api_key, model: {"ok": True, "latency_ms": 42},
    )
    resp = client.post(
        "/api/v1/settings/test",
        json={"base_url": "https://gw.example.com/v1", "api_key": "sk-live-1234567890abcdef", "model": "gpt-4o-mini"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"ok": True, "latency_ms": 42}


def test_v1_settings_test_error_masks_api_key(client, monkeypatch):
    api_key = "sk-live-test-key-should-not-leak"

    def fake_test(base_url, key, model):
        return {"ok": False, "error": f"AuthenticationError: Incorrect API key provided: {key}"}

    monkeypatch.setattr("app.api.v1.settings_v1.llm_config.test_llm_config", fake_test)
    resp = client.post(
        "/api/v1/settings/test",
        json={"base_url": "https://gw.example.com/v1", "api_key": api_key, "model": "gpt-4o-mini"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is False
    assert api_key not in resp.text
    assert api_key not in body["error"]
    assert "AuthenticationError" in body["error"]


def test_v1_settings_test_missing_fields(client):
    resp = client.post("/api/v1/settings/test", json={})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is False
    assert "base_url" in body["error"]


# ---------- GET /api/v1/settings ----------

def test_v1_settings_only_exposes_host(client, monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "https://gw.example.com/openai/v1")
    monkeypatch.setenv("API_KEY", "sk-env-secret-should-not-leak")
    monkeypatch.setenv("MODEL", "gpt-4o-mini")
    monkeypatch.setenv("SECURITY_ALLOW_BROWSER_LLM_CONFIG", "0")
    get_settings.cache_clear()
    try:
        resp = client.get("/api/v1/settings")
    finally:
        get_settings.cache_clear()
    assert resp.status_code == 200, resp.text

    body = resp.json()
    assert body["managed"] is True
    text = body["providers"]["text"]
    assert text["base_url_host"] == "gw.example.com"
    assert text["model"] == "gpt-4o-mini"
    assert text["configured"] is True

    assert "sk-env-secret-should-not-leak" not in resp.text
    assert "https://" not in resp.text
    assert "/openai/v1" not in resp.text


def test_v1_settings_managed_false_when_browser_config_allowed(client, monkeypatch):
    monkeypatch.setenv("SECURITY_ALLOW_BROWSER_LLM_CONFIG", "1")
    get_settings.cache_clear()
    try:
        body = client.get("/api/v1/settings").json()
    finally:
        get_settings.cache_clear()

    assert body["managed"] is False
    assert set(body["providers"]) == {"text", "vision", "image"}
    for provider in body["providers"].values():
        assert set(provider) == {"base_url_host", "model", "configured"}
        assert isinstance(provider["configured"], bool)
        assert "/" not in provider["base_url_host"]


# ---------- 旧 /api/* 形状不变 ----------

def test_legacy_translate_and_generate_image_unchanged(client):
    legacy_translate = client.post(
        "/api/translate", json={"text": "316 不锈钢保温杯 500ml", "languages": ["English"]}
    )
    assert legacy_translate.status_code == 200, legacy_translate.text
    assert set(legacy_translate.json()) == {"translation", "demo"}
    assert isinstance(legacy_translate.json()["translation"], str)

    legacy_error = client.post("/api/translate", json={"text": "  "})
    assert legacy_error.status_code == 400
    assert legacy_error.json() == {"error": LEGACY_ERROR}

    legacy_image = client.post(
        "/api/generate-image",
        json={"product": "316 不锈钢保温杯", "scene": "outdoor", "image_kind": "scene"},
    )
    assert legacy_image.status_code == 200, legacy_image.text
    assert set(legacy_image.json()) == {"images", "demo"}
    assert len(legacy_image.json()["images"]) == 1