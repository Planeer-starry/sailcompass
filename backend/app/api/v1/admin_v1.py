"""管理端路由（仅启用中的管理员）。"""
import time
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Query, Request, Response

from ... import auth
from ...domain import admin_console
from ...domain import admin_usage
from ...domain import dashboard
from ...storage.repository import AdminOpError, get_repository
from .errors import ApiError
from .schemas import AdminMembershipActionRequest, AdminUserStatusRequest

router = APIRouter()


def _require_admin(request: Request) -> dict:
    """门控：仅启用中的管理员可访问（X-App-Key 与 legacy 均不获得管理权限）。

    未登录 401 AUTH_REQUIRED / 失效会话 401 SESSION_EXPIRED / 其余身份 403 FORBIDDEN。
    """
    identity = auth.principal(request)
    if identity != "admin":
        if identity == "visitor":
            # 携带失效 Cookie 与完全未登录分别给出可行动的错误码（沿用现有惯例）。
            if auth.is_stale_session(request):
                raise ApiError("SESSION_EXPIRED", "登录会话已失效，请重新登录", 401)
            raise ApiError("AUTH_REQUIRED", "请先登录管理员账号", 401)
        raise ApiError("FORBIDDEN", "仅管理员可访问管理接口", 403)
    user = (auth.current_session(request) or {}).get("user") or {}
    if (user.get("status") or "active") != "active":
        # 纵深防御：管理员账号状态异常时按会话失效处理（正常流程中管理员不受停用影响）
        raise ApiError("SESSION_EXPIRED", "登录会话已失效，请重新登录", 401)
    return user


def _apply_common_headers(response: Response, request: Request) -> str:
    """管理响应统一 private, no-store 缓存头；返回全局中间件校验过的有效请求编号。

    X-Request-ID 由 RequestIdMiddleware 统一校验（无效时生成新值）并写入响应头，
    本函数仅复用同一编号供审计记录（文档 2 节）。
    """
    response.headers["Cache-Control"] = "private, no-store"
    return getattr(request.state, "request_id", "") or admin_console.validate_request_id(None)


def _console_error(exc: admin_console.AdminConsoleError) -> ApiError:
    return ApiError(exc.code, exc.message, exc.status, exc.details)


def _rejected_audit(repo, actor: dict, action: str, target_type: str, target_id: str,
                    request_id: str, reason: str, now: float) -> None:
    """业务拒绝事件独立写入（无业务事务可回滚；写入失败不影响拒绝响应）。"""
    admin_console.record_rejected_audit(repo, actor, action, target_type, target_id,
                                        request_id, reason, now=now)


@router.get("/api/v1/admin/overview")
def admin_overview_v1(request: Request, response: Response):
    """运营概览四指标：accounts / active_pro / tasks_24h / failed_tasks_24h。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        return admin_console.build_overview(get_repository())
    except AdminOpError:
        raise
    except Exception as exc:  # 统计失败转 5xx，绝不把异常显示为 0
        raise ApiError("SERVICE_UNAVAILABLE", "统计服务暂时不可用", 503) from exc


@router.get("/api/v1/admin/task-activity")
def admin_task_activity_v1(request: Request, response: Response, days: int = 7):
    """按北京时间返回全平台真实报告的每日创建数，只返回聚合值。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        window = admin_usage.resolve_range(days, None, None)
    except admin_usage.RangeValidationError as exc:
        raise ApiError("VALIDATION_ERROR", exc.message, 400, {"field": exc.field}) from exc
    counts = get_repository().admin_task_activity(window["from_ts"], window["days"])
    first = date.fromisoformat(window["from"])
    return {"points": [
        {"date": (first + timedelta(days=index)).isoformat(), "count": count}
        for index, count in enumerate(counts)
    ]}


@router.get("/api/v1/admin/plans")
def admin_plans_v1(request: Request, response: Response):
    """读取已发布的套餐目录，不返回账号升级申请或支付标识。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    catalog = dashboard.build_plans(None, get_repository())["plans"]
    return {"plans": [
        {field: plan[field] for field in ("id", "name", "description", "price_label", "features")}
        for plan in catalog
    ]}


@router.get("/api/v1/admin/users")
def admin_users_v1(request: Request, response: Response, q: str = "",
                   limit: int = 20, cursor: str | None = Query(default=None)):
    """账号列表：created_at DESC, id DESC 稳定排序；q 匹配 username（不区分大小写）或 id。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        return admin_console.build_admin_lists(get_repository(), "users", q, limit, cursor, time.time())
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc


@router.get("/api/v1/admin/account-directory")
def admin_account_directory_v1(
    request: Request, response: Response, q: str = "", limit: int = 20,
    cursor: str | None = None, status: Literal["", "active", "disabled"] = "",
    plan: Literal["", "basic", "pro"] = "",
):
    """账号与当前套餐的联合查询，在分页前执行筛选。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        return admin_console.build_account_directory(get_repository(), q, limit, cursor, time.time(), status, plan)
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc


@router.patch("/api/v1/admin/users/{user_id}")
def admin_user_status_v1(user_id: str, req: AdminUserStatusRequest, request: Request, response: Response):
    """账号启停：乐观锁版本递增，停用同事务撤销全部会话并写成功审计。"""
    actor = _require_admin(request)
    repo = get_repository()
    request_id = _apply_common_headers(response, request)
    now = time.time()
    action = "user.disable"
    try:
        status = (req.status or "").strip()
        if status not in admin_console.ACCOUNT_STATUSES:
            raise admin_console.AdminConsoleError("VALIDATION_ERROR", "status 只允许 active 或 disabled", 400, {"field": "status"})
        reason = admin_console.validate_reason(req.reason)
        if req.expected_version < 0:
            raise admin_console.AdminConsoleError("VALIDATION_ERROR", "expected_version 需为非负整数", 400, {"field": "expected_version"})
        action = "user.disable" if status == "disabled" else "user.enable"
        result = repo.admin_update_user_status(
            user_id, status, req.expected_version, actor, request_id, reason, now,
        )
    except AdminOpError as exc:
        _rejected_audit(repo, actor, action, "user", user_id, request_id,
                        (req.reason or "").strip(), now)
        raise ApiError(exc.code, exc.message, exc.status, exc.details) from exc
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc
    return {"user": admin_console.admin_user_view(result["user"])}


@router.get("/api/v1/admin/memberships")
def admin_memberships_v1(request: Request, response: Response, q: str = "",
                         limit: int = 20, cursor: str | None = Query(default=None)):
    """权益列表：以普通账号为主左连接权益，从未开通 → none/version=0。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        return admin_console.build_admin_lists(get_repository(), "memberships", q, limit, cursor, time.time())
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc


@router.post("/api/v1/admin/memberships/{user_id}/actions")
def admin_membership_action_v1(user_id: str, req: AdminMembershipActionRequest,
                               request: Request, response: Response):
    """权益动作 grant/extend/revoke：乐观锁 + 状态机校验 + 同事务成功审计。"""
    actor = _require_admin(request)
    repo = get_repository()
    request_id = _apply_common_headers(response, request)
    now = time.time()
    action = "membership.grant"
    try:
        action = f"membership.{(req.action or '').strip()}"
        if (req.action or "").strip() not in admin_console.MEMBERSHIP_ACTIONS:
            raise admin_console.AdminConsoleError(
                "VALIDATION_ERROR", "action 只允许 grant、extend 或 revoke", 400, {"field": "action"})
        reason = admin_console.validate_reason(req.reason, minimum=2)
        if req.expected_version < 0:
            raise admin_console.AdminConsoleError("VALIDATION_ERROR", "expected_version 需为非负整数", 400, {"field": "expected_version"})
        plan_id = (getattr(req, "plan", "") or "").strip()
        if plan_id and plan_id not in ("pro", "team"):
            raise admin_console.AdminConsoleError(
                "VALIDATION_ERROR", "plan 只允许 pro 或 team", 400, {"field": "plan"})
        result = repo.admin_membership_action(
            user_id, (req.action or "").strip(), req.duration_days, req.expected_version,
            actor, request_id, reason, now, plan_id=plan_id or "pro",
        )
    except AdminOpError as exc:
        _rejected_audit(repo, actor, action if action.startswith("membership.") else "membership.grant",
                        "membership", user_id, request_id, (req.reason or "").strip(), now)
        raise ApiError(exc.code, exc.message, exc.status, exc.details) from exc
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc
    membership = admin_console.admin_membership_view(result["user"], result["membership"], now)
    return {"membership": membership}


@router.get("/api/v1/admin/models")
def admin_models_v1(request: Request, response: Response, q: str = "",
                    limit: int = 20, cursor: str | None = Query(default=None)):
    """平台模型只读列表：来自部署配置，刷新绝不调用供应商探活；不暴露 base_url/密钥。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    items = admin_console.admin_model_items()
    after_key = None
    try:
        after_key = admin_console.decode_cursor(cursor, "models", admin_console.normalize_q(q))
        limit_value = admin_console.clamp_limit(limit)
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc
    if after_key:
        # models 列表固定按能力排序且量级极小，游标仅做绑定校验（内容不随筛选变化）
        items = [item for item in items if (item["capability"], item["id"]) >= after_key]
    page = items[:limit_value]
    next_cursor = None
    if len(items) > limit_value and page:
        last = page[-1]
        next_cursor = admin_console.encode_cursor("models", admin_console.normalize_q(q), (last["capability"], last["id"]))
    return {"items": page, "next_cursor": next_cursor}


@router.get("/api/v1/admin/audit")
def admin_audit_v1(request: Request, response: Response, q: str = "",
                   limit: int = 20, cursor: str | None = Query(default=None)):
    """审计日志：occurred_at DESC, id DESC；q 匹配操作者/动作代码或中文名/目标编号。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        return admin_console.build_admin_lists(get_repository(), "audit", q, limit, cursor, time.time())
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc


@router.get("/api/v1/admin/audit-records")
def admin_audit_records_v1(
    request: Request, response: Response, q: str = "", limit: int = 20, cursor: str | None = None,
    actor: str = Query(default="", max_length=100), action: str = Query(default="", max_length=100),
    from_: str | None = Query(default=None, alias="from"), to: str | None = None,
):
    """查询完整审计记录，按北京时间筛选，并保持原有字段白名单。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    try:
        return admin_console.build_audit_records(get_repository(), q, limit, cursor, actor, action, from_, to)
    except admin_console.AdminConsoleError as exc:
        raise _console_error(exc) from exc


@router.get("/api/v1/admin/usage")
def admin_usage_v1(
    request: Request,
    response: Response,
    days: int = 7,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
):
    """全局模型调用用量与成本统计（M23）。

    - days 只允许 7/30/90（默认 7）；from/to（ISO 日期，业务时区）完整给出时优先于 days；
    - 聚合语义与任务级 usage 一致：tokens 缺值传播为 null、成本读落库计费快照；
      无真实数据或 X-Force-Mode: demo 时返回 demo=true 空结构；
    - M25：统一管理员会话校验与 private, no-store 缓存策略。
    """
    _require_admin(request)
    _apply_common_headers(response, request)
    force_demo = (request.headers.get("X-Force-Mode") or "").strip().lower() == "demo"
    try:
        return admin_usage.build_admin_usage(
            get_repository(), days=days, from_str=from_, to_str=to, force_demo=force_demo,
        )
    except admin_usage.RangeValidationError as exc:
        raise ApiError("VALIDATION_ERROR", exc.message, 400, {"field": exc.field}) from exc


@router.get("/api/v1/admin/usage-breakdown")
def admin_usage_breakdown_v1(
    request: Request,
    response: Response,
    days: int = 7,
    from_: str | None = Query(default=None, alias="from"),
    to: str | None = Query(default=None),
    model: str | None = Query(default=None, max_length=256),
    tool: str | None = Query(default=None, max_length=128),
):
    """按已记录的模型与业务阶段筛选用量，并返回可按币种排序的聚合行。"""
    _require_admin(request)
    _apply_common_headers(response, request)
    force_demo = (request.headers.get("X-Force-Mode") or "").strip().lower() == "demo"
    try:
        return admin_usage.build_admin_usage(
            get_repository(), days, from_, to, force_demo, breakdown=True, model=model, tool=tool,
        )
    except admin_usage.RangeValidationError as exc:
        raise ApiError("VALIDATION_ERROR", exc.message, 400, {"field": exc.field}) from exc

@router.get("/api/v1/admin/cache/stats")
def admin_cache_stats_v1(request: Request, response: Response):
    """M44：模型缓存与降级统计（仅管理员）。

    条目和计数均为当前进程口径。
    """
    _require_admin(request)
    _apply_common_headers(response, request)
    return admin_cache_stats_payload()


def admin_cache_stats_payload() -> dict:
    """统计负载与 agents.cache 解耦导入点（便于测试桩替换）。"""
    from ...agents import cache as llm_cache

    return llm_cache.cache_stats()
