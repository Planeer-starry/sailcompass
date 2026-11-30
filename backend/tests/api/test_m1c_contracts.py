"""M1c 契约：/api/v1/health、/api/v1/catalog、旧 /api/health 兼容、错误模型与 X-Request-ID。"""
from __future__ import annotations

from app.domain.catalog import CATEGORIES, LANGUAGES, MARKET_DEFAULT_LANGUAGE, MARKETS, PLATFORMS


def _first_order_groups(items) -> list[str]:
    """枚举分组按首次出现顺序。"""
    seen: list[str] = []
    for item in items:
        if item.group not in seen:
            seen.append(item.group)
    return seen


def _grouped_codes(items) -> list[dict]:
    groups: list[str] = _first_order_groups(items)
    return [
        {"group": group, "items": [item.code for item in items if item.group == group]}
        for group in groups
    ]


# ---------- /api/v1/health ----------

def test_v1_health_shape(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200

    body = resp.json()
    assert body["ok"] is True
    assert isinstance(body["version"], str) and body["version"]
    assert "build" in body
    assert isinstance(body["git_sha"], str)
    assert set(body["mode"]) == {"demo", "source"}
    assert body["mode"]["demo"] is True
    assert body["mode"]["source"] == "forced"

    models = body["models"]
    assert set(models) == {"text", "vision", "image"}
    for key in ("text", "vision", "image"):
        assert set(models[key]) == {"configured", "model", "provider"}
        assert isinstance(models[key]["configured"], bool)


def test_v1_health_build_reflects_app_state(client):
    from app.main import app

    original = app.state.build_id
    try:
        app.state.build_id = "test-build-id"
        assert client.get("/api/v1/health").json()["build"] == "test-build-id"
    finally:
        app.state.build_id = original


# ---------- /api/v1/catalog ----------

def test_v1_catalog_counts_and_values(client):
    resp = client.get("/api/v1/catalog")
    assert resp.status_code == 200

    body = resp.json()
    assert body["version"]
    assert body["categories"] == [c.code for c in CATEGORIES]
    assert len(body["categories"]) == 21
    assert body["languages"] == [{"value": lang.code, "zh": lang.zh} for lang in LANGUAGES]
    assert len(body["languages"]) == 32
    assert body["defaults"] == MARKET_DEFAULT_LANGUAGE


def test_v1_catalog_grouping(client):
    body = client.get("/api/v1/catalog").json()

    assert body["platforms"] == _grouped_codes(PLATFORMS)
    assert sum(len(group["items"]) for group in body["platforms"]) == 13
    assert body["markets"] == _grouped_codes(MARKETS)
    assert sum(len(group["items"]) for group in body["markets"]) == 40


# ---------- 旧 /api/health 形状回归 ----------

LEGACY_HEALTH_KEYS = {
    "ok",
    "vision_configured",
    "image_configured",
    "text_configured",
    "demo_mode",
    "mode_source",
    "text_model",
    "vision_model",
    "image_model",
}


def test_legacy_health_shape_unchanged(client):
    body = client.get("/api/health").json()

    assert set(body) == LEGACY_HEALTH_KEYS
    assert body["ok"] is True
    assert body["demo_mode"] is True
    assert body["mode_source"] == "forced"


# ---------- X-Request-ID ----------

def test_request_id_generated(client):
    resp = client.get("/api/v1/health")
    assert resp.headers.get("X-Request-ID")


def test_request_id_passthrough(client):
    resp = client.get("/api/health", headers={"X-Request-ID": "req-abc-123"})
    assert resp.headers["X-Request-ID"] == "req-abc-123"


# ---------- 错误模型：/api/v1 vs 旧 /api ----------

def test_v1_unknown_path_uses_error_model(client):
    resp = client.get("/api/v1/not-found")
    assert resp.status_code == 404
    assert resp.json() == {
        "error": {"code": "HTTP_404", "message": "Not Found", "details": {}}
    }


def test_legacy_unknown_path_keeps_detail_shape(client):
    resp = client.get("/api/not-found")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "Not Found"}


def test_legacy_validation_shape_unchanged(client):
    resp = client.post("/api/generate", json={})
    assert resp.status_code == 422
    assert "detail" in resp.json()
    assert "error" not in resp.json()