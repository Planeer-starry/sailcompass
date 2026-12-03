"""M4a v1 追问路由：复用 agents.answer_question；演示模式走预置答案并写入对话历史。"""
import json

from fastapi import APIRouter, Request

from ...agents import answer_question, llm_config
from ...storage.repository import get_repository
from ._deps import agent_cfg, force_demo, load_demo_data
from ._access import require_task
from .errors import ApiError
from .schemas import ChatV1Request

router = APIRouter()

CHAT_SECTIONS = ("product", "insight", "listing", "compliance", "quality")


def _build_chat_context(result: dict, section: str) -> str:
    """把当前段报告内容拼成追问上下文（compliance = rows + raw；product 仅工作流 v2 任务有正文）。"""
    if section == "compliance":
        rows = json.dumps(result.get("compliance", []), ensure_ascii=False, indent=2)
        raw = result.get("compliance_raw", "")
        return "【风险清单】\n" + rows + "\n\n【模型原文】\n" + raw
    return str(result.get(section, ""))


@router.post("/api/v1/tasks/{task_id}/chat")
def chat_v1(task_id: str, req: ChatV1Request, request: Request):
    """小海螺追问：只依据当前段报告内容回答；演示模式固定答案后落库。"""
    section = (req.section or "insight").strip() or "insight"
    if section not in CHAT_SECTIONS:
        raise ApiError("VALIDATION_ERROR", "未知的页面：" + section, 400)
    question = (req.question or "").strip()
    if not question:
        raise ApiError("VALIDATION_ERROR", "问题不能为空", 400)
    repo = get_repository()
    task = require_task(request, task_id)
    cfg = llm_config.resolve_llm_config(request)
    if force_demo(request) or not llm_config.text_ready(cfg):
        answer = load_demo_data()["chat_answer"]
        repo.append_chat(task_id, section, question, answer)
        return {"answer": answer, "demo": True}
    context = _build_chat_context(task.get("result") or {}, section)
    if not context.strip():
        raise ApiError("VALIDATION_ERROR", "本页暂无报告内容，请先生成", 400)
    try:
        answer = answer_question(task_id, section, context, question, cfg=agent_cfg(cfg))
    except Exception as e:
        raise ApiError("INTERNAL_ERROR", f"回答失败：{e}", 500)
    return {"answer": answer, "demo": False}