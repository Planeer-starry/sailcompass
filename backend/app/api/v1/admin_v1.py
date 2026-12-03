"""M23 管理端全局用量统计路由：仅管理员可访问（未登录 401 / 非管理员 403）。"""
from fastapi import APIRouter, Query, Request

from ... import auth
from ...domain import admin_usage
from ...storage.repository import get_repository
from .errors import ApiError

router = APIRouter()


@router.get("/api/v1/admin/usage")
def admin_usage_v1(
    request: Request,
    days: int = 7,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
):
    """全局模型调用用量与成本统计（供后台管理界面使用，本次仅接口）。

    - days 只允许 7/30/90（默认 7）；from/to（ISO 日期，业务时区）完整给出时优先于 days；
    - 权限：未登录 401 AUTH_REQUIRED / 失效会话 401 SESSION_EXPIRED / 非管理员 403 FORBIDDEN；
    - 聚合语义与任务级 usage 一致：tokens 缺值传播为 null、成本读落库计费快照；
      无真实数据或 X-Force-Mode: demo 时返回 demo=true 空结构。
    """
    identity = auth.principal(request)
    if identity != "admin":
        if identity == "visitor":
            # 携带失效 Cookie 与完全未登录分别给出可行动的错误码（沿用现有惯例）。
            if auth.is_stale_session(request):
                raise ApiError("SESSION_EXPIRED", "登录会话已失效，请重新登录", 401)
            raise ApiError("AUTH_REQUIRED", "请先登录管理员账号", 401)
        raise ApiError("FORBIDDEN", "仅管理员可查看全局用量统计", 403)
    force_demo = (request.headers.get("X-Force-Mode") or "").strip().lower() == "demo"
    try:
        return admin_usage.build_admin_usage(
            get_repository(), days=days, from_str=from_, to_str=to, force_demo=force_demo,
        )
    except admin_usage.RangeValidationError as exc:
        raise ApiError("VALIDATION_ERROR", exc.message, 400, {"field": exc.field}) from exc