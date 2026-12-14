"""M4a v1 合规重算路由：按 row_key 保留旧处理状态并清除待复核标记。"""
import time
from uuid import uuid4

from fastapi import APIRouter, Request

from ...agents import llm_config
from ...domain.agent_audit import RUN_LEASE_SECONDS
from ...domain.compliance import recheck_compliance_business
from ...storage.llm_trace import llm_scope
from ...storage.repository import get_repository
from ._deps import agent_cfg, force_demo
from ._access import require_task
from .errors import ApiError

router = APIRouter()


@router.post("/api/v1/tasks/{task_id}/compliance/recheck")
def recheck_compliance_v1(task_id: str, request: Request):
    """重跑合规体检：新增/变化的行回「待处理」，命中的旧状态保留。"""
    task = require_task(request, task_id)
    cfg = llm_config.resolve_llm_config(request)
    demo = bool((task.get("result") or {}).get("demo"))
    if task.get("workflow_version") != 2:
        demo = force_demo(request) or not llm_config.text_ready(cfg)
    else:
        result = task.get("result") or {}
        if not all(result.get(section) for section in ("product", "insight", "listing")):
            raise ApiError("VALIDATION_ERROR", "前三段还没有生成，无法核验", 400)
        if task.get("status") == "running":
            raise ApiError("COMPLIANCE_RECHECK_CONFLICT", "任务正在执行，请在执行结束后重新核验", 409)
        if not demo and (force_demo(request) or not llm_config.text_ready(cfg)):
            raise ApiError("MODEL_UNAVAILABLE", "真实报告需要可用的模型执行重新核验", 503)
    repo = get_repository()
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
        code = {
            400: "VALIDATION_ERROR",
            404: "NOT_FOUND",
            409: "COMPLIANCE_RECHECK_CONFLICT",
        }.get(status, "INTERNAL_ERROR")
        raise ApiError(code, str(payload.get("error") or "重算合规失败"), status, payload.get("details"))
    return {"rows": payload["rows"], "preserved": payload["preserved"]}
