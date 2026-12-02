"""分市场上架文案规则：市场/平台/语言决策与提示词注入块。"""
from __future__ import annotations

import pytest

from app.agents import market_copy


INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "双层真空隔热、防漏杯盖、适合日常通勤",
    "params": "容量 500 mL；重量 280 g；杯身 316 不锈钢；型号 SC-500",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("美国", "美国"),
        ("美国站", "美国"),
        ("US", "美国"),
        ("United States", "美国"),
        ("英国站", "英国"),
        ("UK", "英国"),
        ("Great Britain", "英国"),
        ("德国", "德国"),
        ("DE", "德国"),
        ("Deutschland", "德国"),
        ("日本站", "日本"),
        ("JP", "日本"),
        ("Japan", "日本"),
    ],
)
def test_normalize_market_accepts_site_aliases(raw, expected):
    assert market_copy.normalize_market(raw) == expected


def test_unknown_market_falls_back_to_generic_rules():
    decision = market_copy.resolve_market("火星站")

    assert decision.recognized is False
    assert decision.profile.code == "通用"
    assert "未识别市场" in decision.note

    brief = market_copy.build_listing_market_brief({**INFO, "market": "火星站"})
    assert "未识别（通用规则）" in brief
    assert "不编造当地购买动机" in brief


@pytest.mark.parametrize("market", ["美国", "英国", "德国", "日本"])
def test_four_markets_have_distinct_title_angle_order_and_wording(market):
    profile = market_copy.resolve_market(market).profile

    assert profile.title_angle
    assert len(profile.selling_point_order) == 5
    assert profile.wording
    assert profile.keywords
    assert profile.units


def test_four_market_profiles_are_not_copies():
    profiles = [market_copy.resolve_market(market).profile for market in ("美国", "英国", "德国", "日本")]

    assert len({profile.title_angle for profile in profiles}) == 4
    assert len({profile.selling_point_order for profile in profiles}) == 4
    assert len({profile.scenarios for profile in profiles}) == 4
    assert len({profile.wording for profile in profiles}) == 4
    assert profiles[0].code == "美国"
    assert profiles[1].code == "英国"
    assert profiles[2].code == "德国"
    assert profiles[3].code == "日本"


def test_user_language_wins_over_market_default():
    decision = market_copy.resolve_language(["Deutsch"], "美国")

    assert decision.language == "Deutsch"
    assert decision.source == "用户指定"


def test_missing_language_uses_site_default():
    assert market_copy.resolve_language([], "英国").language == "English"
    assert market_copy.resolve_language([], "德国").language == "Deutsch"
    assert market_copy.resolve_language([], "日本").language == "日本語"


def test_unknown_market_without_language_marks_english_as_pending():
    decision = market_copy.resolve_language([], "火星")

    assert decision.language == "English"
    assert decision.source == "未知市场回退"
    assert "待确认：目标语言" in decision.note


def test_platform_is_judged_separately_from_market():
    german_info = {**INFO, "market": "德国", "languages": []}
    amazon = market_copy.build_listing_market_brief({**german_info, "platform": "Amazon"})
    tiktok = market_copy.build_listing_market_brief({**german_info, "platform": "TikTok Shop"})

    assert "平台判断：Amazon" in amazon
    assert "正好 5 条" in amazon
    assert "平台判断：TikTok Shop" in tiktok
    assert "可拍摄短句" in tiktok
    assert amazon != tiktok
    assert "目标语言：Deutsch" in amazon
    assert "目标语言：Deutsch" in tiktok


def test_missing_platform_mentions_pending_limit():
    brief = market_copy.build_listing_market_brief({**INFO, "platform": ""})

    assert "平台判断：未提供｜通用" in brief
    assert "待确认：平台标题与五点限制" in brief


def test_empty_selling_points_does_not_invent_benefits():
    brief = market_copy.build_listing_market_brief({**INFO, "selling_points": ""})

    assert "卖点缺失" in brief
    assert "不得编造卖点" in brief
    assert "待确认：补充核心卖点" in brief


@pytest.mark.parametrize("market", ["美国", "英国", "德国", "日本"])
def test_confirmed_specs_are_carried_into_every_market_brief(market):
    brief = market_copy.build_listing_market_brief({**INFO, "market": market})

    for fact in ("容量 500 mL", "重量 280 g", "316 不锈钢", "型号 SC-500"):
        assert fact in brief


def test_unverified_certification_is_flagged_for_review():
    flags = market_copy.unverified_claim_flags(
        {**INFO, "selling_points": "双层真空隔热、已通过 CE 认证"}
    )

    assert any("CE" in flag and "缺少证书编号" in flag for flag in flags)
    brief = market_copy.build_listing_market_brief(
        {**INFO, "selling_points": "双层真空隔热、已通过 CE 认证"}
    )
    assert "正文不得据此写已通过" in brief


def test_certification_with_number_is_not_flagged():
    flags = market_copy.unverified_claim_flags(
        {**INFO, "selling_points": "通过 CE 认证", "params": "证书编号 CE-2026-001；容量 500 mL"}
    )

    assert not any("CE" in flag for flag in flags)


def test_sales_and_warranty_claims_are_flagged():
    flags = market_copy.unverified_claim_flags(
        {**INFO, "selling_points": "销量第一、终身保修、双层真空隔热"}
    )

    assert any("销量" in flag for flag in flags)
    assert any("保修" in flag for flag in flags)


def test_translation_brief_only_applies_to_listing_materials():
    listing_brief = market_copy.build_translation_brief(
        "商品上架文案", "英国", "TikTok Shop", ["English"]
    )
    manual_brief = market_copy.build_translation_brief(
        "产品说明书", "英国", "TikTok Shop", ["English"]
    )

    assert "商品上架文案本地化规则" in listing_brief
    assert "不是逐字直译" in listing_brief
    assert "`## <语言>`" in listing_brief
    assert "`### 中文对照`" in listing_brief
    assert "英式拼写" in listing_brief
    assert manual_brief == ""


def test_translation_missing_market_uses_generic_without_inventing():
    brief = market_copy.build_translation_brief("商品上架文案", "", "Amazon", ["English"])

    assert "未提供｜未提供（通用规则）" in brief
    assert "不新增原文没有的卖点" in brief
    assert "待确认：目标语言" not in brief