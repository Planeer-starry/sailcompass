"""Phase 5a-2c：compliance_review 工具（复用 run_standalone_audit → 独立审查 + 快照）。"""
import json

from app import auth
from app.domain import pipeline, plan_limits, tool_registry
from app.storage.repository import get_repository

SOURCES = ("product", "insight", "listing")
CHECKS = {name: {"status": "pass", "summary": "已比对提交资料"} for name in SOURCES}
VALID_RAW = json.dumps({"rows": [], "checks": CHECKS, "findings": []})


def _setup(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("cr-owner", "cr-pass", role="user")["id"]
    other = auth.create_user("cr-other", "cr-pass", role="user")["id"]
    assert client.post("/api/v1/auth/session",
                       json={"username": "cr-owner", "password": "cr-pass"}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon"},
                     status="done")
    for section, text in (("product", "产品分析正文"), ("insight", "市场洞察正文"), ("listing", "Listing 正文")):
        repo.add_revision(task, section, text, "首次直出")
        repo.set_current_version(task, section, 1)
        repo.append_result(task, **{section: text})
    repo.update_task(task, compliance_review={"state": "stale", "checks": {}})

    def fake_check(info, listing, cfg=None, word_result=None, review_context=None):
        return [], VALID_RAW, {k: dict(v) for k, v in CHECKS.items()}

    monkeypatch.setattr(pipeline, "compliance_check", fake_check)
    ctx = {"owner": owner, "other": other, "repo": repo, "task": repo.get_task(task), "project_id": task,
           "cfg": {"api_key": "k", "base_url": "http://x", "text_model": "m"}, "confirmation_ok": True,
           "confirmation": "tok-cr"}
    return task, owner, other, repo, ctx


def test_compliance_review_registered():
    assert "compliance_review" in tool_registry.FC_TOOL_NAMES
    spec = tool_registry.get_tool("compliance_review")
    assert spec["enabled"] and spec["exposed_to_fc"] and spec["side_effect_level"] == "generate"
    assert spec["approval_required"] is True
    assert "compliance_review" in {t["function"]["name"] for t in tool_registry.openai_tools()}
    # 与 compliance_risk_query 区分：一个执行审查，一个只读查询
    assert tool_registry.get_tool("compliance_risk_query")["side_effect_level"] == "none"


def test_requires_confirmation(client, monkeypatch):
    _task, _owner, _other, _repo, ctx = _setup(client, monkeypatch)
    try:
        tool_registry.execute_tool("compliance_review", {}, {**ctx, "confirmation_ok": False})
        raise AssertionError("should require confirmation")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "CONFIRMATION_REQUIRED"


def test_compliance_review_runs_and_saves_snapshot(client, monkeypatch):
    task, owner, _other, repo, ctx = _setup(client, monkeypatch)
    before = plan_limits.usage(owner, repo=repo)["analyses_this_month"]
    out = tool_registry.execute_tool("compliance_review", {}, ctx)
    assert out["status"] == "completed" and out["tool"] == "compliance_review"
    assert out["review_state"] == "current" and out["audit_id"]
    assert out["source_versions"] == {"product": 1, "insight": 1, "listing": 1}
    assert out["result_reference"] == "audit:" + out["audit_id"]
    assert out["quota_settled"] is True
    assert plan_limits.usage(owner, repo=repo)["analyses_this_month"] == before + 1
    t = repo.get_task(task)
    assert t["compliance_review"]["state"] == "current"
    audits = t["result"].get("agent_audits") or []
    assert audits and audits[-1]["audit_id"] == out["audit_id"]
    assert audits[-1]["overall_status"] == out["audit_status"]
    assert repo.get_current_version(task, "compliance") == 1
    snaps = repo.list_compliance_snapshots(task)
    assert snaps

    # 同版本重放 → 幂等，不重复扣费
    replay = tool_registry.execute_tool("compliance_review", {}, ctx)
    assert replay.get("idempotent_replay") is True
    assert plan_limits.usage(owner, repo=repo)["analyses_this_month"] == before + 1


def test_audit_stale_when_version_changes_mid_review(client, monkeypatch):
    task, _owner, _other, repo, ctx = _setup(client, monkeypatch)
    def racy_check(info, listing, cfg=None, word_result=None, review_context=None):
        repo.add_revision(task, "listing", "并发修改的 Listing", "并发修改")
        repo.set_current_version(task, "listing", 2)
        return [], VALID_RAW, {k: dict(v) for k, v in CHECKS.items()}
    monkeypatch.setattr(pipeline, "compliance_check", racy_check)
    try:
        tool_registry.execute_tool("compliance_review", {}, ctx)
        raise AssertionError("should detect concurrent version change")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "AUDIT_STALE"
    t = repo.get_task(task)
    assert t["compliance_review"]["state"] == "stale"  # 旧版本审查不当 current


def test_missing_content_rejected(client, monkeypatch):
    task, _owner, _other, repo, ctx = _setup(client, monkeypatch)
    empty = repo.create_task(owner_id=ctx["owner"])
    repo.update_task(empty, info={"product": "空项目"})
    out = tool_registry.execute_tool
    try:
        out("compliance_review", {}, {**ctx, "task": repo.get_task(empty), "project_id": empty,
                                      "confirmation": "tok-empty"})
        raise AssertionError("missing content should raise")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "AUDIT_STALE"
