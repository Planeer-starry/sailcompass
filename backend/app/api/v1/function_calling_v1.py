"""3.0 Phase 4c：模型原生 Function Calling 端点（/api/v1/agent/function-calling）。"""
from __future__ import annotations

import time

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ...agents import llm_config
from ...domain import function_calling
from ...domain.agent_audit import fingerprint
from ...storage.repository import get_repository
from ._access import require_task
from ._deps import force_demo
from .errors import ApiError
from .projects_v1 import _owner

router = APIRouter(prefix="/api/v1/agent", tags=["agent-function-calling"])


class FunctionCallRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    project_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,100}$")
    message: str = Field(min_length=1, max_length=2000)
    confirmation: str = Field(default="", max_length=128)
    idempotency_key: str = Field(default="", max_length=100)


@router.post("/function-calling")
def function_calling_chat(body: FunctionCallRequest, request: Request, response: Response):
    """模型原生 tools/tool_calls 闭环（白名单三工具）。需要登录且项目属于当前账号。"""
    owner = _owner(request)
    task = require_task(request, body.project_id)
    if task.get("owner_id") != owner:
        raise ApiError("NOT_FOUND", "项目不存在", 404)
    response.headers["Cache-Control"] = "private, no-store"
    if force_demo(request):
        return {"mode": "structured_fallback", "available": False, "final_text": None, "tool_calls": [],
                "reason": "当前为强制演示模式，未发起真实模型调用（不伪造模型输出）"}
    cfg = llm_config.resolve_llm_config(request)
    messages = [
        {"role": "system", "content": "你是跨境电商助手。只能通过提供的工具获取项目事实与计算库存可售天数；"
                                      "工具结果以外的数字不要编造。回答用中文，并说明数据来源。"},
        {"role": "user", "content": body.message},
    ]
    repo = get_repository()
    # 幂等：同一 owner+project+key 的请求直接返回首次结果（不重复调模型/不重复写版本）
    idem_space = "agent-fc-idem/v1"
    idem_id = fingerprint(["fc", owner, body.project_id, body.idempotency_key])[:32] \
        if body.idempotency_key else ""
    if idem_id:
        cached = repo.selection.get(owner, idem_space, idem_id)
        if isinstance(cached, dict) and isinstance(cached.get("response"), dict):
            return {**cached["response"], "idempotent_replay": True}
    # 确认凭据绑定：同一 owner/project + 15 分钟内 + 报告型计划（步骤含 listing 的 Agent 步骤）
    confirmation_ok = False
    if body.confirmation:
        for plan in repo.selection.list(owner, "assistant-plan/v1"):
            if not isinstance(plan, dict) or plan.get("project_id") != body.project_id:
                continue
            if plan.get("confirmation") != body.confirmation:
                continue
            if plan.get("mode") != "report" or "listing" not in [s.get("tool") for s in (plan.get("steps") or [])]:
                continue
            if not isinstance(plan.get("created"), (int, float)) or time.time() - plan["created"] > 900:
                continue
            confirmation_ok = True
            break
    ctx = {"task": task, "owner": owner, "repo": repo, "project_id": body.project_id,
           "cfg": cfg, "confirmation_ok": confirmation_ok, "confirmation": body.confirmation}
    result = function_calling.run_tool_loop(cfg, messages, ctx)
    result = {**result, "project_id": body.project_id, "message": body.message}
    if idem_id and isinstance(result.get("tool_calls"), list):
        repo.selection.put(owner, idem_space, idem_id, {"created": time.time(), "response": result})
    return result
