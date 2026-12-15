"""3.0 Phase 4：Planner 步骤级状态视图 + 计划取消 / 重试（复用既有 planner 与任务接口）。

派生视图（不修改 planner 的存储结构、不建新的调度）：
- 状态枚举：`pending | running | awaiting_approval | completed | failed | cancelled`
- 预览后未执行：`approval_required=True` → 顶层 `awaiting_approval`，步骤 `pending`
- inspect 执行完成：全部步骤 `completed`
- report：`project.read` 完成；四个 Agent 步骤取 task.result.agent_runs 里该 section 最新一行的 state
  （completed / failed / running），没有记录 → pending
- 任务 `failed` → 顶层 `failed`；`agent_stops` 最后一条 reason=CANCELLED → `cancelled`
- 取消：沿用既有 `POST /api/v1/tasks/{id}/cancel`（带 run_id 的租约），不另建调度
- 重试：沿用既有 `POST /api/v1/tasks/{id}/retry`（失败段恢复 + 上游版本校验）
"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Request, Response

from ...domain.agent_audit import fingerprint
from . import planner_v1, tasks_v1
from ._access import require_task
from .errors import ApiError

router = APIRouter(prefix="/api/v1/agent/plans", tags=["agent-plan-steps"])

_AGENT_TOOLS = ("product", "insight", "listing", "compliance")
_RUN_STATE = {"completed": "completed", "failed": "failed", "running": "running"}


def _stops(task: dict) -> list:
    return ((task or {}).get("result") or {}).get("agent_stops") or []


def _cancelled(task: dict) -> bool:
    stops = _stops(task)
    return bool(stops) and isinstance(stops[-1], dict) and stops[-1].get("reason") == "CANCELLED"


def _trace_id(plan: dict, task: dict | None) -> str:
    if task is not None:
        return "tr-" + fingerprint([plan.get("task_id"), task.get("created")])[:16]
    return "tr-" + fingerprint(["plan", plan.get("plan_id")])[:16]


def _step_views(plan: dict, task: dict | None) -> list[dict]:
    plan_id = plan.get("plan_id")
    runs = ((task or {}).get("result") or {}).get("agent_runs") or []
    executed_done = plan.get("status") == "done"
    cancelled = bool(task) and _cancelled(task)
    steps = []
    for index, item in enumerate(plan.get("steps") or []):
        tool = item.get("tool")
        step_id = f"step-{index + 1}"
        view = {
            "step_id": step_id,
            "tool_call_id": "call-" + fingerprint([plan_id, step_id])[:16],
            "tool_name": tool, "label": item.get("label"),
            "dependencies": list(item.get("dependencies") or []),
            "approval_required": bool(item.get("approval_required")),
            "status": "pending", "attempt": 0, "phase": None,
            "started_at": None, "finished_at": None, "duration_ms": None,
            "error_code": "", "execution_id": None, "output_version": None,
            "result_reference": None,
        }
        if plan.get("mode") == "report" and tool in _AGENT_TOOLS and task is not None:
            run = next((r for r in reversed(runs) if isinstance(r, dict) and r.get("section") == tool), None)
            if run:
                view.update(
                    status=_RUN_STATE.get(run.get("state"), "pending"),
                    attempt=int(run.get("retry_count") or 0), phase=run.get("phase"),
                    started_at=run.get("started_at"), finished_at=run.get("finished_at"),
                    duration_ms=(int(round(run["duration"] * 1000))
                                 if isinstance(run.get("duration"), (int, float)) else None),
                    error_code=run.get("error_code") or "",
                    execution_id=run.get("execution_id"), output_version=run.get("output_version"),
                )
                if run.get("output_version") is not None:
                    view["result_reference"] = f"section:{tool}@{run.get('output_version')}"
        elif plan.get("mode") == "report" and tool == "project.read" and task is not None:
            view["status"] = "completed"
        elif executed_done:
            view["status"] = "completed"
        if cancelled and view["status"] in ("pending", "running", "failed"):
            view["status"] = "cancelled"
        steps.append(view)
    return steps


def _state(plan: dict, task: dict | None) -> str:
    if task is not None:
        status = task.get("status")
        if status == "running":
            return "running"
        if status == "done":
            return "completed"
        if status == "failed":
            return "cancelled" if _cancelled(task) else "failed"
    if plan.get("status") == "done":
        return "completed"
    if plan.get("approval_required"):
        return "awaiting_approval"
    return "pending"


@router.get("/{plan_id}/steps")
def plan_steps(plan_id: str, request: Request, response: Response):
    """步骤级状态（待审批 / 运行中 / 完成 / 失败 / 取消）。只读派生，不修改状态。"""
    _, _, plan = planner_v1.load(plan_id, request, response)
    task = require_task(request, plan["task_id"]) if plan.get("task_id") else None
    steps = _step_views(plan, task)
    state = _state(plan, task)
    response.headers["Cache-Control"] = "private, no-store"
    return {
        "plan_id": plan_id, "task_id": plan.get("task_id"), "trace_id": _trace_id(plan, task),
        "mode": plan.get("mode"), "plan_status": plan.get("status"), "state": state,
        "approval_required": bool(plan.get("approval_required")),
        "steps": steps,
        "counts": {name: sum(1 for s in steps if s["status"] == name)
                   for name in ("pending", "running", "completed", "failed", "cancelled")},
    }


@router.post("/{plan_id}/cancel")
def cancel_plan(plan_id: str, request: Request, response: Response):
    """取消正在运行的报告执行（复用既有 cancel_report / 租约校验）。"""
    _, _, plan = planner_v1.load(plan_id, request, response)
    task_id = plan.get("task_id")
    if not task_id:
        raise ApiError("PLAN_NOT_RUNNING", "计划尚未执行", 409)
    current = require_task(request, task_id)
    lease = (current.get("result") or {}).get("_agent_lease") or {}
    if current.get("status") != "running" or lease.get("kind") != "pipeline" or not isinstance(lease.get("id"), str):
        raise ApiError("PLAN_NOT_RUNNING", "计划没有正在运行的执行", 409)
    try:
        tasks_v1.cancel_report(task_id, tasks_v1.CancelReportRequest(run_id=lease["id"]), request)
    except ApiError as exc:
        raise ApiError("PLAN_NOT_RUNNING", "执行已结束或发生变化，请刷新后重试", 409) from exc
    return {"plan_id": plan_id, "task_id": task_id, "cancelled": True, "state": "cancelled"}


@router.post("/{plan_id}/retry")
def retry_plan(plan_id: str, request: Request, response: Response, background_tasks: BackgroundTasks):
    """合法重试：仅失败的任务可重试；复用既有 retry_task_v1（失败段恢复 + 上游版本校验）。"""
    _, _, plan = planner_v1.load(plan_id, request, response)
    task_id = plan.get("task_id")
    if not task_id:
        raise ApiError("PLAN_NOT_RETRYABLE", "计划尚未执行，无需重试", 409)
    current = require_task(request, task_id)
    if current.get("status") != "failed":
        raise ApiError("PLAN_NOT_RETRYABLE", "只有失败的任务可以重试", 409)
    result = tasks_v1.retry_task_v1(task_id, background_tasks, request)
    return {"plan_id": plan_id, "task_id": task_id, "retried": True, "result": result}
