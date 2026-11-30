"""LLM 调用上下文：用 ContextVar 传递当前任务与段落，供 agents/client 落库 llm_call。

流水线每段 set/clear 一次；演示流程不 set，故天然不写 llm_call。
"""
from contextvars import ContextVar
from typing import Optional, Tuple

DEFAULT_CONTEXT: Tuple[Optional[str], Optional[str]] = (None, None)

_context: ContextVar[Tuple[Optional[str], Optional[str]]] = ContextVar(
    "sailcompass_llm_context",
    default=DEFAULT_CONTEXT,
)


def set_llm_context(task_id: Optional[str], section: Optional[str]) -> None:
    """标记当前上下文（进入某任务某段时调用）。"""
    _context.set((task_id, section))


def clear_llm_context() -> None:
    """恢复默认上下文，避免泄漏到后续调用。"""
    _context.set(DEFAULT_CONTEXT)


def get_llm_context() -> Tuple[Optional[str], Optional[str]]:
    """返回 (task_id, section)；不在流水线上下文内时为 (None, None)。"""
    return _context.get()