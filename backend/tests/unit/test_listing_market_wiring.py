"""上架文案运行时接入：市场规则必须进入 localize_listing 的提示词。"""
from __future__ import annotations

import pytest

from app.agents import pipeline_agents


INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "双层真空隔热、防漏杯盖、适合日常通勤",
    "params": "容量 500 mL；重量 280 g；杯身 316 不锈钢；型号 SC-500",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}


@pytest.fixture
def captured(monkeypatch):
    calls = []

    def fake_call(system, user, cfg=None, **kwargs):
        calls.append({"system": system, "user": user, "cfg": cfg, **kwargs})
        return "## 上架文案（English）\n\n### 标题\nstub"

    monkeypatch.setattr(pipeline_agents, "call_llm", fake_call)
    return calls


@pytest.mark.parametrize(
    "market, language, expected_angle, expected_language",
    [
        ("美国", ["English"], "场景 + 可感知结果前置", "目标语言：English（来源：用户指定）"),
        ("英国", ["English"], "日常与轻户外场景", "目标语言：English（来源：用户指定）"),
        ("德国", ["Deutsch"], "已确认规格与使用条件前置", "目标语言：Deutsch（来源：用户指定）"),
        ("日本", ["日本語"], "具体用途 + 细节安心感", "目标语言：日本語（来源：用户指定）"),
    ],
)
def test_listing_injects_market_specific_rules(captured, market, language, expected_angle, expected_language):
    info = {**INFO, "market": market, "languages": language}
    pipeline_agents.localize_listing(info, "洞察正文")

    user = captured[0]["user"]
    assert expected_angle in user
    assert expected_language in user
    assert "===== 分市场文案规则（运行时，务必执行）=====" in user
    assert "输出结构：## 上架文案（<目标语言>）" in user


def test_listing_uses_site_default_language_when_missing(captured):
    pipeline_agents.localize_listing({**INFO, "market": "德国", "languages": []}, "洞察正文")

    assert "目标语言：Deutsch（来源：站点默认语言）" in captured[0]["user"]


def test_listing_platform_rules_are_independent(captured):
    pipeline_agents.localize_listing({**INFO, "platform": "Amazon"}, "洞察正文")
    pipeline_agents.localize_listing({**INFO, "platform": "TikTok Shop"}, "洞察正文")

    amazon, tiktok = captured[0]["user"], captured[1]["user"]
    assert "平台判断：Amazon｜Amazon" in amazon
    assert "平台判断：TikTok Shop｜TikTok Shop" in tiktok
    assert "正好 5 条" in amazon
    assert "可拍摄短句" in tiktok


def test_listing_keeps_confirmed_facts_across_markets(captured):
    for market, language in (("美国", ["English"]), ("英国", ["English"]), ("德国", ["Deutsch"]), ("日本", ["日本語"])):
        pipeline_agents.localize_listing({**INFO, "market": market, "languages": language}, "洞察正文")

    for call in captured:
        for fact in ("容量 500 mL", "重量 280 g", "316 不锈钢", "型号 SC-500"):
            assert fact in call["user"]


def test_listing_warns_about_unverified_certification(captured):
    info = {**INFO, "selling_points": "双层真空隔热、已通过 CE 认证"}
    pipeline_agents.localize_listing(info, "洞察正文")

    assert "认证「CE」缺少证书编号或检测报告依据" in captured[0]["user"]
    assert "正文不得据此写已通过" in captured[0]["user"]


def test_listing_warns_when_selling_points_missing(captured):
    pipeline_agents.localize_listing({**INFO, "selling_points": ""}, "洞察正文")

    assert "卖点缺失" in captured[0]["user"]
    assert "待确认：补充核心卖点" in captured[0]["user"]