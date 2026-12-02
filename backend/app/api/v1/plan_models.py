"""专业版 AI 模型选择路由（M18）：GET / PATCH /api/v1/plans/ai-models。

- 需登录；无权益读取返回 can_select=false、三空数组、三 null；写入无权益 403；
- 字段无效 / 能力不匹配 422；提交期间模型下架 409；
- 响应 Cache-Control: private, no-store。
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ... import auth
from ...domain import entitlements
from ...domain import plan_models as pm
from ...storage.repository import get_repository
from .errors import ApiError
from .schemas import PlanModelSelectionRequest

router = APIRouter()

NO_STORE = {"Cache-Control": "private, no-store"}


def _require_login(request: Request) -> str:
    """返回当前登录账号 id；未登录 401（失效 Cookie 用 SESSION_EXPIRED）。"""
    identity = auth.principal(request)
    if identity in ("user", "admin"):
        user_id = auth.current_user_id(request)
        if user_id:
            return user_id
    if auth.is_stale_session(request):
        raise ApiError("SESSION_EXPIRED", "登录已失效，请重新登录", 401)
    raise ApiError("UNAUTHORIZED", "请先登录", 401)


def _empty_catalog() -> dict:
    """无权益时的空目录：三空数组 + 三 null。"""
    return {
        "can_select": False,
        "options": {"text": [], "vision": [], "image": []},
        "selections": {"text": None, "vision": None, "image": None},
    }


@router.get("/api/v1/plans/ai-models")
def get_plan_models(request: Request):
    """读取当前账号的专业版模型目录与选择。"""
    user_id = _require_login(request)
    repo = get_repository()
    if not entitlements.has_pro_entitlement(user_id, repo=repo):
        return JSONResponse(content=_empty_catalog(), headers=NO_STORE)
    options = pm.platform_model_options()
    selections = pm.resolved_selections(user_id, repo, options)
    return JSONResponse(
        content={"can_select": True, "options": options, "selections": selections},
        headers=NO_STORE,
    )


@router.patch("/api/v1/plans/ai-models")
def patch_plan_models(req: PlanModelSelectionRequest, request: Request):
    """整体校验并保存三项能力选择。"""
    user_id = _require_login(request)
    repo = get_repository()
    if not entitlements.has_pro_entitlement(user_id, repo=repo):
        raise ApiError("FORBIDDEN", "当前账号没有模型选择权限", 403)

    options = pm.platform_model_options()
    try:
        normalized = pm.validate_submission(req.selections, options)
    except pm.PlanModelSelectionError as exc:
        code = "MODEL_UNAVAILABLE" if exc.status == 409 else "VALIDATION_ERROR"
        raise ApiError(code, str(exc), exc.status, {"field": exc.field})

    saved = pm.save_selections(user_id, normalized, repo)
    return JSONResponse(content={"selections": saved}, headers=NO_STORE)