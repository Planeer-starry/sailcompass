"""M24c 合规变化检查路由：4 个端点，仅管理员（四态鉴权同 admin_v1.py）。

- GET /api/v1/compliance/watch：能力位 + 最近一次 Check 投影（无任何检查时 latest=null）；
- POST /api/v1/compliance/watch/scans：发起检查（幂等，进行中返回同一 Check），202；
- GET /api/v1/compliance/watch/scans/{id}：轮询单次检查，不存在 404 SCAN_NOT_FOUND；
- POST /api/v1/compliance/watch/scans/{id}/apply：应用候选更新（域层先全量校验后写入）。
"""
from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from ... import auth
from ...domain import compliance_watch as cw
from ...storage.repository import get_repository
from .errors import ApiError

router = APIRouter()


def _require_admin(request: Request) -> str:
    """管理员四态鉴权：未登录 401 AUTH_REQUIRED / 失效 Cookie 401 SESSION_EXPIRED / 非管理员 403。"""
    identity = auth.principal(request)
    if identity != "admin":
        if identity == "visitor":
            # 携带失效 Cookie 与完全未登录分别给出可行动的错误码（沿用 admin_v1 惯例）。
            if auth.is_stale_session(request):
                raise ApiError("SESSION_EXPIRED", "登录会话已失效，请重新登录", 401)
            raise ApiError("AUTH_REQUIRED", "请先登录管理员账号", 401)
        raise ApiError("FORBIDDEN", "仅管理员可执行合规检查", 403)
    return auth.current_user_id(request)


def _map_watch_error(exc: cw.ComplianceWatchError) -> ApiError:
    """域层错误 → API 错误映射（C-WATCH-DOMAIN@1 冻结的 7 类）。"""
    if isinstance(exc, cw.ScanNotFoundError):
        return ApiError("SCAN_NOT_FOUND", str(exc), 404)
    if isinstance(exc, cw.ScanNotCompletedError):
        return ApiError("SCAN_NOT_COMPLETED", str(exc), 409)
    if isinstance(exc, cw.ApplyValidationError):
        return ApiError("VALIDATION_ERROR", str(exc), 400)
    if isinstance(exc, cw.CandidateNotFoundError):
        return ApiError("CANDIDATE_NOT_FOUND", str(exc), 404)
    if isinstance(exc, cw.CandidateNotReadyError):
        return ApiError("CANDIDATE_NOT_READY", str(exc), 409)
    if isinstance(exc, cw.LifecycleRevisionConflictError):
        return ApiError("LIFECYCLE_REVISION_CONFLICT", str(exc), 409)
    if isinstance(exc, cw.SkillDisabledError):
        return ApiError("SKILL_DISABLED", str(exc), 409)
    # 合同冻结的 7 类之外不应出现；兜底向上抛出走全局 unhandled handler（500）。
    raise exc


@router.get("/api/v1/compliance/watch")
def get_compliance_watch(request: Request):
    """合规检查概览：能力位与最近一次 Check（created_at 倒序首个），无任何检查时 latest=null。"""
    _require_admin(request)
    repo = get_repository()
    scans = repo.list_compliance_scans()
    latest = cw.build_check_payload(repo, scans[0]) if scans else None
    return JSONResponse(content={"can_scan": True, "can_apply": True, "latest": latest})


@router.post("/api/v1/compliance/watch/scans")
def start_compliance_scan(request: Request):
    """发起合规检查；body 忽略。已有 queued/running 检查时幂等返回同一 Check。"""
    _require_admin(request)
    repo = get_repository()
    scan = cw.get_scan_manager().start_scan(repo)
    return JSONResponse(status_code=202, content={"scan": cw.build_check_payload(repo, scan)})


@router.get("/api/v1/compliance/watch/scans/{scan_id}")
def get_compliance_scan(request: Request, scan_id: str):
    """查询单次检查（queued/running 期间轮询入口）；不存在 404 SCAN_NOT_FOUND。"""
    _require_admin(request)
    repo = get_repository()
    scan = repo.get_compliance_scan(scan_id)
    if scan is None:
        raise ApiError("SCAN_NOT_FOUND", "检查不存在", 404)
    return JSONResponse(content={"scan": cw.build_check_payload(repo, scan)})


@router.post("/api/v1/compliance/watch/scans/{scan_id}/apply")
def apply_compliance_updates(request: Request, scan_id: str, payload: dict = Body(default={})):
    """应用候选更新：updates 由域层全量校验后事务写入；幂等重复提交返回已有结果。"""
    operator_id = _require_admin(request)
    repo = get_repository()
    try:
        check, status = cw.get_scan_manager().apply_updates(
            repo, scan_id, payload.get("updates"), operator_id
        )
    except cw.ComplianceWatchError as exc:
        raise _map_watch_error(exc) from exc
    return JSONResponse(status_code=status, content={"scan": check})