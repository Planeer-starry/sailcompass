"""3.0 Phase 5a：Function Calling 工具循环。

工具定义 / OpenAI tools Schema / 参数校验 / 执行函数全部来自统一注册中心 `domain/tool_registry`
（不再有第二套 TOOL_SPECS）。本模块只负责：把 Schema 发给模型 → 解析 tool_calls → 校验执行 →
role=tool 回传 → 有界多轮 → 返回真实调用记录。
"""
from __future__ import annotations

import json
import time

from . import tool_registry
from .tool_registry import ToolCallError

MAX_ROUNDS = 4
MAX_TOOL_CALLS = 8

# 兼容旧引用：由注册中心导出（同一对象，不再是独立定义）
TOOL_SPECS = tool_registry.openai_tools()
TOOL_NAMES = set(tool_registry.FC_TOOL_NAMES)


def _validate(name: str, arguments) -> dict:
    return tool_registry.validate_fc_arguments(name, arguments)


def execute_tool(name: str, arguments, ctx: dict) -> dict:
    return tool_registry.execute_tool(name, arguments, ctx)


def _resolve_client(cfg):
    from ..agents.client import _get_client
    return _get_client(cfg)


def _tool_result_dict(call) -> tuple[str, str, object]:
    fn = getattr(call, "function", None) or {}
    name = getattr(fn, "name", None) or (fn.get("name") if isinstance(fn, dict) else None)
    raw_args = getattr(fn, "arguments", None)
    if raw_args is None and isinstance(fn, dict):
        raw_args = fn.get("arguments")
    return getattr(call, "id", ""), name or "", raw_args


def run_tool_loop(cfg: dict, messages: list[dict], ctx: dict, *, client=None, max_rounds: int = MAX_ROUNDS):
    """有界多轮工具调用。client 可注入（测试用）；返回真实执行记录。"""
    from ..agents.llm_config import text_ready

    if not text_ready(cfg) and client is None:
        return {"mode": "structured_fallback", "available": False, "final_text": None, "tool_calls": [],
                "reason": "未配置文本模型，未发起模型调用"}
    model = (cfg or {}).get("text_model") or ""
    api = client or _resolve_client(cfg)
    history = [dict(m) for m in messages]
    records, rounds = [], 0
    executed_once: set[str] = set()
    for _ in range(max(1, max_rounds)):
        rounds += 1
        try:
            resp = api.chat.completions.create(model=model, messages=history, tools=TOOL_SPECS,
                                               tool_choice="auto", temperature=0.2, timeout=60)
        except Exception as exc:  # 模型超时/网络错误 → 明确失败，不伪造结果
            return {"mode": "native_tool_calling", "available": True, "final_text": None, "tool_calls": records,
                    "rounds": rounds, "error": {"code": "MODEL_CALL_FAILED", "message": str(exc)[:200]}}
        message = resp.choices[0].message
        calls = list(getattr(message, "tool_calls", None) or [])
        if not calls:
            return {"mode": "native_tool_calling", "available": True, "rounds": rounds,
                    "final_text": (getattr(message, "content", None) or "").strip(), "tool_calls": records,
                    "model": model}
        if len(records) + len(calls) > MAX_TOOL_CALLS:
            return {"mode": "native_tool_calling", "available": True, "rounds": rounds, "final_text": None,
                    "tool_calls": records, "error": {"code": "TOOL_CALL_LIMIT", "message": "超过最大工具调用次数"}}
        assistant_tool_calls = []
        for c in calls:
            fn = c.function
            fn_name = fn.name if hasattr(fn, "name") else fn["name"]
            fn_args = fn.arguments if hasattr(fn, "arguments") else fn.get("arguments", "{}")
            assistant_tool_calls.append({"id": c.id, "type": "function",
                                         "function": {"name": fn_name, "arguments": fn_args}})
        history.append({"role": "assistant", "content": getattr(message, "content", None) or "",
                        "tool_calls": assistant_tool_calls})
        for call in calls:
            call_id, name, raw_args = _tool_result_dict(call)
            started = time.time()
            try:
                args = _validate(name, raw_args)
                if name == "listing_generate" and "listing_generate" in executed_once:
                    raise ToolCallError("DUPLICATE_TOOL_CALL", "同一轮执行中 listing_generate 只能调用一次")
                output = execute_tool(name, args, ctx)
                status, error_code = "completed", None
                executed_once.add(name)
            except ToolCallError as exc:
                args = raw_args if isinstance(raw_args, dict) else {}
                output, status, error_code = None, "rejected", exc.code
            except Exception as exc:  # 业务异常：回传错误给模型，不中断
                args, output, status, error_code = {}, None, "failed", type(exc).__name__
            duration_ms = int((time.time() - started) * 1000)
            records.append({"tool_call_id": call_id, "tool_name": name, "arguments": args, "status": status,
                            "error_code": error_code, "result": output, "duration_ms": duration_ms,
                            "started_at": started})
            history.append({"role": "tool", "tool_call_id": call_id,
                            "content": json.dumps({"ok": status == "completed",
                                                   "result": output if output is not None else None,
                                                   "error": error_code}, ensure_ascii=False)})
    return {"mode": "native_tool_calling", "available": True, "rounds": rounds, "final_text": None,
            "tool_calls": records, "error": {"code": "MAX_ROUNDS_EXCEEDED", "message": "超过最大工具调用轮数"}}
