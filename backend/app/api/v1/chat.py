"""小海螺 Tab 追问路由。"""
import json

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...agents import answer_question, llm_config
from ...storage import memory as task_manager
from ._deps import agent_cfg, force_demo, load_demo_data
from ._access import is_visible
from .schemas import ChatRequest

router = APIRouter()


def _build_chat_context(result: dict, tab: str) -> str:
    """把当前 Tab 对应的报告内容拼成追问上下文（compliance = rows + raw）"""
    if tab == "compliance":
        rows = json.dumps(result.get("compliance", []), ensure_ascii=False, indent=2)
        raw = result.get("compliance_raw", "")
        return "【风险清单】\n" + rows + "\n\n【模型原文】\n" + raw
    return str(result.get(tab, ""))


@router.post("/api/chat")
def chat(req: ChatRequest, request: Request):
    """小海螺追问：只依据当前页报告内容回答；异常明文返回，不静默"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    if req.tab not in ("insight", "listing", "compliance", "quality"):
        return JSONResponse(status_code=400, content={"error": "未知的页面：" + req.tab})
    if not req.question.strip():
        return JSONResponse(status_code=400, content={"error": "问题不能为空"})
    task = task_manager.get_task(req.task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    if forced or not llm_config.text_ready(cfg):
        # 演示模式不读报告上下文、不调模型，返回固定说明
        return {"answer": load_demo_data()["chat_answer"], "demo": True}
    context = _build_chat_context(task["result"], req.tab)
    if not context.strip():
        return JSONResponse(status_code=400, content={"error": "本页暂无报告内容，请先生成"})
    try:
        answer = answer_question(req.task_id, req.tab, context, req.question.strip(), cfg=agent_cfg(cfg))
        return {"answer": answer}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": f"回答失败：{e}"})