"""M38 市场风格（market_style）API 级与单元级测试。

覆盖：翻译/生图两端点的 market_style 校验（缺 market / 未知市场 / 跨端点错用
→ 422 VALIDATION_ERROR + details.field）、旧请求（省略新字段）行为不变、
demo 演示结果省略 localization、真实模式风格注入提示词并回传 localization、
同一请求所有图共享同一风格（部分失败重试不混淆）、风格不改变商品本体
（参考图约束与商品本体声明保留）、链接填表三字段映射。

mock 边界：只 patch translate_text / generate_scene_image / extract_product /
safe_fetch_page（模型与外网），提示词构造、校验、localization 判定全部走真实实现。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents import image_gen
from app.agents.market_copy import build_translation_brief
from app.api.v1 import translate_v1
from app.domain.market_styles import COPY_STYLES, IMAGE_STYLES, validate_market_style
from app.main import app


ORIGIN = "http://testserver"


# ---------------------------------------------------------------------------
# 夹具与帮助函数
# ---------------------------------------------------------------------------
@pytest.fixture
def env(monkeypatch):
    """账号系统启用：admin 可进非 demo 分支（user / visitor 一律强制演示）。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


@pytest.fixture
def text_env(env):
    """文本模型三件套：admin 的 translate 进非 demo 分支。"""
    env.setenv("API_BASE_URL", "https://api.example.com")
    env.setenv("API_KEY", "k-text")
    env.setenv("MODEL", "text-model")
    return env


@pytest.fixture
def image_env(env):
    """生图三件套：admin 的 generate 进非 demo 分支。"""
    env.setenv("IMAGE_BASE_URL", "https://image.example.com")
    env.setenv("IMAGE_API_KEY", "k-image")
    env.setenv("IMAGE_MODEL", "seedream-pro")
    return env


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login_admin() -> TestClient:
    client = _client()
    resp = client.post(
        "/api/v1/auth/session",
        json={"username": "admin", "password": "secret"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 200, resp.text
    return client


def _translate(client, **overrides):
    headers = {"Origin": ORIGIN} if overrides.pop("_real", False) else None
    payload = {
        "text": "316 不锈钢保温杯，容量 500ml，保温 12 小时。",
        "doc_type": "商品上架文案",
        "languages": ["English"],
        "terms": "",
    }
    payload.update(overrides)
    return client.post("/api/v1/translate", json=payload, headers=headers)


def _generate(client, **overrides):
    headers = {"Origin": ORIGIN} if overrides.pop("_real", False) else None
    payload = {
        "product": "316 不锈钢保温杯",
        "scene": "outdoor",
        "description": "户外露营场景，自然光",
        "image_kind": "scene",
        "count": 1,
    }
    payload.update(overrides)
    return client.post("/api/v1/images/generate", json=payload, headers=headers)


def _install_translate_spy(monkeypatch, prompt_capture: list):
    """替换 translate_text：捕获 system/user 提示词，返回固定双语译文。"""

    def fake(text, doc_type, languages, terms="", market="", platform="", market_style="", cfg=None):
        prompt_capture.append({"market_style": market_style, "market": market})
        return "## English\n\nLocalized copy.\n\n### 中文对照\n\n中文对照。"

    monkeypatch.setattr(translate_v1, "translate_text", fake)


def _install_generate_spy(monkeypatch, results: list) -> list:
    """替换 image_gen.generate_scene_image：按序吐 results（末项复用），记录每次实参。"""
    calls = []
    queue = list(results)

    def fake(product, scene, description, kind, reference_image, cfg=None, market_style=""):
        calls.append({"market_style": market_style, "kind": kind, "reference_image": reference_image})
        if len(queue) > 1:
            return queue.pop(0)
        return queue[0]

    monkeypatch.setattr(image_gen, "generate_scene_image", fake)
    return calls


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"m38-image-payload" * 4
PNG_DATA_URL = "data:image/png;base64," + __import__("base64").b64encode(PNG_BYTES).decode("ascii")


# ---------------------------------------------------------------------------
# 翻译：校验（422 + details.field）
# ---------------------------------------------------------------------------
def test_translate_style_without_market_422(client):
    resp = _translate(client, market_style="usage")
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "market"


def test_translate_style_unknown_market_422(client):
    resp = _translate(client, market="火星", market_style="usage")
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "market"
    assert "火星" in error["message"]


def test_translate_rejects_image_style_422(client):
    """跨端点错用：翻译传图片风格 studio → 422 field=market_style。"""
    resp = _translate(client, market="日本", market_style="studio")
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "market_style"


def test_translate_style_rejects_alias_market_422(client):
    """market 必须在 GET /api/v1/catalog 目录内：别名 jp 不在目录 → 422。"""
    resp = _translate(client, market="jp", market_style="usage")
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["details"]["field"] == "market"


def test_translate_demo_invalid_style_still_422(client):
    """校验先于演示分支：演示模式下无效组合同样 422。"""
    resp = _translate(client, market_style="usage")
    assert resp.status_code == 422, resp.text


# ---------------------------------------------------------------------------
# 翻译：localization 判定与旧请求兼容
# ---------------------------------------------------------------------------
def test_translate_old_request_demo_shape_unchanged(client):
    """旧请求（省略新字段）走现有逻辑：demo 响应形状不变，无 localization。"""
    resp = _translate(client)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"translation", "demo"}
    assert "localization" not in body


def test_translate_demo_with_style_omits_localization(client):
    """演示结果省略 localization（handoff：演示和通用降级结果不返回该字段）。"""
    resp = _translate(client, market="日本", market_style="usage")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert "localization" not in body


def test_translate_market_without_style_unchanged(client):
    """有 market 无 style（旧语义）：宽松市场处理保留，无 localization。"""
    resp = _translate(client, market="火星站")
    assert resp.status_code == 200, resp.text
    assert "localization" not in resp.json()


def test_translate_real_injects_style_and_returns_localization(text_env, monkeypatch):
    """真实模式 + 上架文案：风格注入提示词，响应附加 localization。"""
    prompts = []
    _install_translate_spy(monkeypatch, prompts)
    admin = _login_admin()
    resp = _translate(admin, market="日本", market_style="usage", _real=True)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["localization"] == {"market": "日本", "market_style": "usage"}
    assert prompts[0]["market_style"] == "usage"


def test_translate_real_old_request_no_localization(text_env, monkeypatch):
    """真实模式旧请求（无 style）：无 localization，translate_text 收到空风格。"""
    prompts = []
    _install_translate_spy(monkeypatch, prompts)
    admin = _login_admin()
    resp = _translate(admin, market="日本", _real=True)
    assert resp.status_code == 200, resp.text
    assert "localization" not in resp.json()
    assert prompts[0]["market_style"] == ""


def test_translate_non_listing_style_not_applied(text_env, monkeypatch):
    """非商品上架文案保留原有翻译流程：不注入风格、不返回 localization。"""
    prompts = []
    _install_translate_spy(monkeypatch, prompts)
    admin = _login_admin()
    resp = _translate(admin, doc_type="产品说明书", market="日本", market_style="usage", _real=True)
    assert resp.status_code == 200, resp.text
    assert "localization" not in resp.json()
    assert prompts[0]["market_style"] == "usage"  # 透传但不应用


def test_translate_benefit_vs_usage_prompts_differ(text_env, monkeypatch):
    """同一文案：美国 benefit 与 日本 usage 的提示词不同（风格行不同）。"""
    captured = []

    def fake(text, doc_type, languages, terms="", market="", platform="", market_style="", cfg=None):
        captured.append(build_translation_brief(doc_type, market, platform, languages, market_style))
        return "## English\n\nCopy.\n\n### 中文对照\n\n中文。"

    monkeypatch.setattr(translate_v1, "translate_text", fake)
    admin = _login_admin()
    us = _translate(admin, market="美国", market_style="benefit", _real=True)
    jp = _translate(admin, market="日本", market_style="usage", _real=True)
    assert us.status_code == jp.status_code == 200
    assert captured[0] != captured[1]
    assert "market_style=benefit" in captured[0]
    assert "market_style=usage" in captured[1]
    # 既有市场约束仍在（红线：只加风格段，不改核心约束）
    assert "卖点顺序" in captured[0] and "卖点顺序" in captured[1]
    assert "美式拼写" in captured[0] and "通勤・通学" in captured[1]


# ---------------------------------------------------------------------------
# 生图：校验（422 + details.field）
# ---------------------------------------------------------------------------
def test_image_style_without_market_422(client):
    resp = _generate(client, market_style="soft")
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "market"


def test_image_style_unknown_market_422(client):
    resp = _generate(client, market="火星", market_style="soft")
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["details"]["field"] == "market"


def test_image_rejects_copy_style_422(client):
    """跨端点错用：生图传文案风格 benefit → 422 field=market_style。"""
    resp = _generate(client, market="美国", market_style="benefit")
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["details"]["field"] == "market_style"


def test_image_demo_with_style_omits_localization(client):
    """演示结果省略 localization：响应保持 {images, demo} 形状。"""
    resp = _generate(client, market="日本", market_style="soft")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert set(body) == {"images", "demo"}


def test_image_old_request_demo_shape_unchanged(client):
    resp = _generate(client)
    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == {"images", "demo"}


# ---------------------------------------------------------------------------
# 生图：真实模式风格接线与 localization
# ---------------------------------------------------------------------------
def test_image_real_style_wiring_and_localization(image_env, monkeypatch):
    """真实模式：market_style 传到 generate_scene_image，响应附加 localization。"""
    calls = _install_generate_spy(monkeypatch, [{"image_b64": PNG_DATA_URL}])
    admin = _login_admin()
    resp = _generate(admin, market="日本", market_style="soft", _real=True)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["localization"] == {"market": "日本", "market_style": "soft"}
    assert calls[0]["market_style"] == "soft"


def test_image_real_old_request_no_localization(image_env, monkeypatch):
    calls = _install_generate_spy(monkeypatch, [{"image_b64": PNG_DATA_URL}])
    admin = _login_admin()
    resp = _generate(admin, _real=True)
    assert resp.status_code == 200, resp.text
    assert "localization" not in resp.json()
    assert calls[0]["market_style"] == ""


def test_image_real_all_images_share_same_style(image_env, monkeypatch):
    """count=3 首图失败：全部调用（含重试图）共享同一 market/style。"""
    calls = _install_generate_spy(
        monkeypatch,
        [{"error": "生图失败：boom"}, {"image_b64": PNG_DATA_URL}, {"image_b64": PNG_DATA_URL}],
    )
    admin = _login_admin()
    resp = _generate(admin, market="日本", market_style="soft", count=3, _real=True)
    assert resp.status_code == 200, resp.text
    assert len(calls) == 3
    assert all(call["market_style"] == "soft" for call in calls)


def test_image_real_partial_failure_still_localization(image_env, monkeypatch):
    """部分失败（首图 error dict 丢弃）：实际使用了风格指令，localization 仍返回。"""
    _install_generate_spy(
        monkeypatch,
        [{"error": "生图失败：boom"}, {"image_b64": PNG_DATA_URL}],
    )
    admin = _login_admin()
    resp = _generate(admin, market="日本", market_style="soft", count=2, _real=True)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["images"]) == 1
    assert body["localization"] == {"market": "日本", "market_style": "soft"}


def test_image_real_style_with_reference_keeps_reference(image_env, monkeypatch):
    """带参考图 + 风格：参考图优先传递（商品本体不由风格改变）。"""
    calls = _install_generate_spy(monkeypatch, [{"image_b64": PNG_DATA_URL}])
    admin = _login_admin()
    resp = _generate(admin, market="美国", market_style="studio", reference_image=PNG_DATA_URL, _real=True)
    assert resp.status_code == 200, resp.text
    assert calls[0]["reference_image"] == PNG_DATA_URL
    assert calls[0]["market_style"] == "studio"


# ---------------------------------------------------------------------------
# 提示词构造：风格段位置 / 内容 / 商品本体保护（单元级）
# ---------------------------------------------------------------------------
def test_build_prompt_zero_style_unchanged():
    """无 market_style：提示词不含风格段（与既有六段结构逐字符兼容）。"""
    # 零锚定命中商品名（参照 test_subject_lock 先例），商品句紧随模板 role 之后
    prompt = image_gen._build_prompt("魔法收纳盒", "home", "神奇内胆", "scene")
    assert "市场风格" not in prompt
    assert prompt.startswith("一张电商产品场景图：魔法收纳盒")


def test_build_prompt_studio_vs_soft_differ():
    """同一商品 studio vs soft：构图/布光方向不同。"""
    studio = image_gen._build_prompt("不锈钢保温杯", "home", "", "scene", market_style="studio")
    soft = image_gen._build_prompt("不锈钢保温杯", "home", "", "scene", market_style="soft")
    assert studio != soft
    assert "市场风格（studio）" in studio and "明亮背景与利落构图" in studio
    assert "市场风格（soft）" in soft and "柔和扩散光" in soft
    assert "明亮背景与利落构图" not in soft
    assert "柔和扩散光" not in studio


def test_build_prompt_style_position_after_scene_before_quality():
    """风格段位于场景词之后、质量句之前（既有约束优先）。"""
    prompt = image_gen._build_prompt("无线耳机", "home", "", "scene", market_style="studio")
    assert prompt.index("市场风格") > prompt.index("温馨家居场景")
    assert prompt.index("市场风格") < prompt.index("画面干净")


def test_build_prompt_style_keeps_product_integrity():
    """风格段带商品本体声明；参考图约束保留且不被风格破坏。"""
    prompt = image_gen._build_prompt(
        "无线耳机", "home", "", "scene", reference_image=PNG_DATA_URL, market_style="studio",
    )
    assert "商品本体、颜色、材质与配件保持一致" in prompt
    assert "Preserve 保留商品外形、颜色、材质、纹理、logo 位置与朝向" in prompt
    assert prompt.index("Preserve 保留商品外形") > prompt.index("市场风格")


def test_build_prompt_style_all_four_values():
    for style in IMAGE_STYLES:
        prompt = image_gen._build_prompt("无线耳机", "home", "", "scene", market_style=style)
        assert f"市场风格（{style}）" in prompt


# ---------------------------------------------------------------------------
# 文案 brief 与域校验（单元级）
# ---------------------------------------------------------------------------
def test_copy_brief_style_line_and_existing_constraints():
    brief = build_translation_brief("商品上架文案", "日本", "Amazon", ["English"], "usage")
    assert "market_style=usage" in brief
    assert "按准备、使用和维护的实际顺序说明操作步骤" in brief
    # 既有约束保留
    assert "卖点顺序" in brief
    assert "商品上架文案本地化规则" in brief


def test_copy_brief_non_listing_ignores_style():
    assert build_translation_brief("产品说明书", "日本", "Amazon", ["English"], "usage") == ""


def test_validate_market_style_field_matrix():
    cases = [
        ("日本", "usage", COPY_STYLES, None),
        ("", "usage", COPY_STYLES, "market"),
        ("火星", "usage", COPY_STYLES, "market"),
        ("日本", "studio", COPY_STYLES, "market_style"),
        ("美国", "soft", IMAGE_STYLES, None),
        ("", "studio", IMAGE_STYLES, "market"),
        ("日本", "benefit", IMAGE_STYLES, "market_style"),
    ]
    for market, style, allowed, expected in cases:
        problem = validate_market_style(market, style, allowed)
        if expected is None:
            assert problem is None, (market, style)
        else:
            assert problem is not None and problem[0] == expected, (market, style, problem)


# ---------------------------------------------------------------------------
# 链接填表：三字段映射（复用现有 POST /api/v1/competitors/import）
# ---------------------------------------------------------------------------
def test_link_import_demo_returns_three_fields(client):
    """链接填表演示数据返回 product.name / specs / selling_points 供前端勾选。"""
    resp = client.post("/api/v1/competitors/import", json={"url": "https://example.com/products/bottle"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    product = body["product"]
    for field in ("name", "specs", "selling_points"):
        assert field in product and product[field], field


def test_link_import_real_partial_fields_kept(text_env, monkeypatch):
    """真实模式：缺失字段返回 null，已识别字段原样保留（handoff：部分字段可预填）。"""

    from app.api.v1 import competitors as competitors_api

    monkeypatch.setattr(
        competitors_api, "safe_fetch_page",
        lambda url, allow_http=False: ("https://example.com/products/bottle", "<html>ok</html>"),
    )

    def fake_extract(html, url, cfg=None):
        return {
            "name": "示例保温杯 500ml",
            "quote": None,
            "specs": None,
            "selling_points": "单手开盖，防漏",
            "source_url": url,
        }

    monkeypatch.setattr(competitors_api, "extract_product", fake_extract)
    admin = _login_admin()
    resp = admin.post(
        "/api/v1/competitors/import",
        json={"url": "https://example.com/products/bottle"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is False
    product = body["product"]
    assert product["name"] == "示例保温杯 500ml"
    assert product["specs"] is None
    assert product["selling_points"] == "单手开盖，防漏"