"""Phase 5a：统一 Tool Registry（唯一工具定义来源）+ evidence.read 适配。"""
import time

from app import auth
from app.domain import function_calling, tool_registry
from app.storage.repository import get_repository

FC = {"read_product_context", "inventory_coverage", "compliance_risk_query", "evidence_read",
      "listing_generate", "compliance_review"}


def _setup(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("ur-owner", "ur-pass", role="user")["id"]
    other = auth.create_user("ur-other", "ur-pass", role="user")["id"]
    assert client.post("/api/v1/auth/session",
                       json={"username": "ur-owner", "password": "ur-pass"}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon",
                                 "params": "容量 500 mL", "selling_points": "双层隔热"}, status="done")
    row = repo.get_task(task)
    ctx = {"owner": owner, "other": other, "task": row, "repo": repo, "project_id": task}
    return task, owner, other, repo, ctx


def test_single_source_of_truth_for_fc_and_registry(client, monkeypatch):
    _setup(client, monkeypatch)
    assert tool_registry.FC_TOOL_NAMES == FC
    exported = tool_registry.openai_tools()
    assert {t["function"]["name"] for t in exported} == FC
    assert function_calling.TOOL_SPECS == exported            # 同一份，不再是第二套定义
    assert set(function_calling.TOOL_NAMES) == FC
    for item in exported:
        name = item["function"]["name"]
        spec = tool_registry.get_tool(name)
        assert spec["exposed_to_fc"] is True and spec["enabled"] is True
        assert item["function"]["parameters"] == spec["input_schema"]
        assert item["function"]["description"] == spec["description"]
    # planner 工具仍在目录里但不对模型暴露为 FC 工具
    project = tool_registry.get_tool("project.read")
    assert project["exposed_to_fc"] is False and project["enabled"] is True
    assert client.get("/api/v1/agent/tools").json()["fc_tools"] == sorted(FC)


def test_original_three_tools_still_work(client, monkeypatch):
    _task, _owner, _other, _repo, ctx = _setup(client, monkeypatch)
    assert tool_registry.execute_tool("read_product_context", {}, ctx)["product"] == "316 不锈钢保温杯"
    days = tool_registry.execute_tool("inventory_coverage", {"on_hand": 100, "daily_sales": 20}, ctx)
    assert days["coverage_days"] == 5.0
    zero = tool_registry.execute_tool("inventory_coverage", {"on_hand": 1, "daily_sales": 0}, ctx)
    assert zero["status"] == "insufficient_data"
    risk = tool_registry.execute_tool("compliance_risk_query", {}, ctx)
    assert risk["audit_status"] is None and risk["findings_count"] == 0
    # 非法工具 / 非法参数
    for bad in ("drop_table", "project.read"):
        try:
            tool_registry.execute_tool(bad, {}, ctx)
            raise AssertionError("should reject")
        except tool_registry.ToolCallError as exc:
            assert exc.code == "TOOL_NOT_ALLOWED"
    try:
        tool_registry.execute_tool("inventory_coverage", {"on_hand": -1, "daily_sales": 2}, ctx)
        raise AssertionError("should reject")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "INVALID_ARGUMENT"


def test_evidence_read_returns_real_citations_and_is_owner_scoped(client, monkeypatch):
    task, owner, other, repo, ctx = _setup(client, monkeypatch)
    repo.selection.put(owner, "project/" + task, "document/d1", {
        "task_id": task, "kind": "document", "label": "spec.csv", "created": time.time(),
        "data": {"id": "d1", "name": "spec.csv", "text": "容量,520ml保温 304不锈钢"}})
    out = tool_registry.execute_tool("evidence_read", {"query": "容量 保温"}, ctx)
    assert out["retrieval"] == "keyword_extractive" and out["status"] == "ok" and out["count"] >= 1
    hit = out["citations"][0]
    assert "520ml" in hit["excerpt"] and hit["source_type"] in ("user_document", "user_input", "registry_reference")
    assert {"document_id", "chunk_id", "version", "project_id"} <= set(hit)
    # 无匹配 → 明确空结果，不编造引用
    empty = tool_registry.execute_tool("evidence_read", {"query": "zzzzqqqq"}, ctx)
    assert empty["status"] == "empty" and empty["citations"] == []
    # 跨账号：ctx.owner 换成 other（任务仍属 owner）→ 归属校验拒绝
    try:
        tool_registry.execute_tool("evidence_read", {"query": "容量"}, {**ctx, "owner": other})
        raise AssertionError("should reject other owner")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "PROJECT_SCOPE"
    # 非法 query
    try:
        tool_registry.execute_tool("evidence_read", {"query": "   "}, ctx)
        raise AssertionError("should reject empty query")
    except tool_registry.ToolCallError as exc:
        assert exc.code == "INVALID_ARGUMENT"


def test_fc_loop_can_call_evidence_read(client, monkeypatch):
    """假模型：第一轮 evidence.read，第二轮最终回答；验证 tools 里含 evidence.read 的 Schema。"""
    from types import SimpleNamespace

    from app.agents import llm_config

    task, owner, _other, repo, ctx = _setup(client, monkeypatch)
    repo.selection.put(owner, "project/" + task, "document/d1", {
        "task_id": task, "kind": "document", "label": "spec.csv", "created": time.time(),
        "data": {"id": "d1", "name": "spec.csv", "text": "容量 500 mL 保温 12 小时"}})
    calls = [SimpleNamespace(id="c1", function=SimpleNamespace(name="evidence_read", arguments='{"query":"容量"}'))]
    responses = [SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="", tool_calls=calls))]),
                 SimpleNamespace(choices=[SimpleNamespace(
                     message=SimpleNamespace(content="依据见 spec.csv", tool_calls=None))])]

    class FakeClient:
        def __init__(self):
            self.requests = []
            outer = self

            class Completions:
                def create(self, **kw):
                    outer.requests.append(kw)
                    return responses.pop(0)
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setattr(llm_config, "text_ready", lambda cfg: True)
    fake = FakeClient()
    result = function_calling.run_tool_loop({"text_model": "m", "api_key": "k", "base_url": "http://x"},
                                            [{"role": "user", "content": "查证据"}], ctx, client=fake)
    assert result["final_text"] == "依据见 spec.csv"
    record = result["tool_calls"][0]
    assert record["tool_name"] == "evidence_read" and record["status"] == "completed"
    assert "citations" in record["result"] and record["result"]["count"] >= 1
    names = {t["function"]["name"] for t in fake.requests[0]["tools"]}
    assert names == FC
