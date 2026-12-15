"""首页运营面板与全局搜索路由（M15）。

8 个接口：overview / search / activity / notifications / read / strategies / plans / upgrade-requests。
数据按当前账号会话隔离：普通账号与管理员读取自己可见任务；访客与本地演示使用 demo / 空数据。
"""
from uuid import uuid4

from fastapi import APIRouter, Request

from ... import auth
from ...domain import dashboard as dash
from ...domain import entitlements

from ...storage.repository import get_repository
from ._access import viewer
from .errors import ApiError
from .schemas import UpgradeRequestModel

router = APIRouter()


def _identity(request: Request) -> tuple[str, str]:
    """返回 (principal, user_id)：仅有效账号会话才有 user_id。"""
    identity = auth.principal(request)
    user_id = auth.current_user_id(request) if identity in ("user", "admin") else ""
    return identity, user_id


@router.get("/api/v1/dashboard/overview")
def dashboard_overview(request: Request, days: int = 7):
    """运营指标与趋势；days 只允许 7/30/90。"""
    if days not in (7, 30, 90):
        raise ApiError("VALIDATION_ERROR", "days 只允许 7、30 或 90", 400, {"field": "days"})
    _, user_id = _identity(request)
    repo = get_repository()
    if not user_id:
        return dash.demo_overview(days)
    return dash.build_overview(days, user_id, repo)


@router.get("/api/v1/search")
def global_search(request: Request, q: str = "", limit: int = 8):
    """全局搜索：q 去空白后 1–60 字符；结果为 product 或 category。"""
    text = (q or "").strip()
    if not (1 <= len(text) <= 60):
        raise ApiError("VALIDATION_ERROR", "q 去空白后需为 1-60 字符", 400, {"field": "q"})
    _, user_id = _identity(request)
    return dash.build_search(text, limit, user_id or None, get_repository())


@router.get("/api/v1/dashboard/activity")
def dashboard_activity(request: Request, limit: int = 4, cursor: str | None = None):
    """近期动态：时间倒序，不透明 cursor 分页。"""
    _, user_id = _identity(request)
    if not user_id:
        return {"items": [], "next_cursor": None}
    return dash.build_activity(user_id, limit, cursor, get_repository())


@router.get("/api/v1/notifications")
def list_notifications(request: Request, limit: int = 8):
    """通知列表与当前账号全量未读数。"""
    _, user_id = _identity(request)
    if not user_id:
        return {"items": [], "unread_count": 0}
    return dash.build_notifications(user_id, limit, get_repository())


@router.patch("/api/v1/notifications/{notification_id}/read")
def read_notification(notification_id: str, request: Request):
    """标记通知已读，幂等并返回最新未读数。"""
    _, user_id = _identity(request)
    if not user_id:
        raise ApiError("UNAUTHORIZED", "请先登录普通账号", 401)
    repo = get_repository()
    if not dash.notification_belongs_to(user_id, notification_id, repo):
        raise ApiError("NOT_FOUND", "通知不存在", 404)
    repo.mark_notification_read(user_id, notification_id)
    return {"unread_count": dash.unread_count(user_id, repo)}


@router.get("/api/v1/dashboard/strategies")
def dashboard_strategies():
    """内置选品策略（静态内容，来源标注为内置运营策略）。"""
    return {"items": [dict(item) for item in dash.STRATEGIES], "demo": False}


@router.get("/api/v1/plans")
def list_plans(request: Request):
    """内置套餐与当前账号升级申请状态。"""
    viewer(request)
    identity, user_id = _identity(request)
    if identity == "admin":
        from ...domain import plan_limits
        return {"current_plan_id": plan_limits.TIER_TEAM, "plans": [],
                "quota": plan_limits.quota_snapshot(user_id, repo=get_repository()) if user_id else None}
    return dash.build_plans(user_id or None, get_repository())


@router.post("/api/v1/plans/upgrade-requests")
def create_upgrade_request(req: UpgradeRequestModel, request: Request):
    """套餐升级申请：同账号同套餐在途申请幂等返回同一 request_id。"""
    viewer(request)
    identity, user_id = _identity(request)
    if not user_id:
        raise ApiError("UNAUTHORIZED", "请先登录普通账号", 401)
    if identity == "admin":
        raise ApiError("FORBIDDEN", "管理员已具备专业版权益", 403)
    plan_id = (req.plan_id or "").strip()
    if not dash.plan_exists(plan_id):
        raise ApiError("VALIDATION_ERROR", "未知套餐", 400, {"field": "plan_id"})
    if plan_id == dash.CURRENT_PLAN_ID:
        raise ApiError("VALIDATION_ERROR", "当前已是该套餐", 400, {"field": "plan_id"})
    repo = get_repository()
    from ...domain import plan_limits
    current_tier = plan_limits.current_tier(user_id, repo=repo)
    if current_tier != plan_limits.TIER_BASIC and not plan_limits.can_request_plan(current_tier, plan_id):
        raise ApiError("PLAN_ALREADY_ACTIVE", "该套餐已开通或低于当前等级，请刷新套餐状态", 409)
    existing = repo.get_upgrade_request(user_id, plan_id)
    if existing is not None:
        return {"request_id": existing["request_id"], "status": existing["status"]}
    record = repo.create_upgrade_request("upg-" + uuid4().hex[:16], user_id, plan_id, "pending")
    # M25 行为变更：申请不再自动激活专业版权益，等待管理员在后台开通
    # （旧领取入口不得缩短或重复发放已有权益；同账号同套餐幂等语义保持不变）。
    return {"request_id": record["request_id"], "status": record["status"]}
