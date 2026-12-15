"""商品级长期记忆 API（3.0）。

路由前缀：``/api/v1/projects/{project_id}/memory``
仅项目所有者（登录的 admin/user，且 task.owner_id 与当前账号一致）可读写。
"""
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ...domain import project_memory
from ...storage.repository import get_repository
from ._access import require_task
from .errors import ApiError
from .projects_v1 import _owner

router = APIRouter(prefix="/api/v1/projects/{project_id}/memory", tags=["project-memory"])


class MemoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: str = Field(default="preference", max_length=20)
    key: str = Field(min_length=1, max_length=project_memory.MAX_KEY)
    text: str = Field(min_length=1, max_length=project_memory.MAX_TEXT)
    label: str = Field(default="", max_length=project_memory.MAX_LABEL)


def _context(request, response, project_id):
    owner = _owner(request)  # 未登录 → 401 AUTH_REQUIRED；admin/user 才会返回 user_id
    task = require_task(request, project_id)
    if task.get("owner_id") != owner:
        raise ApiError("NOT_FOUND", "项目不存在", 404)
    response.headers["Cache-Control"] = "private, no-store"
    return owner, task, get_repository()


def _snapshot(repo, owner, task, project_id):
    try:
        return project_memory.snapshot(repo, owner, task, project_id)
    except project_memory.MemoryError as exc:
        raise ApiError("NOT_FOUND", "项目不存在", 404) from exc


@router.get("")
def read_memory(project_id: str, request: Request, response: Response):
    """读取商品级长期记忆快照（实时事实 + 用户确认 + 审查修复；stale 条目带 stale 标记）。"""
    owner, task, repo = _context(request, response, project_id)
    return _snapshot(repo, owner, task, project_id)


@router.post("")
def remember(project_id: str, body: MemoryCreate, request: Request, response: Response):
    """保存一条用户确认的长期记忆（偏好 / 约束 / 决策 / 事实）。同内容重复提交幂等。"""
    owner, task, repo = _context(request, response, project_id)
    try:
        entry, created = project_memory.add_confirmed(
            repo, owner, task, project_id, kind=body.kind, key=body.key, text=body.text, label=body.label)
    except project_memory.MemoryError as exc:
        raise ApiError("VALIDATION_ERROR", str(exc), 400) from exc
    return {"entry": entry, "created": created, "snapshot": _snapshot(repo, owner, task, project_id)}


@router.delete("/{memory_id}")
def forget(project_id: str, memory_id: str, request: Request, response: Response):
    """删除一条用户确认的记忆（实时推导的 user_input / audit_repair 条目不可删）。"""
    owner, task, repo = _context(request, response, project_id)
    if not project_memory.forget(repo, owner, task, project_id, memory_id):
        raise ApiError("NOT_FOUND", "记忆不存在或不可删除", 404)
    return {"deleted": memory_id, "snapshot": _snapshot(repo, owner, task, project_id)}
