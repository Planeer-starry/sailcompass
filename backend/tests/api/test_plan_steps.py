"""Phase 4：计划步骤级状态视图 + 计划取消 / 重试（复用既有 planner 与任务接口）。"""
import time

import pytest

from app import auth
from app.domain import pipeline
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository, set_repository


@pytest.fixture(params=["memory", "sql"])
def project(client, request, tmp_path, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    if request.param == "sql":
        set_repository(SqlRepository(build_engine(f"sqlite:///{tmp_path / 'plan.db'}")))
    client.headers["Origin"] = "http://testserver"
    owner = auth.create_user("plan-owner", "plan-pass", role="user")["id"]
    other = auth.create_user("plan-other", "plan-pass", role="user")["id"]
    login = client.post("/api/v1/auth/session", json={"username": "plan-owner", "password": "plan-pass"})
    assert login.status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "保温杯", "market": "美国", "platform": "Amazon"}, status="done")
    return task, repo, owner, other


def _propose(client, project_id, intent):
    action = "/api/v1/agent/plans"
    response = client.post(action, json={"project_id": project_id, "intent": intent})
    assert response.status_code == 200, response.text
    plan = response.json()
    return plan, {"confirmation": plan["confirmation"]}


def test_inspect_plan_steps_lifecycle(client, project):
    task, _, _, _ = project
    plan, token = _propose(client, task, "查看市场")
    steps_url = f"/api/v1/agent/plans/{plan['plan_id']}/steps"
    before = client.get(steps_url).json()
    assert before["state"] == "pending" and before["trace_id"].startswith("tr-")
    assert [s["tool_name"] for s in before["steps"]] == ["project.read", "market.read"]
    assert all(s["status"] == "pending" for s in before["steps"])
    assert before["steps"][0]["step_id"] == "step-1" and before["steps"][0]["tool_call_id"].startswith("call-")

    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/execute", json=token).status_code == 200
    after = client.get(steps_url).json()
    assert after["state"] == "completed" and after["counts"]["completed"] == 2
    assert all(s["status"] == "completed" for s in after["steps"])


def test_report_plan_awaits_approval_then_completes(client, project, monkeypatch):
    task, _, _, _ = project
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    plan, token = _propose(client, task, "生成美国市场 Listing 并审查")
    steps_url = f"/api/v1/agent/plans/{plan['plan_id']}/steps"
    waiting = client.get(steps_url).json()
    assert waiting["state"] == "awaiting_approval" and waiting["approval_required"] is True
    assert waiting["counts"]["pending"] == 5
    assert waiting["task_id"] is None

    run = client.post(f"/api/v1/agent/plans/{plan['plan_id']}/execute", json=token)
    assert run.status_code == 200, run.text
    done = client.get(steps_url).json()
    assert done["state"] == "completed" and done["task_id"] == run.json()["task_id"]
    assert [s["tool_name"] for s in done["steps"]] == [
        "project.read", "product", "insight", "listing", "compliance"]
    assert done["counts"]["completed"] == 5
    assert done["steps"][0]["status"] == "completed"
    assert done["steps"][1]["output_version"] == 1
    assert done["steps"][1]["result_reference"].startswith("section:product@")
    assert done["steps"][1]["duration_ms"] is not None

    # 已完成 → 取消/重试都拒绝
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/cancel").status_code == 409
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/retry").status_code == 409


def test_cancel_running_plan_and_retry_failed(client, project, monkeypatch):
    task, repo, _, _ = project
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    plan, token = _propose(client, task, "生成美国市场 Listing 并审查")
    plan_id = plan["plan_id"]
    run = client.post(f"/api/v1/agent/plans/{plan_id}/execute", json=token)
    task_id = run.json()["task_id"]

    # 模拟仍在运行且有租约（TestClient 会同步跑完后台任务，这里恢复为运行态用于验证取消路径）
    repo.update_task(task_id, status="running")
    repo.append_result(task_id, _agent_lease={"id": "a" * 32, "kind": "pipeline", "expires_at": time.time() + 300})
    cancelled = client.post(f"/api/v1/agent/plans/{plan_id}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["cancelled"] is True
    assert repo.get_task(task_id)["status"] == "failed"

    view = client.get(f"/api/v1/agent/plans/{plan_id}/steps").json()
    assert view["state"] == "cancelled"

    retried = client.post(f"/api/v1/agent/plans/{plan_id}/retry")
    assert retried.status_code == 200, retried.text
    assert retried.json()["retried"] is True
    assert repo.get_task(task_id)["status"] == "done"


def test_steps_owner_isolation_and_login(client, project):
    task, _, _, _ = project
    plan, _ = _propose(client, task, "查看市场")
    url = f"/api/v1/agent/plans/{plan['plan_id']}/steps"
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/cancel").status_code == 401
    client.post("/api/v1/auth/session", json={"username": "plan-other", "password": "plan-pass"})
    assert client.get(url).status_code == 404
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/cancel").status_code == 404
    assert client.post(f"/api/v1/agent/plans/{plan['plan_id']}/retry").status_code == 404
