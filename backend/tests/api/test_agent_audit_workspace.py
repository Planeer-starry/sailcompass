import json
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app.agents.pipeline_agents import _parse_compliance_review, compliance_check
from app.api.v1 import compliance_v1, tasks_v1
from app.domain import compliance, pipeline
from app.domain.agent_audit import SOURCES, independent_findings
from app.storage.repository import MemoryRepository, SqlRepository, get_repository

INFO = {"product": "旅行水杯", "params": "容量 500 mL，重量 280 g", "market": "德国", "platform": "Amazon"}
GOOD = {"product": "容量 500 mL", "insight": "目标市场：德国", "listing": "容量 0.5 L，重量 280 克"}
CHECKS = {name: {"status": "pass", "summary": "已比对提交资料"} for name in SOURCES}
VALID_RAW = json.dumps({"rows": [], "checks": CHECKS, "findings": []})
RED = {"item": "未经证实的认证", "risk_level": "红", "basis": "公开声明需要实际凭证",
       "action": "移除该声明", "need_verify": "是"}


def setup_agents(monkeypatch, *, original=None, fix=None, checker=None):
    bodies = {**GOOD, **(original or {})}
    calls = []
    monkeypatch.delenv("SAILCOMPASS_MAX_REPAIR_ATTEMPTS", raising=False)
    monkeypatch.setattr(pipeline, "product_analysis", lambda *_a, **_k: bodies["product"])
    monkeypatch.setattr(pipeline, "market_insight", lambda *_a, **_k: bodies["insight"])
    monkeypatch.setattr(pipeline, "localize_listing", lambda *_a, **_k: bodies["listing"])
    monkeypatch.setattr(pipeline, "opportunity_score", lambda *_a, **_k: None)

    def audit(_info, listing, **kwargs):
        calls.append(("audit", {**kwargs["review_context"], "listing": listing}))
        rows, raw = checker(listing) if checker else ([], VALID_RAW)
        return rows, raw, {key: dict(value) for key, value in CHECKS.items()}

    def repair(section, _info, current, findings, upstream, **_kwargs):
        calls.append((section, findings, dict(upstream)))
        return fix(section, current) if fix else GOOD[section]

    monkeypatch.setattr(pipeline, "compliance_check", audit)
    monkeypatch.setattr(pipeline, "repair_agent_output", repair)
    return calls


def create_run(*, auto_repair=True):
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO)
    pipeline.run_pipeline(task_id, INFO, auto_repair=auto_repair)
    return task_id, f"/api/v1/tasks/{task_id}"


@pytest.mark.parametrize(("section", "bad_text", "expected_order", "field"), [
    ("product", "容量 750 mL", ["product", "insight", "listing"], "capacity"),
    ("insight", "市场规模为 300 万元", ["insight", "listing"], "market_metric"),
    ("listing", "FDA-approved 旅行水杯", ["listing"], "certification"),
    ("listing", "目标市场：英国", ["listing"], "market"),
])
def test_directed_repair_audits_again_and_preserves_original(client, monkeypatch, section, bad_text, expected_order, field):
    calls = setup_agents(monkeypatch, original={section: bad_text},
                         checker=lambda listing: ([RED] if "FDA-approved" in listing else [], VALID_RAW))
    task_id, root = create_run()
    trace = client.get(root + "/execution").json()
    assert trace["status"] == "done"
    assert trace["review"]["overall_status"] == "PASS"
    assert [call[0] for call in calls] == ["audit", *expected_order, "audit"]
    assert [audit["overall_status"] for audit in trace["audits"]] == [
        "BLOCKED" if field == "certification" else "NEEDS_REVIEW", "PASS",
    ]
    issue = next(item for item in trace["audits"][0]["findings"] if item["field"] == field)
    assert issue["source"] == section and issue["auto_fixable"] and issue["original_content"] == bad_text
    assert trace["repairs"][0]["followup_audit_id"] == trace["audits"][1]["audit_id"]
    assert trace["repairs"][0]["changes"][0] == {
        "section": section, "from_version": 1, "to_version": 2, "before": bad_text, "after": GOOD[section],
    }
    lineage = next(item for item in trace["audits"][1]["lineage"] if item["section"] == section)
    assert lineage["version"] == 2 and lineage["excerpt"] == GOOD[section]
    assert lineage["submitted_at"] and lineage["recorded_at"] and lineage["execution_id"]
    assert lineage["data_type"] == "AI_INFERENCE"
    assert trace["runs"][-1]["phase"] == "re-audit"
    assert trace["runs"][-1]["input_versions"][section] == 2
    repo = get_repository()
    assert repo.get_section_content_by_version(task_id, section, 1) == bad_text
    assert repo.get_section_content_by_version(task_id, section, 2) == GOOD[section]
    if section == "product":
        assert calls[2][2]["product"] == GOOD["product"]
        assert calls[3][2]["product"] == GOOD["product"]
        assert issue["evidence"][1]["data_type"] == "CALCULATED_DATA"
    assert client.post(root + "/export", json={"format": "md"}).status_code == 200
    assert client.post(root + "/export", json={
        "format": "md", "versions": {"product": 1, "insight": 1, "listing": 1, "compliance": 1},
    }).status_code == 422


def test_no_change_is_bounded_and_configurable(client, monkeypatch):
    calls = setup_agents(monkeypatch, original={"insight": "市场规模为 300 万元"}, fix=lambda _section, current: current)
    _, root = create_run()
    trace = client.get(root + "/execution").json()
    assert trace["review"]["overall_status"] == "NEEDS_REVIEW"
    assert [call[0] for call in calls] == ["audit", "insight", "insight"]
    assert [repair["state"] for repair in trace["repairs"]] == ["unchanged", "unchanged"]
    monkeypatch.setenv("SAILCOMPASS_MAX_REPAIR_ATTEMPTS", "1")
    _, second = create_run()
    assert len(client.get(second + "/execution").json()["repairs"]) == 1


def test_error_during_repair_preserves_last_complete_audit(client, monkeypatch):
    def fail(*_args):
        raise TimeoutError("upstream internal details")

    setup_agents(monkeypatch, original={"listing": "FDA-approved 旅行水杯"}, fix=fail)
    _, root = create_run()
    trace = client.get(root + "/execution").json()
    assert trace["review"]["overall_status"] == "BLOCKED"
    assert trace["repairs"][0]["state"] == "failed"
    assert trace["runs"][-1]["error_code"] == "REPAIR_FAILED"
    assert "upstream internal" not in json.dumps(trace)
    assert client.post(root + "/export", json={"format": "md"}).status_code == 422


def test_partial_repair_retains_dependency_checkpoint_and_retries(client, monkeypatch):
    def fail_insight(section, _current):
        if section == "insight":
            raise RuntimeError("model unavailable")
        return GOOD[section]

    setup_agents(monkeypatch, original={"product": "容量 800 mL"}, fix=fail_insight)
    task_id, root = create_run()
    trace = client.get(root + "/execution").json()
    assert trace["status"] == "failed"
    assert trace["review"] is None
    assert get_repository().get_task(task_id)["result"]["_audit_resume_stage"] == "insight"
    assert client.post(root + "/retry", json={"from_stage": "compliance"}).status_code == 409
    setup_agents(monkeypatch)
    monkeypatch.setattr(tasks_v1, "force_demo", lambda _request: False)
    monkeypatch.setattr(tasks_v1.llm_config, "text_ready", lambda _cfg: True)
    resumed = client.post(root + "/retry", json={})
    assert resumed.json()["from_stage"] == "insight"
    trace = client.get(root + "/execution").json()
    assert trace["review"]["overall_status"] == "PASS"
    assert trace["review"]["audit_id"] != trace["audits"][0]["audit_id"]


def test_unverifiable_policy_and_user_evidence_require_recheck(client, monkeypatch):
    setup_agents(monkeypatch, original={"listing": "依据某法规第 808 条，商品可以销售"})
    task_id, root = create_run()
    trace = client.get(root + "/execution").json()
    assert trace["repairs"] == []
    assert trace["review"]["overall_status"] == "NEEDS_REVIEW"
    audit = trace["audits"][0]
    finding_id = next(item["finding_id"] for item in audit["findings"] if item["source"] == "listing")
    body = {"submission_id": str(uuid4()), "finding_id": finding_id,
            "action": "provide_evidence", "note": "供应商提交了文件，需要核实适用范围"}
    path = f"{root}/audits/{audit['audit_id']}/actions"
    saved = client.post(path, json=body)
    assert saved.status_code == 200 and saved.json()["action"]["verification_status"] == "unverified"
    assert client.post(path, json=body).json() == saved.json()
    assert client.post(path, json={**body, "note": "不同证据"}).status_code == 409
    assert client.post(path, json={**body, "overall_status": "PASS"}).status_code == 422
    assert client.post(root + "/export", json={"format": "md"}).status_code == 422
    assert client.patch(root + "/sections/listing", json={"content": GOOD["listing"]}).status_code == 200
    monkeypatch.setattr(compliance_v1, "force_demo", lambda _request: False)
    monkeypatch.setattr(compliance_v1.llm_config, "text_ready", lambda _cfg: True)
    def recheck(*_args, **kwargs):
        assert kwargs["review_context"]["human_evidence"][0]["note"] == body["note"]
        return [], VALID_RAW, {key: dict(value) for key, value in CHECKS.items()}

    monkeypatch.setattr(compliance, "compliance_check", recheck)
    assert client.post(root + "/compliance/recheck").status_code == 200
    updated = client.get(root + "/execution").json()
    assert updated["review"]["overall_status"] == "PASS"
    assert updated["audits"][-1]["phase"] == "human-recheck"
    assert len(updated["human_actions"]) == 1
    assert get_repository().get_current_version(task_id, "listing") == 2


def test_invalid_structured_findings_are_not_pass(client, monkeypatch):
    raw = json.dumps({"rows": [], "checks": CHECKS, "findings": [{
        "source": "product", "field": "容量", "category": "LOGIC", "severity": "HIGH",
        "original_content": "这段引用不存在", "problem": "参数矛盾", "recommended_fix": "比对原文",
    }]})
    setup_agents(monkeypatch, checker=lambda _listing: ([], raw))
    _, root = create_run()
    trace = client.get(root + "/execution").json()
    assert trace["review"]["overall_status"] == "NEEDS_REVIEW"
    assert trace["audits"][0]["findings"][0]["field"] == "audit_protocol"
    assert client.post(root + "/export", json={"format": "md"}).status_code == 422


def test_warning_is_disclosed_in_single_section_export(client, monkeypatch):
    raw = json.dumps({"rows": [], "checks": CHECKS, "findings": [{
        "source": "listing", "field": "规格展示", "category": "QUALITY", "severity": "LOW",
        "original_content": GOOD["listing"], "problem": "建议统一公制单位", "recommended_fix": "统一用毫升和克",
    }]}, ensure_ascii=False)
    setup_agents(monkeypatch, checker=lambda _listing: ([], raw))
    _, root = create_run()
    assert client.get(root + "/execution").json()["review"]["overall_status"] == "WARNING"
    report = client.post(root + "/export", json={"format": "md", "sections": ["listing"]})
    assert report.status_code == 200
    assert "建议统一公制单位" in report.text


def test_restore_records_new_content_version_for_recheck(client, monkeypatch):
    setup_agents(monkeypatch)
    task_id, root = create_run()
    assert client.patch(root + "/sections/listing", json={"content": "容量 500 mL"}).status_code == 200
    assert client.post(root + "/sections/listing/revisions/1/restore").status_code == 200
    assert get_repository().get_section_content_by_version(task_id, "listing", 3) == GOOD["listing"]
    assert client.post(root + "/export", json={"format": "md"}).status_code == 422


def test_provider_protocol_requires_findings_and_literal_json(monkeypatch):
    import app.agents.pipeline_agents as providers

    for raw in [json.dumps({"rows": [], "checks": CHECKS}), "开头解释" + VALID_RAW]:
        monkeypatch.setattr(providers, "call_llm", lambda *_a, **_k: raw)
        _, _, checks = compliance_check(INFO, GOOD["listing"], review_context=GOOD)
        assert all(item["status"] == "manual_review" for item in checks.values())
    _, checks = _parse_compliance_review(VALID_RAW, strict=True)
    assert all(item["status"] == "pass" for item in checks.values())
    assert independent_findings(INFO, GOOD) == []


def test_calculated_margin_checks_submitted_same_currency_costs():
    info = {**INFO, "params": INFO["params"] + "，售价 USD20，单位成本 USD10"}
    wrong = independent_findings(info, {**GOOD, "insight": "毛利率：80%"})
    issue = next(item for item in wrong if item["field"] == "gross_margin")
    assert issue["evidence"][0]["value"] == "50.00%"
    assert not independent_findings(info, {**GOOD, "insight": "毛利率：50%"})
    assert not independent_findings({**info, "params": INFO["params"] + "，售价 CAD20，单位成本 USD10"},
                                    {**GOOD, "insight": "毛利率：50%"})


def test_expired_run_recovers_and_running_run_is_not_repeated(client, monkeypatch):
    setup_agents(monkeypatch)
    task_id, root = create_run()
    repo = get_repository()
    task = repo.get_task(task_id)
    runs = task["result"]["agent_runs"]
    runs[-1].update(state="running", finished_at=None)
    setup_agents(monkeypatch)
    monkeypatch.setattr(tasks_v1, "force_demo", lambda _request: False)
    monkeypatch.setattr(tasks_v1.llm_config, "text_ready", lambda _cfg: True)
    repo.update_task(task_id, status="running", stage="compliance", agent_runs=runs,
                     _agent_lease={"id": "previous-worker", "expires_at": time.time() + 30})
    assert client.post(root + "/retry").status_code == 409
    repo.append_result(task_id, _agent_lease={"id": "previous-worker", "expires_at": time.time() - 1})
    assert client.get(root + "/execution").json()["recoverable"] is True
    recovered = client.post(root + "/retry")
    assert recovered.status_code == 200
    assert recovered.json()["from_stage"] == "compliance"
    trace = client.get(root + "/execution").json()
    assert trace["review"]["overall_status"] == "PASS"
    assert trace["runs"][-2]["state"] == "interrupted"
    assert [run["section"] for run in trace["runs"]].count("product") == 1


def test_create_submission_id_deduplicates_and_rejects_mismatch(client, monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    headers = {"Idempotency-Key": str(uuid4())}
    creation = client.post("/api/v1/tasks", json=INFO, headers=headers)
    duplicate = client.post("/api/v1/tasks", json=INFO, headers=headers)
    assert creation.status_code == duplicate.status_code == 200
    assert creation.json()["task"]["id"] == duplicate.json()["task"]["id"]
    assert len(get_repository().list_tasks()) == 1
    assert client.post("/api/v1/tasks", json={**INFO, "product": "新商品"}, headers=headers).status_code == 409


@pytest.mark.parametrize("sql", [False, True])
def test_recovery_claim_is_atomic_across_callers(tmp_path, sql):
    if sql:
        from app.storage.db import build_engine, init_db

        engine = build_engine("sqlite:///" + (tmp_path / "audits.db").as_posix())
        init_db(engine)
        repo = SqlRepository(engine=engine)
    else:
        repo = MemoryRepository()
    try:
        task_id = repo.create_task()
        lease = {"id": "previous-worker", "expires_at": time.time() - 10}
        repo.append_result(task_id, _agent_lease=lease)
        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(lambda _: repo.claim_report_retry(task_id, {"state": "stale", "checks": {}},
                expired_lease=lease, reservation={"id": str(uuid4()), "expires_at": time.time() + 600}), range(2)))
        assert claims.count(True) == 1
    finally:
        if sql:
            engine.dispose()


def test_public_recheck_distinguishes_version_rule_and_model(client, monkeypatch):
    setup_agents(monkeypatch)
    _, root = create_run()
    assert client.post(root + "/export", json={"format": "md"}).status_code == 200
    amended = GOOD["listing"] + "\n保冷 18 小时"
    assert client.patch(root + "/sections/listing", json={"content": amended}).status_code == 200
    stale = client.post(root + "/export", json={"format": "md"})
    assert stale.status_code == 422 and stale.json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"
    monkeypatch.setattr(compliance_v1, "force_demo", lambda _request: False)
    monkeypatch.setattr(compliance_v1.llm_config, "text_ready", lambda _cfg: True)

    def recheck(_info, listing, **_kwargs):
        observations = [] if listing == GOOD["listing"] else [{
            "source": "listing", "field": "卖点时长", "category": "FACTUAL", "severity": "HIGH",
            "original_content": "保冷 18 小时", "problem": "声称了未提交的时长", "recommended_fix": "删除数字",
        }]
        return [], json.dumps({"rows": [], "checks": CHECKS, "findings": observations}), {
            name: dict(check) for name, check in CHECKS.items()
        }

    monkeypatch.setattr(compliance, "compliance_check", recheck)
    assert client.post(root + "/compliance/recheck").status_code == 200
    trace = client.get(root + "/execution").json()
    latest = trace["audits"][-1]
    assert latest["source_versions"]["listing"] == 2
    assert {(item["origin"], item["quote"]) for item in latest["findings"]} == {
        ("rule", "保冷 18 小时"), ("model", "保冷 18 小时"),
    }
    blocked = client.post(root + "/export", json={"format": "md"})
    assert blocked.status_code == 422 and blocked.json()["error"]["code"] == "COMPLIANCE_RELEASE_NEEDS_REVIEW"

    assert client.patch(root + "/sections/listing", json={"content": GOOD["listing"]}).status_code == 200
    assert client.post(root + "/compliance/recheck").status_code == 200
    latest = client.get(root + "/execution").json()["audits"][-1]
    assert latest["source_versions"]["listing"] == 3
    assert latest["overall_status"] == "PASS"
    assert client.post(root + "/export", json={"format": "md"}).status_code == 200
