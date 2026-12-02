"""出海罗盘 · 任务表门面：保留原有模块级函数签名与常量，内部委托当前 Repository。

调用方（`from ..storage import memory as task_manager`）无需任何改动：
本模块只做转发，真正实现由 `get_repository()` 按 REPOSITORY_BACKEND 决定。
"""
from typing import Optional

from .repository import get_repository

# 任务上限：超过后清理最老的，防止无限增长（与 Repository 实现保持一致）
MAX_TASKS = 100

# 追问对话历史：每个组合最多保留最近 10 轮
MAX_CHAT_ROUNDS = 10

# 改写历史版本：每段最多保留 20 个旧版本
MAX_REVISIONS = 20


def create_task(owner_id: str = "") -> str:
    return get_repository().create_task(owner_id=owner_id)


def get_task(task_id: str) -> Optional[dict]:
    return get_repository().get_task(task_id)


def update_task(task_id: str, **kwargs) -> None:
    return get_repository().update_task(task_id, **kwargs)


def append_result(task_id: str, **kwargs) -> None:
    return get_repository().append_result(task_id, **kwargs)


def add_revision(
    task_id: str,
    section: str,
    content: str,
    instruction: str = "",
    time_value: Optional[float] = None,
    version: Optional[int] = None,
) -> Optional[int]:
    return get_repository().add_revision(
        task_id,
        section,
        content,
        instruction=instruction,
        time_value=time_value,
        version=version,
    )


def set_current_version(task_id: str, section: str, version: int) -> None:
    return get_repository().set_current_version(task_id, section, version)


def get_current_version(task_id: str, section: str) -> int:
    return get_repository().get_current_version(task_id, section)


def set_section_time(task_id: str, section: str, time_value: Optional[float] = None) -> None:
    return get_repository().set_section_time(task_id, section, time_value=time_value)


def get_section_time(task_id: str, section: str) -> Optional[float]:
    return get_repository().get_section_time(task_id, section)


def get_revisions(task_id: str, section: str) -> list:
    return get_repository().get_revisions(task_id, section)


def delete_revisions(task_id: str, section: str, versions: list) -> int:
    return get_repository().delete_revisions(task_id, section, versions)


def get_chat_history(task_id: str, tab: str) -> list:
    return get_repository().get_chat_history(task_id, tab)


def append_chat(task_id: str, tab: str, question: str, answer: str) -> None:
    return get_repository().append_chat(task_id, tab, question, answer)


def cleanup() -> None:
    return get_repository().cleanup()