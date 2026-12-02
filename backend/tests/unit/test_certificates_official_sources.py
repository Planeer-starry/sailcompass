"""M19 证书核验：官方查询入口映射与「探测失败降级」语义单测。

背景：M19 真实探测 FCC / CCC 官方查询站点均启用反爬（Akamai 403 / JS 挑战），
脚本无法自动化访问，故本版不接入自动查询，只提供官方人工核验入口；
结论保持 unverified / unknown，绝不编造查询结果。
"""
from app.domain import certificates as cert

OFFICIAL_SCHEMES = ("fcc", "ul", "ccc", "ce", "rohs", "management")


def test_official_sources_fcc_uses_required_url():
    assert cert.official_sources("fcc") == [
        {"title": "FCC ID Search", "url": "https://www.fcc.gov/oet/ea/fccid"}
    ]


def test_official_sources_all_schemes_have_https_entry():
    for scheme in OFFICIAL_SCHEMES:
        sources = cert.official_sources(scheme)
        assert sources, f"{scheme} 应有官方入口"
        for item in sources:
            assert set(item) == {"title", "url"}
            assert item["title"]
            assert item["url"].startswith("https://")


def test_official_sources_ce_has_two_entries_including_notified_bodies():
    urls = [item["url"] for item in cert.official_sources("ce")]
    assert len(urls) >= 2
    assert (
        "https://single-market-economy.ec.europa.eu/single-market/goods/building-blocks/notified-bodies_en"
        in urls
    )


def test_official_sources_returns_fresh_copy():
    first = cert.official_sources("fcc")
    first[0]["url"] = "https://evil.example"
    second = cert.official_sources("fcc")
    assert second[0]["url"] == "https://www.fcc.gov/oet/ea/fccid"


def test_official_sources_other_is_empty():
    assert cert.official_sources("other") == []


def test_query_official_returns_none_when_probe_failed():
    # 探测确认 FCC/CCC 反爬不可自动化，本版不发起真实查询，返回 None 表示不可核实
    assert cert.query_official("fcc", {"number": "BCG-E3500", "holder": "Apple"}) is None
    assert cert.query_official("ccc", {"number": "2023010101000001"}) is None


def test_unverified_summary_mentions_manual_verification():
    fcc_summary = cert.unverified_summary("fcc")
    assert "FCC" in fcc_summary
    assert "人工核验" in fcc_summary
    ccc_summary = cert.unverified_summary("ccc")
    assert "人工核验" in ccc_summary


def test_unverified_summary_never_implies_forgery():
    # 未查到不代表伪造：每个体系的摘要都必须点明，避免误导用户
    for scheme in (*OFFICIAL_SCHEMES, "other"):
        assert "伪造" in cert.unverified_summary(scheme)