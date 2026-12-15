"""P0-2：run_standalone_audit 将真实检索证据注入 compliance_check 的 review_context 并保存引用。"""
import json
import time

from app import auth
from app.domain import pipeline
from app.storage.repository import get_repository

SOURCES = ("product", "insight", "listing")
CHECKS = {name: {"status": "pass", "summary": "ok"} for name in SOURCES}
RAW = json.dumps({"rows": [], "checks": CHECKS, "findings": []})


def _setup(monkeypatch):
    repo = get_repository()
    owner = auth.create_user("ev-owner", "ev-pass", role="user")["id"]
    task = repo.create_task(owner_id=owner)
    info = {"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon",
            "params": "容量 500 mL，316 不锈钢"}
    repo.update_task(task, info=info, status="done")
    for sec, text in (("product", "产品分析"), ("insight", "市场洞察"), ("listing", "Listing 容量 500 mL")):
        repo.add_revision(task, sec, text, "首次直出")
        repo.set_current_version(task, sec, 1)
        repo.append_result(task, **{sec: text})
    repo.update_task(task, compliance_review={"state": "stale", "checks": {}})
    captured = {}

    def fake_check(info_, listing, cfg=None, word_result=None, review_context=None):
        captured["context"] = review_context
        return [], RAW, {k: dict(v) for k, v in CHECKS.items()}

    monkeypatch.setattr(pipeline, "compliance_check", fake_check)
    return repo, owner, task, info, captured


def test_evidence_injected_into_review_context_and_saved(monkeypatch):
    repo, owner, task, info, captured = _setup(monkeypatch)
    repo.selection.put(owner, "project/" + task, "document/d1", {
        "task_id": task, "kind": "document", "label": "spec.csv", "created": time.time(),
        "data": {"id": "d1", "name": "spec.csv", "text": "容量 500 mL 316 不锈钢 保温 6 小时"}})
    pipeline.run_standalone_audit(task, info, {}, phase="initial")
    ctx = captured["context"]
    assert ctx and ctx.get("evidence"), "证据应注入 compliance_check 的 review_context"
    cite = ctx["evidence"][0]
    assert "500" in cite.get("excerpt", "") and cite.get("source_type") in ("user_document", "user_input")
    assert {"document_id", "chunk_id", "version"} <= set(cite)
    saved = (repo.get_task(task)["result"].get("review_sources") or {})
    assert saved.get("citations") and saved.get("evidence_status") == "ok"


def test_no_evidence_marked_explicitly(monkeypatch):
    repo, owner, task, info, captured = _setup(monkeypatch)
    empty_info = {"product": "", "params": "", "selling_points": ""}
    pipeline.run_standalone_audit(task, empty_info, {}, phase="initial")
    assert captured["context"].get("evidence") in ([], None)
    saved = (repo.get_task(task)["result"].get("review_sources") or {})
    assert saved.get("citations") == [] and saved.get("evidence_status") == "no_evidence"
