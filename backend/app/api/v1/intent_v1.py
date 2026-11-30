"""M3a v1 意图解析路由：复用 domain.intent.parse，错误走统一模型。"""
from fastapi import APIRouter, Request

from ...agents import llm_config
from ...domain import intent as domain_intent
from ._deps import agent_cfg, force_demo
from .errors import ApiError
from .schemas import ParseIntentRequest

router = APIRouter()


@router.post("/api/v1/intent/parse")
def parse_intent_v1(req: ParseIntentRequest, request: Request):
    """一句话解析：演示模式走规则，正常模式调 intent prompt 并做 JSON 容错。"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    payload = domain_intent.parse(
        req.text,
        demo=forced or not llm_config.text_ready(cfg),
        cfg=agent_cfg(cfg),
    )
    # domain 用 status 标记失败；v1 统一转 ApiError，与 /api/v1 错误模型一致
    if "status" in payload:
        body = dict(payload)
        status = body.pop("status")
        raise ApiError("VALIDATION_ERROR", body.get("error") or "请求不合法", status)
    return payload