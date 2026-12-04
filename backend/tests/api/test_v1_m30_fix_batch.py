"""M30 修复批次：一句话填表真实模式 500 修复（A）、竞品报价提取修复（B）、商品中英对照（C）。

默认 client 走演示模式；真实模式用例用 REAL_LLM_HEADERS 切到请求级配置，
模型调用全部 monkeypatch，禁止真实外网。契约出自 docs/design/backend-ui-handoff.md
「一句话填表的真实模型解析修复 / 报价提取修复 / 商品中英对照」三节。
"""
from __future__ import annotations

import json
from pathlib import Path

from app.api.v1 import competitors as competitors_api
from app.api.v1 import translate_v1 as translate_v1_api
from app.agents import chat_agents
from app.domain import competitors as competitor_domain
from app.domain import intent as intent_domain

REAL_LLM_HEADERS = {
    "X-Force-Mode": "",
    "X-LLM-Base-Url": "https://llm.invalid/v1",
    "X-LLM-Key": "test-key",
    "X-LLM-Model": "test-model",
}

FAIL_NOTE = intent_domain.FAIL_NOTE

TRANSLATE_PROMPT = Path(__file__).resolve().parents[2] / "app" / "agents" / "prompts" / "translate.md"

BILINGUAL_MARKDOWN = "## English\n\nOnePlus wireless earbuds, 30-hour battery life.\n\n### 中文对照\n\n一加真无线蓝牙耳机，续航 30 小时。\n"


def _import(client, url: str):
    return client.post("/api/v1/competitors/import", json={"url": url}, headers=REAL_LLM_HEADERS)


def _ld_script(name: str, offers: object) -> str:
    payload = {"@context": "https://schema.org", "@type": "Product", "name": name, "offers": offers}
    return '<script type="application/ld+json">' + json.dumps(payload, ensure_ascii=False) + "</script>"


def _offer(price="15.99", currency="USD", **extra) -> dict:
    offer = {"@type": "Offer", "price": price, "priceCurrency": currency}
    offer.update(extra)
    return offer


def _translate_payload():
    return {
        "text": "商品名称：一加蓝牙耳机\n\n核心规格：续航 30 小时；蓝牙 5.3\n\n主要卖点：主动降噪",
        "doc_type": "商品资料",
        "languages": ["English"],
        "terms": "逐项保留商品名称、核心规格和主要卖点的结构。保留品牌、型号、数字和单位。",
    }


# ═══════════════ 任务 A：一句话填表真实模式修复（8 例） ═══════════════

def test_a1_intent_parse_real_mode_returns_model_fields(client, monkeypatch):
    model_json = json.dumps(
        {
            "intent": " generate ",
            "product": " 一加蓝牙耳机 ",
            "category": "3C电子",
            "platform": " Amazon ",
            "market": " 美国 ",
            "languages": ["English", "  ", 7],
            "selling_points": "  ",
            "params": "",
            "inferred": ["category", "platform", "market", "languages", "bogus"],
        },
        ensure_ascii=False,
    )
    monkeypatch.setattr(intent_domain, "call_llm", lambda prompt, text, temperature=0, cfg=None: model_json)

    resp = client.post("/api/v1/intent/parse", json={"text": "我要卖一加蓝牙耳机到美国亚马逊"}, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["intent"] == "generate"
    assert body["product"] == "一加蓝牙耳机"
    assert body["platform"] == "Amazon"
    assert body["market"] == "美国"
    assert body["languages"] == ["English"]
    assert body["inferred"] == ["category", "platform", "market", "languages"]
    assert "demo" not in body


def test_a2_intent_parse_real_mode_model_error_returns_fail_note(client, monkeypatch):
    def _boom(prompt, text, temperature=0, cfg=None):
        raise Exception("模型调用失败 boom sk-test-secret-key")

    monkeypatch.setattr(intent_domain, "call_llm", _boom)

    resp = client.post("/api/v1/intent/parse", json={"text": "我要卖一加蓝牙耳机到美国亚马逊"}, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["intent"] == "consult"
    assert body["note"] == FAIL_NOTE
    assert body["product"] == ""
    assert body["inferred"] == []
    assert "sk-test-secret-key" not in resp.text
    assert "boom" not in resp.text


def test_a3_intent_parse_real_mode_invalid_json_returns_fail_note(client, monkeypatch):
    monkeypatch.setattr(intent_domain, "call_llm", lambda prompt, text, temperature=0, cfg=None: "抱歉，无法解析为 JSON")

    resp = client.post("/api/v1/intent/parse", json={"text": "我要卖一加蓝牙耳机到美国亚马逊"}, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["intent"] == "consult"
    assert body["note"] == FAIL_NOTE
    assert body["languages"] == []
    assert body["inferred"] == []


def test_a4_clean_str_rejects_non_string_fields():
    data = intent_domain._normalize(
        {"intent": True, "product": 123, "category": ["x"], "platform": {"k": 1}, "languages": [1, "English", "  "]}
    )

    assert data["intent"] == "consult"
    assert data["product"] == ""
    assert data["category"] == ""
    assert data["platform"] == ""
    assert data["languages"] == ["English"]


def test_a5_clean_str_strips_surrounding_whitespace():
    data = intent_domain._normalize(
        {
            "intent": " generate ",
            "product": " 一加蓝牙耳机 ",
            "category": " 3C电子 ",
            "platform": " Amazon ",
            "market": " 美国 ",
            "selling_points": " 保温，防漏 ",
            "note": " ok ",
        }
    )

    assert data["intent"] == "generate"
    assert data["product"] == "一加蓝牙耳机"
    assert data["category"] == "3C电子"
    assert data["platform"] == "Amazon"
    assert data["market"] == "美国"
    assert data["selling_points"] == "保温,防漏"
    assert data["note"] == "ok"


def test_a6_inferred_keeps_only_valued_known_fields():
    data = intent_domain._normalize(
        {
            "category": "3C电子",
            "platform": "",
            "market": "美国",
            "languages": ["English"],
            "inferred": ["category", "platform", "market", "languages", "product", "bogus", "category"],
        }
    )

    assert data["inferred"] == ["category", "market", "languages"]


def test_a7_intent_parse_demo_mode_unchanged(client):
    resp = client.post("/api/v1/intent/parse", json={"text": "帮我把一款保温杯卖到美国亚马逊"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert body["intent"] == "generate"
    assert body["product"] == "保温杯"
    assert body["platform"] == "Amazon"
    assert body["market"] == "美国"


def test_a8_intent_parse_over_200_chars_rejected_before_model(client, monkeypatch):
    def _unexpected(prompt, text, temperature=0, cfg=None):
        raise AssertionError("超长文本不应触达模型")

    monkeypatch.setattr(intent_domain, "call_llm", _unexpected)

    resp = client.post("/api/v1/intent/parse", json={"text": "字" * 201}, headers=REAL_LLM_HEADERS)

    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# ═══════════════ 任务 B：竞品报价提取修复（12 例） ═══════════════

def test_b1_quote_after_truncation_point_is_extracted(client, monkeypatch):
    html = (
        "<html><body><p>"
        + "x" * 61000
        + "</p>"
        + _ld_script("OnePlus Buds 蓝牙耳机", _offer())
        + "</body></html>"
    )
    captured: dict = {}

    def _fake(messages, temperature=0, cfg=None):
        captured["messages"] = messages
        return json.dumps({"name": "OnePlus Buds 蓝牙耳机", "quote": None, "specs": "500ml"}, ensure_ascii=False)

    monkeypatch.setattr(competitors_api, "safe_fetch_page", lambda url, allow_http=False: ("https://shop.example.com/p", html))
    monkeypatch.setattr(competitor_domain, "call_llm_messages", _fake)

    resp = _import(client, "https://shop.example.com/p")

    assert resp.status_code == 200, resp.text
    assert len(captured["messages"][1]["content"]) == competitor_domain.EXTRACT_HTML_LIMIT
    body = resp.json()
    assert body["demo"] is False
    product = body["product"]
    assert product["quote"] == {"amount_minor": 1599, "currency": "USD"}
    assert product["specs"] == "500ml"
    assert product["name"] == "OnePlus Buds 蓝牙耳机"


def test_b2_fixed_offer_price_basic():
    quote = competitor_domain.parse_structured_quote(_ld_script("示例杯", _offer(price="15.99", currency="USD")))

    assert quote == {"amount_minor": 1599, "currency": "USD", "name": "示例杯"}


def test_b3_jpy_has_no_decimals():
    assert competitor_domain.parse_structured_quote(_ld_script("日版杯", _offer(price="1200", currency="JPY"))) == {
        "amount_minor": 1200,
        "currency": "JPY",
        "name": "日版杯",
    }
    assert competitor_domain.parse_structured_quote(_ld_script("日版杯", _offer(price="1,200", currency="JPY"))) == {
        "amount_minor": 1200,
        "currency": "JPY",
        "name": "日版杯",
    }
    assert competitor_domain.parse_structured_quote(_ld_script("日版杯", _offer(price="1200.50", currency="JPY"))) is None


def test_b4_legal_zero_price_is_kept():
    quote = competitor_domain.parse_structured_quote(_ld_script("赠品杯", _offer(price="0", currency="USD")))

    assert quote == {"amount_minor": 0, "currency": "USD", "name": "赠品杯"}


def test_b5_multiple_variants_conflicting_prices_return_none():
    offers = [_offer(price="15.99"), _offer(price="19.99")]

    assert competitor_domain.parse_structured_quote(_ld_script("多色杯", offers)) is None


def test_b6_price_range_aggregate_offer_returns_none():
    offers = {
        "@type": "AggregateOffer",
        "lowPrice": "12.00",
        "highPrice": "19.99",
        "priceCurrency": "USD",
        "offerCount": 3,
    }

    assert competitor_domain.parse_structured_quote(_ld_script("区间杯", offers)) is None


def test_b7_hidden_price_returns_none():
    html = (
        _ld_script("隐藏价杯", {"@type": "Offer", "priceCurrency": "USD"})
        + '<meta property="product:price:amount" content="">'
        + '<meta property="product:price:currency" content="USD">'
    )

    assert competitor_domain.parse_structured_quote(html) is None


def test_b8_unrecognized_or_missing_currency_returns_none():
    assert competitor_domain.parse_structured_quote(_ld_script("怪币杯", _offer(currency="XYZ"))) is None
    assert competitor_domain.parse_structured_quote(_ld_script("缺币杯", {"@type": "Offer", "price": "15.99"})) is None


def test_b9_meta_price_pair_without_jsonld_works_after_truncation_point():
    html = (
        "<html><body><p>"
        + "x" * 61000
        + "</p>"
        + '<meta property="og:title" content="欧版杯">'
        + '<meta property="product:price:amount" content="25.99">'
        + '<meta property="product:price:currency" content="eur">'
        + "</body></html>"
    )

    assert competitor_domain.parse_structured_quote(html) == {"amount_minor": 2599, "currency": "EUR", "name": ""}


def test_b10_meta_amount_without_currency_returns_none():
    html = '<meta property="product:price:amount" content="25.99">'

    assert competitor_domain.parse_structured_quote(html) is None


def test_b11_offer_price_wins_over_list_price_specification():
    offer = _offer(price="12.99", priceSpecification={"@type": "PriceSpecification", "price": "19.99"})

    assert competitor_domain.parse_structured_quote(_ld_script("划线价杯", offer)) == {
        "amount_minor": 1299,
        "currency": "USD",
        "name": "划线价杯",
    }


def test_b12_structured_price_overrides_model_conflict_same_product_only(monkeypatch):
    html = _ld_script("OnePlus Buds 蓝牙耳机", _offer(price="15.99", currency="USD"))
    captured = {"name": "OnePlus Buds 蓝牙耳机"}

    def _fake(messages, temperature=0, cfg=None):
        return json.dumps({"name": captured["name"], "quote": {"amount_minor": 999, "currency": "USD"}}, ensure_ascii=False)

    monkeypatch.setattr(competitor_domain, "call_llm_messages", _fake)

    product = competitor_domain.extract_product(html, "https://shop.example.com/p")

    assert product["quote"] == {"amount_minor": 1599, "currency": "USD"}
    assert product["name"] == "OnePlus Buds 蓝牙耳机"

    captured["name"] = "另一款商品"
    product = competitor_domain.extract_product(html, "https://shop.example.com/p")

    assert product["quote"] == {"amount_minor": 999, "currency": "USD"}


# ═══════════════ 任务 C：商品中英对照（5 例） ═══════════════

def test_c1_translate_real_mode_returns_bilingual_translation(client, monkeypatch):
    monkeypatch.setattr(translate_v1_api, "translate_text", lambda *args, **kwargs: BILINGUAL_MARKDOWN)

    resp = client.post("/api/v1/translate", json=_translate_payload(), headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["translation"] == BILINGUAL_MARKDOWN
    assert "## English" in body["translation"]
    assert "### 中文对照" in body["translation"]
    assert "demo" not in body


def test_c2_translate_demo_mode_returns_demo_flag(client):
    resp = client.post("/api/v1/translate", json=_translate_payload())

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert body["translation"]


def test_c3_translate_user_prompt_carries_material_brief(monkeypatch):
    captured: dict = {}

    def _fake(system, user, temperature=0.2, cfg=None):
        captured["system"] = system
        captured["user"] = user
        return "## English\n\nok\n\n### 中文对照\n\n好的\n"

    monkeypatch.setattr(chat_agents, "call_llm", _fake)

    payload = _translate_payload()
    result = chat_agents.translate_text(
        payload["text"], payload["doc_type"], payload["languages"], payload["terms"]
    )

    assert result.startswith("## English")
    assert "材料类型：商品资料" in captured["user"]
    assert "目标语言：English" in captured["user"]
    assert "术语要求：逐项保留商品名称、核心规格和主要卖点的结构。保留品牌、型号、数字和单位。" in captured["user"]
    assert "商品名称：一加蓝牙耳机" in captured["user"]
    assert "核心规格：续航 30 小时；蓝牙 5.3" in captured["user"]
    assert "主要卖点：主动降噪" in captured["user"]
    assert captured["system"].strip()


def test_c4_translate_prompt_keeps_bilingual_and_material_contract():
    prompt = TRANSLATE_PROMPT.read_text(encoding="utf-8")

    assert "## English" in prompt
    assert "### 中文对照" in prompt
    assert "**商品资料**" in prompt
    assert "品牌名" in prompt
    assert "型号" in prompt
    assert "不新增条目" in prompt


def test_c5_translate_missing_chinese_side_still_passthrough(client, monkeypatch):
    monkeypatch.setattr(translate_v1_api, "translate_text", lambda *args, **kwargs: "## English\n\nOnly one side.\n")

    resp = client.post("/api/v1/translate", json=_translate_payload(), headers=REAL_LLM_HEADERS)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["translation"].startswith("## English")
    assert "### 中文对照" not in body["translation"]