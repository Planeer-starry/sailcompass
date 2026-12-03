"""M4a v1 合规重算路由：按 row_key 保留旧处理状态并清除待复核标记。"""
from fastapi import APIRouter, Request

from ...agents import llm_config
from ...domain.compliance import recheck_compliance_business
from ...storage.llm_trace import llm_scope
from ._deps import agent_cfg, force_demo
from ._access import require_task
from .errors import ApiError

router = APIRouter()


@router.post("/api/v1/tasks/{task_id}/compliance/recheck")
def recheck_compliance_v1(task_id: str, request: Request):
    """重跑合规体检：新增/变化的行回「待处理」，命中的旧状态保留。"""
    require_task(request, task_id)
    cfg = llm_config.resolve_llm_config(request)
    demo = force_demo(request) or not llm_config.text_ready(cfg)
    with llm_scope(task_id, "compliance"):
        payload = recheck_compliance_business(task_id, demo=demo, cfg=agent_cfg(cfg))
    if payload.get("status"):
        status = int(payload["status"])
        code = {
            400: "VALIDATION_ERROR",
            404: "NOT_FOUND",
            409: "COMPLIANCE_RECHECK_CONFLICT",
        }.get(status, "INTERNAL_ERROR")
        raise ApiError(code, str(payload.get("error") or "重算合规失败"), status, payload.get("details"))
    return {"rows": payload["rows"], "preserved": payload["preserved"]}
