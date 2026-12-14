import pytest

from app.agents.pipeline_agents import _parse_compliance_review
from app.api.v1 import compliance_v1
from app.domain import compliance, pipeline
from app.domain.release_review import registry_evidence
from app.storage.repository import get_repository

SOURCES = ("product", "insight", "listing")
INFO = {"product": "便携水杯", "market": "加拿大", "platform": "Amazon"}


def seed(monkeypatch, *, insight="按材质和使用场景做定性判断", rows=None, checks=None, fail=None):
    repo = get_repository()
    task_id = repo.create_task()
    repo.update_task(task_id, info=INFO)
    monkeypatch.setattr(pipeline, "product_analysis", lambda *_a, **_kw: "产品：便携水杯")
    if fail:
        def fail_stage(*_a, **_kw):
            raise fail
        monkeypatch.setattr(pipeline, "market_insight", fail_stage)
    else:
        monkeypatch.setattr(pipeline, "market_insight", lambda *_a, **_kw: insight)
    monkeypatch.setattr(pipeline, "localize_listing", lambda *_a, **_kw: "适用于日常携带")
    checks = checks if checks is not None else {name: {"status": "pass", "summary": "与来源一致"} for name in SOURCES}
    monkeypatch.setattr(pipeline, "compliance_check", lambda *_a, **_kw: (rows or [], "{}", checks))
    monkeypatch.setattr(pipeline, "opportunity_score", lambda *_a, **_kw: None)
    pipeline.run_pipeline(task_id, INFO)
    return task_id


def test_release_allows_only_reviewed_content_and_reports_execution(client, monkeypatch):
    task = seed(monkeypatch)
    root = f"/api/v1/tasks/{task}"
    assert client.post(root + "/export", json={"format": "md"}).status_code == 200
    for path, body in [
        (root + "/export", {"format": "md", "contents": {"listing": "未核验文案"}}),
        (f"/api/export-pdf/{task}", {"contents": {"listing": "未核验文案"}}),
        (f"/api/export-docx/{task}", {"contents": {"listing": "未核验文案"}}),
    ]:
        assert client.post(path, json=body).json()["error"]["code"] == "COMPLIANCE_CONTENT_NOT_REVIEWED"
    trace = client.get(root + "/execution")
    assert trace.headers["cache-control"] == "private, no-store"
    assert [row["section"] for row in trace.json()["runs"]] == [*SOURCES, "compliance"]
    assert trace.json()["review"]["overall_status"] == "PASS"


@pytest.mark.parametrize("insight, dimension", [
    ("月销量为 120000 件", "data_reliability"),
    ("依据不存在的法规第 808 条确定可销售", "legal"),
])
def test_unverified_claims_block_export(client, monkeypatch, insight, dimension):
    task = seed(monkeypatch, insight=insight)
    root = f"/api/v1/tasks/{task}"
    gate = client.get(root + "/execution").json()["review"]
    assert gate["overall_status"] == "NEEDS_REVIEW"
    assert any(row["dimension"] == dimension and row["quote"] == insight for row in gate["findings"])
    assert client.post(root + "/export", json={"format": "md"}).status_code == 422


def test_confirming_red_row_cannot_release_copy(client, monkeypatch):
    row = {"item": "性能宣传冲突", "basis": "对照提交规格", "action": "按原始规格改写",
           "risk_level": "红", "need_verify": "否"}
    task = seed(monkeypatch, rows=[row])
    root = f"/api/v1/tasks/{task}"
    key = client.get(root).json()["task"]["compliance_rows"][0]["row_key"]
    assert client.patch(root + "/compliance/" + key, json={"status": "已确认"}).status_code == 200
    assert client.post(root + "/export", json={"format": "md"}).json()["error"]["code"] == "COMPLIANCE_RELEASE_BLOCKED"
    assert client.get(f"/api/export-pdf/{task}").status_code == 422


@pytest.mark.parametrize("raw", [
    "broken JSON",
    '{"checks":{"product":{"status":"pass","summary":"通过"}}}',
])
def test_malformed_review_remains_in_manual_review(client, monkeypatch, raw):
    _, checks = _parse_compliance_review(raw)
    task = seed(monkeypatch, checks=checks)
    gate = client.get(f"/api/v1/tasks/{task}/execution").json()["review"]
    assert gate["overall_status"] == "NEEDS_REVIEW"


def test_timeout_records_stage_and_can_resume_without_overwriting_history(client, monkeypatch):
    task = seed(monkeypatch, fail=TimeoutError("sensitive upstream context"))
    root = f"/api/v1/tasks/{task}"
    prior = client.get(root + "/execution").json()
    assert prior["status"] == "failed"
    assert prior["runs"][-1]["error_code"] == "TIMEOUT"
    assert "sensitive upstream context" not in str(client.get(root).json())
    monkeypatch.setattr(pipeline, "market_insight", lambda *_a, **_kw: "市场定性观察")
    pipeline.run_pipeline(task, INFO, from_stage="insight")
    after = client.get(root + "/execution").json()
    assert after["review"]["overall_status"] == "PASS"
    assert [run["section"] for run in after["runs"]].count("product") == 1


def test_incomplete_stage_stops_downstream(client, monkeypatch):
    task = seed(monkeypatch, insight=" ")
    trace = client.get(f"/api/v1/tasks/{task}/execution").json()
    assert trace["status"] == "failed"
    assert [row["section"] for row in trace["runs"]] == ["product", "insight"]


def test_interrupted_recheck_never_releases_revised_content(client, monkeypatch):
    task = seed(monkeypatch)
    root = f"/api/v1/tasks/{task}"
    assert client.patch(root + "/sections/listing", json={"content": "修改后的有效文案"}).status_code == 200
    monkeypatch.setattr(compliance_v1, "force_demo", lambda _request: False)
    monkeypatch.setattr(compliance_v1.llm_config, "text_ready", lambda _cfg: True)

    def interrupted(*_args, **_kwargs):
        raise TimeoutError("provider internal trace")

    monkeypatch.setattr(compliance, "compliance_check", interrupted)
    assert client.post(root + "/compliance/recheck").status_code == 500
    assert client.post(root + "/export", json={"format": "md"}).json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"
    verified = {name: {"status": "pass", "summary": "资料一致"} for name in SOURCES}
    monkeypatch.setattr(compliance, "compliance_check", lambda *_args, **_kwargs: ([], "{}", verified))
    assert client.post(root + "/compliance/recheck").status_code == 200
    report = client.post(root + "/export", json={"format": "md"})
    assert report.status_code == 200 and "修改后的有效文案" in report.text


def test_rule_evidence_excludes_unverified_other_market_and_non_http_sources():
    rule = {"id": "rule-a", "value": "term", "verified": True, "market": "加拿大", "platform": "Amazon",
            "source_url": "https://example.test/rule", "verified_at": 1797040000}
    sources = registry_evidence([
        rule,
        {**rule, "id": "unverified", "verified": False},
        {**rule, "id": "other-market", "market": "英国"},
        {**rule, "id": "bad", "source_url": "javascript:bad"},
    ], INFO, {"hits": [{"word": "term"}]})
    assert [item["rule_id"] for item in sources] == [rule["id"]]
