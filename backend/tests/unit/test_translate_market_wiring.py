"""翻译运行时接入：商品上架文案要带市场/平台规则，其它材料不受影响。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents import chat_agents
from app.api.v1 import translate_v1
from app.main import app


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_call(system, user, temperature=0.2, cfg=None):
        calls.append({"system": system, "user": user, "temperature": temperature})
        return "## English\n\nLocalized copy.\n\n### 中文对照\n\n本地化文案。"

    monkeypatch.setattr(chat_agents, "call_llm", fake_call)
    return calls


def test_listing_translation_injects_market_specific_rules(captured):
    chat_agents.translate_text(
        "保温杯 500ml，保温 12 小时。",
        "商品上架文案",
        ["English"],
        market="英国",
        platform="TikTok Shop",
    )

    user = captured[0]["user"]
    assert "商品上架文案本地化规则（运行时，务必执行）" in user
    assert "英式拼写" in user
    assert "平台判断" not in user
    assert "TikTok Shop" in user
    assert "不是逐字直译" in user
    assert "`## <语言>`" in user
    assert "`### 中文对照`" in user
    assert captured[0]["temperature"] == 0.2


def test_listing_translation_uses_site_default_language_when_missing(captured):
    chat_agents.translate_text(
        "保温杯 500ml，保温 12 小时。",
        "商品上架文案",
        [],
        market="日本",
        platform="Amazon",
    )

    assert "目标语言（用户指定优先）：日本語（来源：站点默认语言）" in captured[0]["user"]


def test_user_language_wins_over_site_default(captured):
    chat_agents.translate_text(
        "保温杯 500ml，保温 12 小时。",
        "商品上架文案",
        ["Français"],
        market="德国",
        platform="Amazon",
    )

    assert "目标语言（用户指定优先）：Français（来源：用户指定）" in captured[0]["user"]
    assert "目标语言（用户指定优先）：Deutsch" not in captured[0]["user"]


def test_non_listing_translation_does_not_inject_market_rewrite(captured):
    chat_agents.translate_text(
        "步骤 1：打开杯盖。",
        "产品说明书",
        ["English"],
        market="德国",
        platform="Amazon",
    )

    user = captured[0]["user"]
    assert "商品上架文案本地化规则" not in user
    assert "目标市场：德国" in user
    assert "目标平台：Amazon" in user


def test_unknown_market_translation_does_not_invent_local_motivation(captured):
    chat_agents.translate_text(
        "保温杯 500ml，保温 12 小时。",
        "商品上架文案",
        ["English"],
        market="火星站",
        platform="Amazon",
    )

    user = captured[0]["user"]
    assert "未识别（通用规则）" in user
    assert "不编造当地购买动机" in user


def test_v1_translate_forwards_market_and_platform(monkeypatch):
    monkeypatch.setattr(translate_v1, "force_demo", lambda request: False)
    monkeypatch.setattr(translate_v1.llm_config, "text_ready", lambda cfg: True)
    monkeypatch.setattr(translate_v1, "agent_cfg", lambda cfg: cfg)
    calls = {}

    def fake_translate(text, doc_type, languages, terms, market, platform, market_style="", cfg=None):
        calls.update({
            "text": text,
            "doc_type": doc_type,
            "languages": languages,
            "terms": terms,
            "market": market,
            "platform": platform,
            "market_style": market_style,
        })
        return "## English\n\nCopy.\n\n### 中文对照\n\n中文。"

    monkeypatch.setattr(translate_v1, "translate_text", fake_translate)

    with TestClient(app) as client:
        resp = client.post(
            "/api/v1/translate",
            json={
                "text": "保温杯 500ml",
                "doc_type": "商品上架文案",
                "languages": ["English"],
                "terms": "",
                "market": "英国",
                "platform": "Amazon",
            },
        )

    assert resp.status_code == 200, resp.text
    assert resp.json()["translation"].startswith("## English")
    assert calls["market"] == "英国"
    assert calls["platform"] == "Amazon"