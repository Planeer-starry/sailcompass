"""首页自由问答路由。"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...agents import ask_conch, llm_config
from ._deps import agent_cfg, demo_ask_answer, force_demo
from .schemas import AskRequest

router = APIRouter()


@router.post("/api/ask")
def ask(req: AskRequest, request: Request):
    """小海螺自由问答：无需任务/报告，纯常识问答；历史只取最近 3 轮（6 条）防 token 膨胀"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    if not req.question.strip():
        return JSONResponse(status_code=400, content={"error": "请先输入问题"})
    if len(req.question) > 200:
        return JSONResponse(status_code=400, content={"error": "问题太长了，请精简到 200 字以内"})
    if forced or not llm_config.text_ready(cfg):
        # 演示模式：不调模型，按关键词命中预置回答，未命中给兜底引导
        return {"answer": demo_ask_answer(req.question.strip()), "demo": True}
    try:
        answer = ask_conch(req.question.strip(), req.history[-6:], cfg=agent_cfg(cfg))
        return {"answer": answer}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": f"回答失败：{e}"})