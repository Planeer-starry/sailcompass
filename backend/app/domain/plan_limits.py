"""M51：会员三级额度（基础版 / 专业版 / 团队版）与后端硬校验。

- 管理员：视为团队版权益，且**不参与**额度拒绝（平台权限）。
- `plan_membership.status == active` 且未过期：`plan_id` 为 `pro` / `team` → 对应等级；其余 → 基础版。
- 过期 / 未开通 / revoked → 基础版。
- 额度在请求入口校验（服务端强制，前端展示只是提示）：
  * 创建商品项目：`POST /api/v1/tasks` → 项目总数 + 当月分析次数
  * 生图：`POST /api/v1/images/generate` → 当月生图张数
- 未启用 / 管理员 / 访客 / legacy / machine 身份不受此额度限制（保持旧行为）。

额度为产品默认值（可在本文件调整），按「实际模型成本 + 用户价值」权衡：
基础版够体验、专业版覆盖稳定出单、团队版覆盖多成员与批量。
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

from ..storage.repository import get_repository

TIER_BASIC = "basic"
TIER_PRO = "pro"
TIER_TEAM = "team"
TIER_RANK = {TIER_BASIC: 0, TIER_PRO: 1, TIER_TEAM: 2}
PLAN_IDS = (TIER_PRO, TIER_TEAM)

PLAN_NAMES = {TIER_BASIC: "基础版", TIER_PRO: "专业版", TIER_TEAM: "团队版"}

# 各等级额度（单账号；团队版席位为规划值，实际协作能力尚未实现）
PLAN_LIMITS: dict[str, dict] = {
    TIER_BASIC: {
        "projects": 10,              # 商品项目总数
        "analyses_per_month": 30,    # 每月 AI 分析（新建商品项目报告）次数
        "images_per_month": 30,      # 每月生成图片张数
        "retention_days": 30,        # 历史档案保存期限（展示值；自动清理未实现）
        "advanced_models": False,    # 专业版模型选择 / 平台模型
        "batch_analysis": False,     # 批量分析能力
        "seats": 1,                  # 协作席位（团队协作未实现，仅展示）
    },
    TIER_PRO: {
        "projects": 100,
        "analyses_per_month": 300,
        "images_per_month": 500,
        "retention_days": 365,
        "advanced_models": True,
        "batch_analysis": True,
        "seats": 1,
    },
    TIER_TEAM: {
        "projects": 500,
        "analyses_per_month": 1500,
        "images_per_month": 3000,
        "retention_days": 1095,
        "advanced_models": True,
        "batch_analysis": True,
        "seats": 10,
    },
}

_BUSINESS_TZ = timezone(timedelta(hours=8))


class QuotaExceeded(Exception):
    """额度已满。API 层捕获并转换为 `PLAN_LIMIT_REACHED`（403）。"""

    def __init__(self, code: str, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def _now(now: float | None = None) -> float:
    return time.time() if now is None else float(now)


def month_start_ts(now: float | None = None) -> float:
    """北京时间当月 1 日 00:00 的时间戳（额度按月重置）。"""
    current = datetime.fromtimestamp(_now(now), _BUSINESS_TZ)
    return current.replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def current_tier(user_id: str, repo=None, now: float | None = None) -> str:
    """当前账号等级：admin → team；有效会员 → 其 plan_id；否则 basic。"""
    if not user_id:
        return TIER_BASIC
    repo = repo or get_repository()
    user = repo.get_user_by_id(user_id)
    if user is not None and user.get("role") == "admin":
        return TIER_TEAM
    return membership_tier(repo.get_plan_membership(user_id) or {}, now)


def membership_tier(membership: dict, now: float | None = None) -> str:
    plan_id = str(membership.get("plan_id") or "")
    if membership.get("status") == "active" and plan_id in PLAN_IDS:
        if float(membership.get("expires_at") or 0) > _now(now):
            return plan_id
    return TIER_BASIC


def limits_for_tier(tier: str) -> dict:
    return dict(PLAN_LIMITS.get(tier) or PLAN_LIMITS[TIER_BASIC])


def usage(user_id: str, repo=None, now: float | None = None) -> dict:
    """当月用量：项目总数 / 当月分析次数 / 当月生图张数（都按本人、未删除统计）。"""
    if not user_id:
        return {"projects": 0, "analyses_this_month": 0, "images_this_month": 0}
    repo = repo or get_repository()
    return repo.quota_usage(user_id, month_start_ts(now))


def _remaining(limit: int, used: int) -> int:
    return max(0, int(limit) - int(used))


def quota_snapshot(user_id: str, repo=None, now: float | None = None) -> dict:
    """给前端展示的额度快照：等级 / 上限 / 已用 / 剩余 / 到期。"""
    repo = repo or get_repository()
    tier = current_tier(user_id, repo=repo, now=now)
    limits = limits_for_tier(tier)
    used = usage(user_id, repo=repo, now=now)
    membership = repo.get_plan_membership(user_id) or {}
    expires_at = membership.get("expires_at") if membership.get("status") == "active" else None
    return {
        "tier": tier,
        "name": PLAN_NAMES[tier],
        "limits": limits,
        "usage": used,
        "remaining": {
            "projects": _remaining(limits["projects"], used["projects"]),
            "analyses_this_month": _remaining(limits["analyses_per_month"], used["analyses_this_month"]),
            "images_this_month": _remaining(limits["images_per_month"], used["images_this_month"]),
        },
        "expires_at": expires_at,
    }


def _message(tier: str, kind: str) -> str:
    name = PLAN_NAMES.get(tier, tier)
    if kind == "projects":
        return f"{name}最多可保存 {PLAN_LIMITS[tier]['projects']} 个商品项目，已达上限。请升级会员或删除旧项目后再试。"
    if kind == "analyses":
        return f"{name}本月 AI 分析次数已用完（{PLAN_LIMITS[tier]['analyses_per_month']} 次/月）。请升级会员或下月再试。"
    return f"{name}本月生图额度已用完（{PLAN_LIMITS[tier]['images_per_month']} 张/月）。请升级会员或下月再试。"


def ensure_project_quota(user_id: str, repo=None, now: float | None = None) -> None:
    """创建商品项目（任务）前校验：项目总数 + 当月分析次数。"""
    repo = repo or get_repository()
    tier = current_tier(user_id, repo=repo, now=now)
    check_report_counts(tier, usage(user_id, repo=repo, now=now))


def check_report_counts(tier: str, used: dict) -> None:
    limits = limits_for_tier(tier)
    if used["projects"] >= limits["projects"]:
        raise QuotaExceeded(
            "PLAN_PROJECT_LIMIT", _message(tier, "projects"),
            {"tier": tier, "metric": "projects", "used": used["projects"], "limit": limits["projects"]},
        )
    if used["analyses_this_month"] >= limits["analyses_per_month"]:
        raise QuotaExceeded(
            "PLAN_ANALYSIS_LIMIT", _message(tier, "analyses"),
            {"tier": tier, "metric": "analyses_per_month", "used": used["analyses_this_month"],
             "limit": limits["analyses_per_month"]},
        )


def ensure_image_quota(user_id: str, count: int, repo=None, now: float | None = None) -> None:
    """生图前校验：当月已生成张数 + 本次张数 ≤ 上限。"""
    repo = repo or get_repository()
    tier = current_tier(user_id, repo=repo, now=now)
    check_image_count(tier, usage(user_id, repo=repo, now=now)["images_this_month"], count)


def check_image_count(tier: str, used: int, count: int) -> None:
    limits = limits_for_tier(tier)
    want = max(0, int(count))
    if used + want > limits["images_per_month"]:
        raise QuotaExceeded(
            "PLAN_IMAGE_LIMIT", _message(tier, "images"),
            {"tier": tier, "metric": "images_per_month", "used": used, "requested": want,
             "limit": limits["images_per_month"]},
        )


def can_request_plan(current: str, plan_id: str) -> bool:
    """升级申请只允许申请比当前等级更高的付费档（basic→pro/team，pro→team）。"""
    return TIER_RANK.get(plan_id, -1) > TIER_RANK.get(current, 0)
