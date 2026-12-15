"""3.0 Phase 4：Agent 执行链路只读观测 + 商品统一上下文（后端）。

只读接口（不写任何业务状态），复用既有数据：
- 任务执行记录 task.result.agent_runs（每行一次 Agent 执行尝试）
- 审查快照 task.result.agent_audits（独立审查 findings / 版本）
- 定向修订 task.result.agent_repairs
- 项目文件 projects_v1.project_files（images/brand/operations/documents/…）
- 商品长期记忆 project_memory.snapshot

权限：与 /api/v1/planner 一致——登录用户且 task.owner_id == 当前账号，否则 404。
"""
from __future__ import annotations

from fastapi import APIRouter, Request, Response

from ...domain import project_memory
from ...domain.agent_audit import fingerprint
from ...storage.repository import get_repository
from ._access import require_task
from .errors import ApiError
from .projects_v1 import _owner, project_files

router = APIRouter(prefix="/api/v1", tags=["agent-trace"])


def _owned(request: Request, response: Response, task_id: str) -> tuple[str, dict]:
    owner = _owner(request)
    task = require_task(request, task_id)
    if task.get("owner_id") != owner:
        raise ApiError("NOT_FOUND", "任务不存在", 404)
    response.headers["Cache-Control"] = "private, no-store"
    return owner, task


def _trace_id(task_id: str, task: dict) -> str:
    return "tr-" + fingerprint([task_id, task.get("created")])[:16]


def _steps(task: dict) -> list[dict]:
    """把 task.result.agent_runs 归一成步骤（每次执行尝试一行，含重试次数）。"""
    runs = (task.get("result") or {}).get("agent_runs") or []
    steps = []
    for index, run in enumerate(runs):
        if not isinstance(run, dict):
            continue
        started = run.get("started_at")
        finished = run.get("finished_at")
        duration = run.get("duration")
        steps.append({
            "step_id": str(run.get("execution_id") or f"step-{index}"),
            "tool_call_id": str(run.get("execution_id") or f"call-{index}"),
            "tool_name": run.get("section"),
            "agent_id": run.get("agent_id"),
            "agent_name": run.get("agent_name"),
            "phase": run.get("phase"),
            "status": run.get("state"),                 # running / completed / failed
            "attempt": int(run.get("retry_count") or 0),
            "execution_id": run.get("execution_id"),
            "run_id": run.get("run_id"),
            "started_at": started, "finished_at": finished,
            "duration_ms": int(round(duration * 1000)) if isinstance(duration, (int, float)) else None,
            "error_code": run.get("error_code") or "",
            "input_versions": run.get("input_versions") or {},
            "output_version": run.get("output_version"),
            "demo": run.get("demo"),
            "result_reference": (f"section:{run.get('section')}@{run.get('output_version')}"
                                 if run.get("output_version") is not None else None),
        })
    return steps


def _tool_calls(task: dict) -> list[dict]:
    """把每次 Agent 执行记为一次工具调用（受限计划器的读取步骤目前不落调用记录）。"""
    rows = []
    for step in _steps(task):
        rows.append({
            "tool_call_id": step["tool_call_id"], "tool_name": step["tool_name"], "kind": "agent",
            "agent_name": step["agent_name"], "phase": step["phase"], "status": step["status"],
            "attempt": step["attempt"], "started_at": step["started_at"], "finished_at": step["finished_at"],
            "duration_ms": step["duration_ms"], "error_code": step["error_code"],
            "result_reference": step["result_reference"],
        })
    return rows


def _findings(task: dict) -> tuple[dict | None, list[dict]]:
    """把最新一次独立审查的 findings 映射成结构化问题（保留原字段，补 Phase 4 命名）。"""
    audits = [a for a in ((task.get("result") or {}).get("agent_audits") or []) if isinstance(a, dict)]
    if not audits:
        return None, []
    audit = audits[-1]
    versions = audit.get("source_versions") or {}
    rows = []
    for item in audit.get("findings") or []:
        if not isinstance(item, dict):
            continue
        section = item.get("source")
        evidence = item.get("evidence") if isinstance(item.get("evidence"), list) else []
        finding_id = str(item.get("finding_id") or "")
        rows.append({
            **item,
            "finding_id": finding_id,
            "source_agent": item.get("source_agent"),
            "source_section": section,
            "source_version": versions.get(section) if section in versions else None,
            "problem_type": item.get("category"),
            "severity": item.get("severity"),
            "evidence_ids": [f"ev-{fingerprint([finding_id, index])[:12]}" for index in range(len(evidence))],
            "correction_suggestion": item.get("recommended_fix") or item.get("action") or "",
            "auto_fix_allowed": bool(item.get("auto_fixable")),
            "human_review_required": bool(item.get("requires_human_review")),
        })
    return audit, rows


@router.get("/agent/tasks/{task_id}/trace")
def agent_trace(task_id: str, request: Request, response: Response):
    """执行链路：步骤（agent_runs）+ 独立审查 + 定向修复 + 当前门禁状态。"""
    _, task = _owned(request, response, task_id)
    audit, findings = _findings(task)
    result = task.get("result") or {}
    return {
        "task_id": task_id, "trace_id": _trace_id(task_id, task), "status": task.get("status"),
        "current_versions": task.get("current_versions") or {},
        "review_state": (task.get("compliance_review") or {}).get("state"),
        "steps": _steps(task), "tool_calls": _tool_calls(task),
        "findings": findings,
        "corrections": result.get("agent_repairs") or [],
        "audits": [{"audit_id": a.get("audit_id"), "audit_version": a.get("audit_version"),
                    "phase": a.get("phase"), "overall_status": a.get("overall_status"),
                    "source_versions": a.get("source_versions"), "reviewed_at": a.get("reviewed_at")}
                   for a in (result.get("agent_audits") or []) if isinstance(a, dict)],
        "latest_audit_id": audit.get("audit_id") if audit else None,
    }


@router.get("/agent/tasks/{task_id}/findings")
def agent_findings(task_id: str, request: Request, response: Response):
    """最新一次独立审查的结构化问题（含 Phase 4 命名字段 + 既有原字段）。"""
    _, task = _owned(request, response, task_id)
    audit, findings = _findings(task)
    return {
        "task_id": task_id, "audit_id": audit.get("audit_id") if audit else None,
        "overall_status": audit.get("overall_status") if audit else None,
        "phase": audit.get("phase") if audit else None,
        "review_state": (task.get("compliance_review") or {}).get("state"),
        "source_versions": audit.get("source_versions") if audit else {},
        "findings": findings, "count": len(findings),
    }


@router.get("/agent/tasks/{task_id}/corrections")
def agent_corrections(task_id: str, request: Request, response: Response):
    """定向修订记录（agent_repairs）；自动轮次上限 = 当前修复预算。"""
    from ...domain.agent_audit import repair_budget

    _, task = _owned(request, response, task_id)
    repairs = [r for r in ((task.get("result") or {}).get("agent_repairs") or []) if isinstance(r, dict)]
    return {"task_id": task_id, "repair_limit": repair_budget(), "count": len(repairs), "repairs": repairs}


@router.get("/agent/tasks/{task_id}/tool-calls")
def agent_tool_calls(task_id: str, request: Request, response: Response):
    """Agent 执行 → 工具调用记录（来源于 agent_runs；读取类计划步骤当前不落盘）。"""
    _, task = _owned(request, response, task_id)
    calls = _tool_calls(task)
    return {"task_id": task_id, "count": len(calls), "tool_calls": calls}


@router.get("/projects/{project_id}/context")
def project_context(project_id: str, request: Request, response: Response):
    """商品统一上下文：用户资料 + 版本 + 报告/审查状态 + 项目资产计数 + 记忆摘要（全部来自真实数据）。"""
    owner, task = _owned(request, response, project_id)
    repo = get_repository()
    info = task.get("info") or {}
    files = project_files(project_id, request, response)
    memory = project_memory.snapshot(repo, owner, task, project_id)
    audit, findings = _findings(task)
    review = task.get("compliance_review") or {}
    sections = {name: bool(task.get("result", {}).get(name)) for name in ("product", "insight", "listing")}
    return {
        "project_id": project_id,
        "trace_id": _trace_id(project_id, task),
        "user_input": {key: info.get(key) for key in
                       ("product", "market", "platform", "category", "selling_points", "params", "languages")},
        "versions": task.get("current_versions") or {},
        "sections": sections,
        "report": {
            "status": task.get("status"), "stage": task.get("stage"), "progress": task.get("progress"),
            "review_state": review.get("state"),
            "audit_status": audit.get("overall_status") if audit else None,
            "findings_count": len(findings),
            "auto_fixable_count": sum(1 for f in findings if f.get("auto_fix_allowed")),
        },
        "assets": {
            "images": len(files.get("images") or []),
            "documents": len(files.get("documents") or []),
            "brand_saved": bool(files.get("brand")),
            "operations": len(files.get("operations") or []),
            "research": len(files.get("research") or []),
            "comparisons": len(files.get("comparisons") or []),
            "forecasts": len(files.get("forecasts") or []),
        },
        "memory": memory,
        "sources": [
            {"field": "user_input", "type": "user_input", "note": "来自任务提交的商品资料，未经独立核实"},
            {"field": "memory", "type": "derived",
             "note": "user_input 实时读取 + user_confirmed + audit_repair（stale 需复核）"},
            {"field": "report", "type": "derived", "note": "来自任务状态与最新一次独立审查"},
        ],
    }
