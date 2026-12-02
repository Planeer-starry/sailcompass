"""M15 第3轮：报告可见性与会话失效判定（HTTP 层）。

规则：
- legacy / machine（X-App-Key）：保持旧语义，不做隔离；
- user / admin：只能访问 owner_id == 本人 id 的记录，管理员也不能看他人报告；
- visitor：只能访问 owner_id == "visitor" 的匿名演示数据；
- 不匹配一律 404（不泄露存在性）；携带失效会话 Cookie 的业务请求返回 401 SESSION_EXPIRED。
"""
from __future__ import annotations

from ... import auth
from ...storage.repository import get_repository
from .errors import ApiError

VISITOR_OWNER = "visitor"


def viewer(request) -> str:
    """业务路由身份；携带失效会话 Cookie 时抛 401 SESSION_EXPIRED。"""
    identity = auth.principal(request)
    if auth.is_stale_session(request):
        raise ApiError("SESSION_EXPIRED", "登录已失效，请重新登录", 401)
    return identity


def owner_scope(request) -> str | None:
    """列表查询的 owner 过滤值：None 表示不隔离（legacy / machine）。"""
    identity = viewer(request)
    if identity in ("legacy", "machine"):
        return None
    if identity == "visitor":
        return VISITOR_OWNER
    return auth.current_user_id(request) or ""


def owner_key(request) -> str:
    """新建记录时写入的 owner_id（访客记为共享匿名标识）。"""
    identity = auth.principal(request)
    if identity in ("user", "admin"):
        return auth.current_user_id(request) or ""
    if identity == "visitor":
        return VISITOR_OWNER
    return ""


def is_visible(request, task: dict | None) -> bool:
    """当前会话是否可访问该任务记录。"""
    identity = viewer(request)
    if identity in ("legacy", "machine"):
        return True
    return (task or {}).get("owner_id", "") == owner_scope(request)


def require_task(request, task_id: str) -> dict:
    """读取任务并校验归属；失效会话 401，不存在或非本人 404。"""
    viewer(request)
    task = get_repository().get_task(task_id)
    if task is None or not is_visible(request, task):
        raise ApiError("NOT_FOUND", "任务不存在", 404)
    return task