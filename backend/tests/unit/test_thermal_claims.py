import pytest

from app.domain.agent_audit import independent_findings


@pytest.mark.parametrize(("source", "listing", "expected"), [
    ("双层隔热", "双层隔热", None),
    ("双层隔热", "保冷 18 小时", "thermal_cold"),
    ("双层隔热", "保冷长达１８小时", "thermal_cold"),
    ("双层隔热", "保冷 **18 小时**", "thermal_cold"),
    ("双层隔热", "保温可达 2 小时", "thermal_hot"),
    ("双层隔热", "容量 500 mL；适合 18 小时的行程", None),
    ("保温 18 小时", "保冷 18 小时", "thermal_cold"),
    ("保冷 18 小时", "保温 18 小时", "thermal_hot"),
    ("保冷 12 小时", "保冷 18 小时", "thermal_cold"),
    ("保冷 1080 分钟", "保冷 18 小时", None),
    ("保冷 1.5 小时", "Keeps drinks cold for up to 90 minutes.", None),
    ("保冷 1.5 小时", "Keeps drinks cold for up to 120 minutes.", "thermal_cold"),
    ("保冷 18 小时", "18-hour cold retention.", None),
    ("保冷 18 小时", "24-hour cold retention.", "thermal_cold"),
    ("不能保证保冷 18 小时", "保冷 18 小时", "thermal_cold"),
    ("不保冷 18 小时", "保冷 18 小时", "thermal_cold"),
    ("尚无检测", "Does not keep drinks cold for 18 hours.", None),
    ("尚无检测", "待核实：保冷 18 小时；保冷 24 小时", "thermal_cold"),
    ("尚无检测", "甲" * 300 + "保冷 24 小时", "thermal_cold"),
    ("待核实：保冷 18 小时", "保冷 18 小时", "thermal_cold"),
    ("尚无检测", "待确认：保冷 18 小时", None),
    ("尚无检测", "Unverified: cold for 18 hours.", None),
    ("尚无检测", "Do not claim 18-hour cold retention.", None),
    ("尚无检测", "Cold for 18 hrs; chilled for 18 hours.", "thermal_cold"),
    ("保热 120 分钟", "Keeps drinks hot for 2 hours.", None),
    ("尚无检测", "冷饮杯，18 小时行程", None),
    ("尚无检测", "适用 18 hours of delivery", None),
    ("尚无检测", "保冷 18 小时\n保冷 24 小时", ("thermal_cold", "thermal_cold")),
])
def test_thermal_claims_against_submitted_material(source, listing, expected):
    hits = [hit for hit in independent_findings({"selling_points": source}, {
        "product": "保冷 18 小时",  # Generated prose is not evidence for a generated Listing.
        "listing": listing,
    }) if hit["field"].startswith("thermal_")]
    assert [hit["field"] for hit in hits] == (
        list(expected) if isinstance(expected, tuple) else [expected] if expected else []
    )
    for hit in hits:
        assert hit["quote"] in listing
        assert hit["origin"] == "rule"
        assert hit["requires_human_review"] is True
        assert hit["auto_fixable"] is False
