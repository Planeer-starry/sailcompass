"""3.0 工具注册中心目录 + /api/v1/agent 计划别名（只读转发，不新增写路径）。"""
from app import auth
from app.domain import planner, tool_registry
from app.storage.repository import get_repository

URL = "/api/v1/planner"


def _login_user(client, monkeypatch, name="agent-user", password="agent-pass"):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    uid = auth.create_user(name, password, role="user")["id"]
    client.headers["Origin"] = "http://testserver"
    assert client.post("/api/v1/auth/session", json={"username": name, "password": password}).status_code == 200
    return uid


def test_tools_catalog_requires_login_and_is_honest(client, monkeypatch):
    assert client.get("/api/v1/agent/tools").status_code == 401
    _login_user(client, monkeypatch)
    resp = client.get("/api/v1/agent/tools")
    assert resp.status_code == 200
    body = resp.json()
    assert body["protocol"] == tool_registry.PROTOCOL
    tools = {row["tool_name"]: row for row in body["tools"]}
    required = {"tool_name", "display_name", "description", "input_schema", "output_schema",
                "required_permissions", "side_effect_level", "approval_required", "timeout_seconds",
                "estimated_cost", "enabled", "version"}
    assert required <= set(tools["project.read"])
    enabled = {name for name, row in tools.items() if row["enabled"]}
    # evidence.read 的 Function Calling 别名是 evidence_read（OpenAI 名称不允许点号）；目录里只保留一条
    expected = (set(planner.REGISTRY) | set(tool_registry.FC_TOOL_NAMES)) - {"evidence.read"}
    assert enabled == expected
    assert body["enabled"] == len(enabled)
    # 四 Agent 工具需要审批；读工具不需要
    assert tools["compliance"]["approval_required"] is True and tools["compliance"]["kind"] == "agent"
    assert tools["project.read"]["approval_required"] is False
    assert all(row["estimated_cost"] is None for row in tools.values())  # 未知成本不编造
    # 未接入的工具只能 disabled，且给原因
    assert tools["image.generate"]["enabled"] is False and tools["image.generate"]["unavailable_reason"]
    assert tools["report.export"]["enabled"] is False


def test_registry_argument_validation(client, monkeypatch):
    _login_user(client, monkeypatch)
    assert tool_registry.validate_arguments("project.read", {"source": "current_project"}) == []
    assert any("MISSING_ARGUMENT" in e for e in tool_registry.validate_arguments("project.read", {}))
    assert any("UNKNOWN_ARGUMENT" in e for e in tool_registry.validate_arguments("project.read", {"x": 1}))
    bad_source = tool_registry.validate_arguments("project.read", {"source": "other_project"})
    assert any("INVALID_ARGUMENT" in e for e in bad_source)
    assert any("UNKNOWN_TOOL" in e for e in tool_registry.validate_arguments("nope", {"source": "current_project"}))
    assert any("TOOL_DISABLED" in e for e in tool_registry.validate_arguments("image.generate", {}))
    assert tool_registry.get_tool("nope") is None


def test_agent_plan_alias_reuses_planner_and_is_owner_scoped(client, monkeypatch):
    owner = _login_user(client, monkeypatch)
    other = auth.create_user("agent-other", "other-pass", role="user")["id"]
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "旅行杯", "market": "美国", "platform": "Amazon"}, status="done")
    assert client.get(f"/api/v1/projects/{repo.create_task(other)}/memory").status_code == 404

    resp = client.post("/api/v1/agent/plans", json={"project_id": task, "intent": "查看市场"})
    assert resp.status_code == 200, resp.text
    plan = resp.json()
    assert [step["tool"] for step in plan["steps"]] == ["project.read", "market.read"]
    assert plan["mode"] == "inspect" and plan["confirmation"]
    assert client.get(f"/api/v1/agent/plans/{plan['plan_id']}").status_code == 200
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/execute",
                       json={"confirmation": "0" * 64}).status_code == 403
    run = client.post(f"/api/v1/agent/plans/{plan['plan_id']}/execute", json={"confirmation": plan["confirmation"]})
    assert run.status_code == 200 and run.json()["status"] == "done"
    assert client.get(f"/api/v1/agent/plans/{plan['plan_id']}").json()["status"] == "done"

    # 别的账号看不到这个计划
    client.post("/api/v1/auth/session", json={"username": "agent-other", "password": "other-pass"})
    assert client.get(f"/api/v1/agent/plans/{plan['plan_id']}").status_code == 404
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/execute",
                       json={"confirmation": plan["confirmation"]}).status_code == 404
