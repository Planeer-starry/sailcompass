"""3.0 Phase 4 只读观测：trace / findings / corrections / tool-calls / project context。"""
from app import auth
from app.storage.repository import get_repository

RUNS = [
    {"run_id": "r1", "execution_id": "e1", "section": "product", "agent_id": "agent_1",
     "agent_name": "产品分析", "state": "completed", "phase": "generate", "retry_count": 0,
     "started_at": 100.0, "finished_at": 101.5, "duration": 1.5, "input_versions": {},
     "output_version": 1, "demo": True},
    {"run_id": "r1", "execution_id": "e2", "section": "listing", "agent_id": "agent_3",
     "agent_name": "Listing 优化", "state": "failed", "phase": "repair", "retry_count": 1,
     "started_at": 200.0, "finished_at": 201.0, "duration": 1.0, "error_code": "REPAIR_FAILED"},
]
AUDITS = [{
    "audit_id": "a1", "audit_version": 1, "phase": "initial", "overall_status": "BLOCKED",
    "source_versions": {"product": 1, "insight": 1, "listing": 1},
    "findings": [{
        "finding_id": "f1", "source": "listing", "source_agent": "agent_3", "category": "COMPLIANCE",
        "severity": "HIGH", "status": "BLOCKED", "confidence": "UNVERIFIED",
        "recommended_fix": "删除未经证实的认证声明", "auto_fixable": True,
        "requires_human_review": False, "evidence": [{"data_type": "RULE_CHECK", "value": "x"}],
        "original_content": "FDA-approved",
    }],
}]
REPAIRS = [{"attempt": 1, "audit_id": "a1", "state": "reviewed", "sections": ["listing"],
            "changes": [{"section": "listing", "from_version": 1, "to_version": 2}],
            "followup_audit_id": "a2"}]


def _setup(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("trace-owner", "trace-pass", role="user")["id"]
    other = auth.create_user("trace-other", "trace-pass", role="user")["id"]
    assert client.post("/api/v1/auth/session",
                       json={"username": "trace-owner", "password": "trace-pass"}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "保温杯", "market": "美国", "platform": "Amazon"}, status="done")
    repo.append_result(task, agent_runs=RUNS, agent_audits=AUDITS, agent_repairs=REPAIRS)
    return task, owner, other, repo


def test_trace_steps_findings_and_corrections(client, monkeypatch):
    task, _, _, _ = _setup(client, monkeypatch)
    base = f"/api/v1/agent/tasks/{task}"
    trace = client.get(base + "/trace").json()
    assert trace["task_id"] == task and trace["trace_id"].startswith("tr-")
    assert trace["status"] == "done"
    assert len(trace["steps"]) == 2 and len(trace["tool_calls"]) == 2
    first = trace["steps"][0]
    assert first["step_id"] == "e1" and first["tool_call_id"] == "e1" and first["tool_name"] == "product"
    assert first["status"] == "completed" and first["duration_ms"] == 1500
    assert first["result_reference"] == "section:product@1"
    second = trace["steps"][1]
    assert second["status"] == "failed" and second["error_code"] == "REPAIR_FAILED" and second["attempt"] == 1
    assert trace["latest_audit_id"] == "a1" and len(trace["corrections"]) == 1

    found = client.get(base + "/findings").json()
    assert found["audit_id"] == "a1" and found["overall_status"] == "BLOCKED" and found["count"] == 1
    item = found["findings"][0]
    assert item["problem_type"] == "COMPLIANCE" and item["source_section"] == "listing"
    assert item["source_version"] == 1 and item["source_agent"] == "agent_3"
    assert item["correction_suggestion"] == "删除未经证实的认证声明"
    assert item["auto_fix_allowed"] is True and item["human_review_required"] is False
    assert len(item["evidence_ids"]) == 1 and item["evidence_ids"][0].startswith("ev-")

    corrections = client.get(base + "/corrections").json()
    assert corrections["count"] == 1 and corrections["repairs"][0]["state"] == "reviewed"
    assert corrections["repair_limit"] >= 0

    calls = client.get(base + "/tool-calls").json()
    assert calls["count"] == 2 and calls["tool_calls"][0]["tool_name"] == "product"
    assert calls["tool_calls"][0]["kind"] == "agent"


def test_trace_endpoints_require_login_and_owner(client, monkeypatch):
    task, _, _, _ = _setup(client, monkeypatch)
    for path in (f"/api/v1/agent/tasks/{task}/trace", f"/api/v1/agent/tasks/{task}/findings",
                 f"/api/v1/agent/tasks/{task}/corrections", f"/api/v1/agent/tasks/{task}/tool-calls",
                 f"/api/v1/projects/{task}/context"):
        client.cookies.clear()
        assert client.get(path).status_code == 401
        client.post("/api/v1/auth/session", json={"username": "trace-owner", "password": "trace-pass"})
        assert client.get(path).status_code == 200
    client.post("/api/v1/auth/session", json={"username": "trace-other", "password": "trace-pass"})
    for path in (f"/api/v1/agent/tasks/{task}/trace", f"/api/v1/agent/tasks/{task}/findings",
                 f"/api/v1/agent/tasks/{task}/corrections", f"/api/v1/agent/tasks/{task}/tool-calls",
                 f"/api/v1/projects/{task}/context"):
        assert client.get(path).status_code == 404


def test_project_context_aggregates_real_data(client, monkeypatch):
    task, _, _, repo = _setup(client, monkeypatch)
    ctx = client.get(f"/api/v1/projects/{task}/context").json()
    assert ctx["project_id"] == task and ctx["user_input"]["product"] == "保温杯"
    assert ctx["user_input"]["market"] == "美国"
    assert ctx["report"]["status"] == "done" and ctx["report"]["audit_status"] == "BLOCKED"
    assert ctx["report"]["findings_count"] == 1 and ctx["report"]["auto_fixable_count"] == 1
    assert ctx["assets"]["images"] == 0 and ctx["assets"]["documents"] == 0
    assert any(e["source"] == "user_input" for e in ctx["memory"]["entries"])
    assert ctx["memory"]["counts"]["total"] >= 1
    assert all("field" in s and "type" in s for s in ctx["sources"])
    # 没有审查记录的任务应是「未知」而不是 0 风险
    empty = repo.create_task(owner_id=client.get("/api/v1/auth/session").json()["user"]["id"])
    ctx2 = client.get(f"/api/v1/projects/{empty}/context").json()
    assert ctx2["report"]["audit_status"] is None and ctx2["report"]["review_state"] == "pending"
    assert client.get(f"/api/v1/agent/tasks/{empty}/findings").json()["audit_id"] is None
