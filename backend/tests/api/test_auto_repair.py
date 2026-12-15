"""Phase 6b：Function Calling 路径的有界自动纠错（run_standalone_auto_repair 复用 pipeline 服务）。"""
import json

from app import auth
from app.domain import pipeline, tool_registry
from app.agents import pipeline_agents
from app.storage.repository import get_repository

SOURCES = ("product", "insight", "listing")
CHECKS = {name: {"status": "pass", "summary": "已比对提交资料"} for name in SOURCES}
RAW = json.dumps({"rows": [], "checks": CHECKS, "findings": []})
BAD = "316 不锈钢保温杯，容量 750 mL，双层隔热。"
GOOD = "316 不锈钢保温杯，容量 500 mL，双层隔热。"


def _setup(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("ar-owner", "ar-pass", role="user")["id"]
    assert client.post("/api/v1/auth/session", json={"username": "ar-owner", "password": "ar-pass"}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon",
                                 "params": "容量 500 mL"}, status="done")
    for section, text in (("product", "产品分析"), ("insight", "市场洞察"), ("listing", BAD)):
        repo.add_revision(task, section, text, "首次直出")
        repo.set_current_version(task, section, 1)
        repo.append_result(task, **{section: text})
    repo.update_task(task, compliance_review={"state": "stale", "checks": {}})

    def fake_check(info, listing, cfg=None, word_result=None, review_context=None):
        return [], RAW, {k: dict(v) for k, v in CHECKS.items()}

    monkeypatch.setattr(pipeline, "compliance_check", fake_check)
    ctx = {"owner": owner, "repo": repo, "task": repo.get_task(task), "project_id": task, "cfg": {},
           "confirmation_ok": True, "confirmation": "ar-token"}
    return task, repo, ctx


def test_auto_repair_fixes_conflict_saves_version_and_reaudits(client, monkeypatch):
    task, repo, ctx = _setup(client, monkeypatch)
    monkeypatch.setattr(pipeline, "repair_agent_output", lambda section, info, original, findings, upstream, cfg=None: GOOD)
    out = tool_registry.execute_tool("compliance_review", {}, ctx)
    assert out["status"] == "completed"
    auto = out["auto_fix"]
    assert auto["attempts"] == 1 and auto["events"][0]["state"] == "reviewed"
    assert auto["events"][0]["changed"] == ["listing"]
    assert repo.get_current_version(task, "listing") == 2
    assert repo.get_section_content_by_version(task, "listing", 2) == GOOD
    t = repo.get_task(task)
    repairs = t["result"]["agent_repairs"]
    assert repairs[0]["state"] == "reviewed" and repairs[0]["origin"] == "function_calling"
    assert repairs[0]["changes"][0]["from_version"] == 1 and repairs[0]["changes"][0]["to_version"] == 2
    assert repairs[0]["followup_audit_id"] == out["audit_id"]
    assert t["compliance_review"]["state"] == "current"


def test_auto_repair_unchanged_stops_without_repeat_calls(client, monkeypatch):
    task, repo, ctx = _setup(client, monkeypatch)
    calls = []
    def same(section, info, original, findings, upstream, cfg=None):
        calls.append(section)
        return original  # 无进展
    monkeypatch.setattr(pipeline, "repair_agent_output", same)
    out = tool_registry.execute_tool("compliance_review", {}, ctx)
    auto = out["auto_fix"]
    assert auto["attempts"] == 1 and auto["events"][0]["state"] == "unchanged"
    assert calls == ["listing"]
    assert out["audit_status"] in ("NEEDS_REVIEW", "BLOCKED", "WARNING")
    assert repo.get_current_version(task, "listing") == 1


def test_auto_repair_bounded_to_repair_budget(client, monkeypatch):
    task, repo, ctx = _setup(client, monkeypatch)
    calls = []
    def still_bad(section, info, original, findings, upstream, cfg=None):
        calls.append(section)
        return f"{original} 追加说明"  # 每次有变化但仍冲突
    monkeypatch.setattr(pipeline, "repair_agent_output", still_bad)
    out = tool_registry.execute_tool("compliance_review", {}, ctx)
    auto = out["auto_fix"]
    assert auto["attempts"] == 2 and auto["stopped"] == "REPAIR_LIMIT"
    assert len(calls) == 2
    assert repo.get_current_version(task, "listing") == 3
