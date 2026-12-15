"""P0-1/P0-2：确定性商品事实校验 + 结构化 issue_code / evidence_refs / 去重。"""
import json

from app.domain.agent_audit import audit_record, independent_findings, observation_findings

INFO = {"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon",
        "params": "容量 500 mL，重量 280 g，材质 316 不锈钢", "selling_points": "防漏杯盖、双层隔热"}


def _codes(listing):
    bodies = {"product": "", "insight": "", "listing": listing}
    return {(f["field"], f["issue_code"]) for f in independent_findings(INFO, bodies)}


def test_capacity_and_weight_conflict():
    assert ("capacity", "capacity_conflict") in _codes("容量 750 mL 保温杯")
    assert ("weight", "weight_conflict") in _codes("重量 500 g 保温杯")


def test_equivalent_units_are_not_false_positive():
    assert _codes("容量 0.5 L，重量 0.28 kg，316 不锈钢") == set()


def test_material_conflict_detected():
    assert ("material", "material_conflict") in _codes("304 不锈钢内胆保温杯")


def test_normal_function_description_not_flagged():
    assert _codes("316 不锈钢保温杯，容量 500 mL，重量 280 g，防漏杯盖，双层隔热") == set()


def test_certification_claim_classified_separately():
    codes = _codes("已获 FDA 认证 保温杯")
    assert ("certification", "certification_unverified") in codes


def test_finding_has_structured_fields_and_evidence_refs():
    f = next(f for f in independent_findings(INFO, {"product": "", "insight": "", "listing": "容量 750 mL"})
             if f["field"] == "capacity")
    assert f["issue_code"] == "capacity_conflict"
    assert {"severity", "original_text" if False else "original_content", "reason", "evidence_refs",
            "auto_fixable"} <= set(f)
    assert f["evidence_refs"] and all(r.startswith("ev:") for r in f["evidence_refs"])


def test_duplicate_findings_are_deduped_in_audit_record():
    f = independent_findings(INFO, {"product": "", "insight": "", "listing": "容量 750 mL"})[0]
    gate = {"findings": [f, dict(f)], "versions": {"product": 1, "insight": 1, "listing": 1},
            "overall_status": "BLOCKED", "human_review_required": True}
    audit = audit_record("t1", [], gate, 1, {}, phase="initial")
    assert len(audit["findings"]) == 1 and audit["duplicate_findings_removed"] == 1


def test_model_observation_field_normalized_to_controlled_issue_code():
    raw = json.dumps({"findings": [{
        "source": "listing", "field": "容量与资料不符", "category": "FACTUAL", "severity": "HIGH",
        "original_content": "容量 750 mL", "problem": "容量与资料不一致", "recommended_fix": "改为 500 mL"}]})
    found = observation_findings(raw, {"product": "", "insight": "", "listing": "容量 750 mL"})
    assert found and found[0]["issue_code"] == "capacity_conflict"
    listed = observation_findings(json.dumps({"findings": [{
        "source": "listing", "field": "文案表达可优化", "category": "QUALITY", "severity": "LOW",
        "original_content": "容量 750 mL", "problem": "表达可更清晰", "recommended_fix": "调整措辞"}]}),
        {"product": "", "insight": "", "listing": "容量 750 mL"})
    assert listed and listed[0]["issue_code"] == "other:content"



def test_quality_observation_marked_advisory_but_still_recorded():
    bodies = {"product": "产品", "insight": "洞察", "listing": "容量 500 mL"}
    raw = json.dumps({"findings": [{"source": "listing", "field": "文案表达可优化", "category": "QUALITY",
                                    "severity": "LOW", "original_content": "容量 500 mL",
                                    "problem": "措辞可更清晰", "recommended_fix": "调整措辞"}]})
    obs = observation_findings(raw, bodies)
    assert obs and obs[0].get("advisory") is True and obs[0]["status"] == "WARNING"
    assert obs[0]["issue_code"] == "other:content"
