"""domain/catalog.py 单测：枚举数量/集合与现 intent.py 一致，占位符渲染正确。"""
from __future__ import annotations

import pytest

from app.domain.catalog import (
    CATEGORIES,
    LANGUAGES,
    MARKET_DEFAULT_LANGUAGE,
    MARKETS,
    PLATFORMS,
    render_placeholder,
)

# 期望值逐项复制自现 backend/app/intent.py（硬编码，避免依赖搬迁后的 intent 模块）
EXPECTED_CATEGORIES = (
    "3C电子", "家居生活", "家具家居", "户外运动", "户外用品", "美妆个护",
    "母婴玩具", "医疗器械", "宠物用品", "服饰鞋包", "服装鞋帽", "皮具箱包", "食品饮料",
    "汽车用品", "汽车配件", "五金工具", "办公文具", "珠宝饰品", "运动健身",
    "园艺工具", "其他",
)
EXPECTED_PLATFORMS = (
    "Amazon", "TikTok Shop", "Shopee", "Temu", "AliExpress", "eBay", "Walmart",
    "Lazada", "Mercado Libre", "Rakuten", "Coupang", "独立站", "其他",
)
EXPECTED_MARKETS = (
    "美国", "加拿大", "墨西哥", "英国", "德国", "法国", "意大利", "西班牙",
    "荷兰", "波兰", "瑞典", "日本", "韩国", "新加坡", "马来西亚", "泰国",
    "越南", "菲律宾", "印度尼西亚", "澳大利亚", "新西兰", "印度",
    "沙特阿拉伯", "阿联酋", "以色列", "巴西", "智利", "哥伦比亚",
    "南非", "尼日利亚", "俄罗斯", "乌克兰", "土耳其", "巴基斯坦",
    "孟加拉国", "埃及", "摩洛哥", "秘鲁", "阿根廷", "全球市场",
)
EXPECTED_LANGUAGES = (
    "English", "Español", "Deutsch", "Français", "Italiano", "Português",
    "日本語", "한국어", "العربية", "ไทย", "Tiếng Việt", "Bahasa Indonesia",
    "Bahasa Melayu", "Türkçe", "Nederlands", "Polski",
    "Русский", "Українська", "Čeština", "Română", "Magyar", "Ελληνικά",
    "עברית", "हिन्दी", "বাংলা", "اردو", "فارسی", "Kiswahili",
    "Svenska", "Dansk", "Norsk", "Suomi",
)
EXPECTED_MARKET_DEFAULT_LANGUAGE = {
    "美国": "English", "加拿大": "English", "英国": "English", "澳大利亚": "English",
    "新西兰": "English", "新加坡": "English", "菲律宾": "English", "印度": "English",
    "德国": "Deutsch", "法国": "Français", "意大利": "Italiano",
    "西班牙": "Español", "墨西哥": "Español", "荷兰": "Nederlands", "波兰": "Polski",
    "日本": "日本語", "韩国": "한국어", "沙特阿拉伯": "العربية", "阿联酋": "العربية",
    "泰国": "ไทย", "越南": "Tiếng Việt", "印度尼西亚": "Bahasa Indonesia",
    "马来西亚": "Bahasa Melayu", "巴西": "Português", "土耳其": "Türkçe",
    "埃及": "العربية", "摩洛哥": "العربية", "秘鲁": "Español", "阿根廷": "Español",
    "巴基斯坦": "اردو", "孟加拉国": "বাংলা", "俄罗斯": "Русский", "乌克兰": "Українська",
    "瑞典": "Svenska", "以色列": "עברית",
}

LANGUAGE_ZH = {
    "English": "英语", "Español": "西班牙语", "Deutsch": "德语", "Français": "法语",
    "Italiano": "意大利语", "Português": "葡萄牙语", "日本語": "日语", "한국어": "韩语",
    "العربية": "阿拉伯语", "ไทย": "泰语", "Tiếng Việt": "越南语",
    "Bahasa Indonesia": "印尼语", "Bahasa Melayu": "马来语", "Türkçe": "土耳其语",
    "Nederlands": "荷兰语", "Polski": "波兰语", "Русский": "俄语",
    "Українська": "乌克兰语", "Čeština": "捷克语", "Română": "罗马尼亚语",
    "Magyar": "匈牙利语", "Ελληνικά": "希腊语", "עברית": "希伯来语",
    "हिन्दी": "印地语", "বাংলা": "孟加拉语", "اردو": "乌尔都语", "فارسی": "波斯语",
    "Kiswahili": "斯瓦希里语", "Svenska": "瑞典语", "Dansk": "丹麦语",
    "Norsk": "挪威语", "Suomi": "芬兰语",
}


def test_enum_counts() -> None:
    assert len(CATEGORIES) == 21
    assert len(PLATFORMS) == 13
    assert len(MARKETS) == 40
    assert len(LANGUAGES) == 32


def test_categories_match_source() -> None:
    assert tuple(c.code for c in CATEGORIES) == EXPECTED_CATEGORIES
    assert set(c.code for c in CATEGORIES) == set(EXPECTED_CATEGORIES)
    assert all(c.group == "" for c in CATEGORIES)


def test_platforms_match_source() -> None:
    assert tuple(p.code for p in PLATFORMS) == EXPECTED_PLATFORMS
    assert set(p.code for p in PLATFORMS) == set(EXPECTED_PLATFORMS)
    assert {p.group for p in PLATFORMS} == {"主流平台", "区域平台", "自建渠道", "其他"}


def test_markets_match_source_and_groups() -> None:
    assert tuple(m.code for m in MARKETS) == EXPECTED_MARKETS
    assert set(m.code for m in MARKETS) == set(EXPECTED_MARKETS)
    assert {m.group for m in MARKETS} == {"北美", "欧洲", "亚太", "中东", "拉美", "非洲", "其他"}


def test_languages_match_source() -> None:
    assert tuple(lang.code for lang in LANGUAGES) == EXPECTED_LANGUAGES
    assert set(lang.code for lang in LANGUAGES) == set(EXPECTED_LANGUAGES)
    assert {lang.code: lang.zh for lang in LANGUAGES} == LANGUAGE_ZH


def test_market_default_language_matches_source() -> None:
    assert MARKET_DEFAULT_LANGUAGE == EXPECTED_MARKET_DEFAULT_LANGUAGE
    assert set(MARKET_DEFAULT_LANGUAGE).issubset(set(EXPECTED_MARKETS))
    assert set(MARKET_DEFAULT_LANGUAGE.values()).issubset(set(EXPECTED_LANGUAGES))


def test_market_default_language_field_bound_to_language_or_empty() -> None:
    language_codes = set(EXPECTED_LANGUAGES)
    for market in MARKETS:
        expected = EXPECTED_MARKET_DEFAULT_LANGUAGE.get(market.code, "")
        assert market.default_language == expected
        assert market.default_language == "" or market.default_language in language_codes


def test_codes_are_unique() -> None:
    assert len({c.code for c in CATEGORIES}) == len(CATEGORIES)
    assert len({p.code for p in PLATFORMS}) == len(PLATFORMS)
    assert len({m.code for m in MARKETS}) == len(MARKETS)
    assert len({lang.code for lang in LANGUAGES}) == len(LANGUAGES)


def test_render_categories() -> None:
    rendered = render_placeholder("categories")
    assert "{{" not in rendered
    assert rendered == "、".join(EXPECTED_CATEGORIES)
    assert set(rendered.split("、")) == set(EXPECTED_CATEGORIES)


def test_render_platforms() -> None:
    rendered = render_placeholder("platforms")
    assert "{{" not in rendered
    assert rendered == "、".join(EXPECTED_PLATFORMS)
    assert set(rendered.split("、")) == set(EXPECTED_PLATFORMS)


def test_render_markets() -> None:
    rendered = render_placeholder("markets")
    assert "{{" not in rendered
    assert rendered == "、".join(EXPECTED_MARKETS)
    assert set(rendered.split("、")) == set(EXPECTED_MARKETS)


def test_render_languages() -> None:
    rendered = render_placeholder("languages")
    assert "{{" not in rendered
    expected = "、".join(f"{code}（{zh}）" for code, zh in LANGUAGE_ZH.items())
    assert rendered == expected
    assert len(rendered.split("、")) == 32


def test_render_unknown_name_raises_keyerror() -> None:
    with pytest.raises(KeyError):
        render_placeholder("unknown")