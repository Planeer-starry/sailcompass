"""一句话意图解析路由。"""
from fastapi import APIRouter, Request

from ...agents import llm_config
from ...domain import intent as domain_intent
from ._deps import agent_cfg, force_demo, to_response
from .schemas import ParseIntentRequest

router = APIRouter()


@router.post("/api/parse-intent")
def parse_intent(req: ParseIntentRequest, request: Request):
    """一句话解析：先判演示模式，正常模式调 intent prompt 并做 JSON 容错"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    payload = domain_intent.parse(
        req.text,
        demo=forced or not llm_config.text_ready(cfg),
        cfg=agent_cfg(cfg),
    )
    return to_response(payload)