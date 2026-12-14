"""M47 合规扩展 API：批量处理 / AI 整改助手 / Agent 审查记录。

注意：本路由在 compliance_workflow_v1 之前注册（保证 /risks/export 等静态路径不被
/risks/{risk_id} 捕获）。
"""
from __future__ import annotations

import time
from uuid import uuid4

from fastapi import APIRouter, Request, Response

from ... import auth
from ...agents import llm_config
from ...domain import compliance_assistant as assistant
from ...domain import compliance_batch as batch
from ...domain import compliance_workflow as wf
from ...domain.agent_audit import RUN_LEASE_SECONDS
from ...domain.compliance import recheck_compliance_business
from ...storage.llm_trace import llm_scope
from ...storage.repository import get_repository
from ...storage.models import TaskSection
from sqlmodel import select as _select
from ._deps import agent_cfg
from ._access import require_task
from .errors import ApiError

router = APIRouter()


def _ok(data, message: str = "操作成功") -> dict:
    return {"success": True, "data": data, "message": message}


def _user(request: Request) -> dict:
    user = (auth.current_session(request) or {}).get("user") or {}
    if not user:
        raise ApiError("AUTH_REQUIRED", "请先登录", 401)
    return user


def _principal(request: Request) -> str:
    return auth.principal(request)


def _handle(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except wf.WorkflowError as exc:
        raise ApiError(exc.code, exc.message, exc.status) from exc


# ---------------------------------------------------------------------------
# 批量处理
# ---------------------------------------------------------------------------
@router.post("/api/v1/compliance/risks/batch-assign")
def batch_assign_v1(request: Request, payload: dict):
    """批量分配处理人（逐项结果，支持部分成功）。"""
    user = _user(request)
    task_id = str(payload.get("task_id") or "").strip()
    risk_ids = payload.get("risk_ids") or []
    handler_id = str(payload.get("handler_id") or "").strip()
    if not task_id or not isinstance(risk_ids, list) or not risk_ids or not handler_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id、risk_ids 或 handler_id", 400)
    require_task(request, task_id)
    repo = get_repository()
    handler = repo.get_user_by_username(handler_id) or repo.get_user_by_id(handler_id)
    if handler is None:
        raise ApiError("HANDLER_NOT_FOUND", f"处理人不存在：{handler_id}", 400)
    data = _handle(batch.batch_assign, task_id=task_id, risk_ids=[str(r) for r in risk_ids],
                   handler_id=handler_id, owner_id=str(user.get("id") or ""),
                   operator_id=str(user.get("id") or ""))
    return _ok(data)


@router.post("/api/v1/compliance/risks/batch-submit")
def batch_submit_v1(request: Request, payload: dict):
    """批量提交整改（逐项走同一校验；不跳过附件/证据要求）。"""
    user = _user(request)
    task_id = str(payload.get("task_id") or "").strip()
    items = payload.get("items") or []
    if not task_id or not isinstance(items, list) or not items:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id 或 items", 400)
    require_task(request, task_id)
    data = _handle(batch.batch_submit, task_id=task_id, items=items,
                   owner_id=str(user.get("id") or ""), operator_id=str(user.get("id") or ""))
    return _ok(data)


@router.post("/api/v1/compliance/risks/batch-status")
def batch_status_v1(request: Request, payload: dict):
    """批量查询处理状态。"""
    user = _user(request)
    task_id = str(payload.get("task_id") or "").strip()
    risk_ids = payload.get("risk_ids") or []
    if not task_id or not isinstance(risk_ids, list) or not risk_ids:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id 或 risk_ids", 400)
    require_task(request, task_id)
    data = _handle(batch.batch_status, task_id=task_id, risk_ids=[str(r) for r in risk_ids],
                   owner_id=str(user.get("id") or ""))
    return _ok(data)


@router.get("/api/v1/compliance/risks/export")
def export_risks_v1(request: Request, task_id: str = ""):
    """批量导出风险清单（CSV）。"""
    _user(request)
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    content = _handle(batch.export_risks_csv, task_id=task_id, owner_id=str(_user(request).get("id") or ""))
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="compliance-risks-{task_id[:12]}.csv"'},
    )


# ---------------------------------------------------------------------------
# AI 整改助手
# ---------------------------------------------------------------------------
@router.post("/api/v1/compliance/risks/{risk_id}/suggest-remediation")
def suggest_remediation_v1(risk_id: str, request: Request, payload: dict | None = None):
    """生成整改建议（AI 优先，模型不可用时回退规则；不改变风险状态）。"""
    user = _user(request)
    payload = payload or {}
    task_id = str(payload.get("task_id") or "").strip()
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    use_ai = bool(payload.get("use_ai", True))
    cfg = llm_config.resolve_llm_config(request)
    data = _handle(assistant.suggest_remediation, task_id=task_id, risk_id=risk_id,
                   owner_id=str(user.get("id") or ""), use_ai=use_ai, cfg=cfg)
    return _ok(data, "整改建议已生成（仅供参考，不等于已完成整改）")


# ---------------------------------------------------------------------------
# Agent 审查记录
# ---------------------------------------------------------------------------
@router.get("/api/v1/compliance/tasks/{task_id}/agents")
def task_agents_v1(task_id: str, request: Request):
    """四 Agent 执行记录：各段版本/时间 + agent_audits 摘要。"""
    _user(request)
    task = require_task(request, task_id)
    repo = get_repository()
    result = task.get("result") or {}
    # 段落正文以 task_section 表为准（get_task 的 result 只映射 insight/listing/quality）
    with wf.session_scope() as session:
        section_rows = session.exec(
            _select(TaskSection).where(TaskSection.task_id == task_id)
        ).all()
        content_map = {r.section: (r.content or r.raw or "") for r in section_rows}
        version_map = {r.section: int(r.current_version or 0) for r in section_rows}

    sections = []
    for sec, label in (("product", "产品分析"), ("insight", "市场洞察"),
                       ("listing", "Listing 优化"), ("compliance", "合规核验")):
        content = content_map.get(sec) or result.get(sec) or ""
        version = version_map.get(sec) or (result.get("section_versions") or {}).get(sec)
        sections.append({
            "section": sec,
            "label": label,
            "has_content": bool(content),
            "content_length": len(str(content)),
            "version": version if isinstance(version, int) else None,
        })
    audits = result.get("agent_audits") or []
    return _ok({
        "task_id": task_id,
        "status": task.get("status"),
        "workflow_version": task.get("workflow_version", 1),
        "sections": sections,
        "agent_audits": audits,
        "compliance_review": task.get("compliance_review") or {},
    })


@router.get("/api/v1/compliance/tasks/{task_id}/audit")
def task_audit_v1(task_id: str, request: Request):
    """Agent 4 独立审查记录 + 逐段核验 + 任务时间线摘要。"""
    _user(request)
    task = require_task(request, task_id)
    repo = get_repository()
    result = task.get("result") or {}
    return _ok({
        "task_id": task_id,
        "compliance_review": task.get("compliance_review") or {},
        "agent_audits": result.get("agent_audits") or [],
        "needs_review": task.get("needs_review") or [],
        "recheck_history": (result.get("recheck_history") or [])[-10:],
    })


@router.post("/api/v1/compliance/tasks/{task_id}/recheck")
def task_recheck_v1(task_id: str, request: Request):
    """合规复核重跑（与既有 /tasks/{id}/compliance/recheck 同一条业务逻辑）。"""
    _user(request)
    task = require_task(request, task_id)
    repo = get_repository()
    cfg = llm_config.resolve_llm_config(request)
    demo = bool((task.get("result") or {}).get("demo"))
    if task.get("workflow_version") == 2:
        result = task.get("result") or {}
        if not all(result.get(section) for section in ("product", "insight", "listing")):
            raise ApiError("VALIDATION_ERROR", "前三段还没有生成，无法核验", 400)
        if task.get("status") == "running":
            raise ApiError("COMPLIANCE_RECHECK_CONFLICT", "任务正在执行，请在执行结束后重新核验", 409)
        if not demo and not llm_config.text_ready(cfg):
            raise ApiError("MODEL_UNAVAILABLE", "真实报告需要可用的模型执行重新核验", 503)
    reservation = None
    if task.get("workflow_version") == 2:
        review = task.get("compliance_review") or {}
        reservation = {"id": uuid4().hex, "expires_at": time.time() + RUN_LEASE_SECONDS}
        if not repo.claim_report_retry(task_id, {"state": "stale", "checks": review.get("checks") or {}},
                                       reservation=reservation):
            raise ApiError("COMPLIANCE_RECHECK_CONFLICT", "已有执行进行中，请稍后重试", 409)
    try:
        with llm_scope(task_id, "compliance"):
            payload = recheck_compliance_business(task_id, demo=demo, cfg=agent_cfg(cfg),
                                                  lease_id=reservation["id"] if reservation else None)
    finally:
        if reservation:
            saved = repo.get_task(task_id) or {}
            if (saved.get("result") or {}).get("_agent_lease") == reservation:
                repo.update_task(task_id, status=task["status"], stage=task["stage"],
                                 error=task["error"],
                                 failed_stage=(task.get("result") or {}).get("failed_stage", ""))
    if payload.get("status"):
        status = int(payload["status"])
        code = {400: "VALIDATION_ERROR", 404: "NOT_FOUND",
                409: "COMPLIANCE_RECHECK_CONFLICT"}.get(status, "INTERNAL_ERROR")
        raise ApiError(code, str(payload.get("error") or "重算合规失败"), status, payload.get("details"))
    return _ok({"rows": payload["rows"], "preserved": payload["preserved"]}, "合规复核已重算")
