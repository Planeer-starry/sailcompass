"""专业版权益判断（M18）。

纯函数 + 仓储读取：每次调用实时查询，不缓存。
- 管理员不受专业版限制（admin 走平台配置），恒视为具备权益；
- 会员到期自动视为过期（expires_at <= now 即 False），不依赖定时任务。
"""
from __future__ import annotations

import time
from typing import Optional

from ..storage.repository import get_repository

PRO_PLAN_ID = "pro"
MEMBERSHIP_STATUSES = ("active", "expired", "none")
DEFAULT_PRO_DAYS = 30


def has_pro_entitlement(user_id: str, now: Optional[float] = None, repo=None) -> bool:
    """判断账号当前是否具备有效专业版权益。"""
    if not user_id:
        return False
    repo = repo or get_repository()
    user = repo.get_user_by_id(user_id)
    if user is not None and user.get("role") == "admin":
        return True
    membership = repo.get_plan_membership(user_id)
    if not membership:
        return False
    if membership.get("status") != "active":
        return False
    expires_at = float(membership.get("expires_at") or 0)
    current = time.time() if now is None else float(now)
    return expires_at > current


def activate_pro(
    user_id: str,
    plan_id: str = PRO_PLAN_ID,
    days: int = DEFAULT_PRO_DAYS,
    now: Optional[float] = None,
    repo=None,
) -> dict:
    """激活 / 续期专业版会员（写入 active 状态，到期时间 = now + days）。"""
    if not user_id:
        raise ValueError("user_id required")
    if days <= 0:
        raise ValueError("days must be positive")
    repo = repo or get_repository()
    current = time.time() if now is None else float(now)
    return repo.upsert_plan_membership(
        user_id, plan_id, "active", current, current + days * 86400
    )