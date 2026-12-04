"""M24c Skill 生命周期路由：项目内置 Skill 与导入副本的停用/启用。

- PATCH /api/v1/skills/project/{skill_id}/lifecycle：仅管理员（四态鉴权同 admin_v1.py）；
- PATCH /api/v1/skills/imports/{import_id}/lifecycle：仅导入所有者（admin 访问他人导入同样 404）。
校验顺序：登录/权限 → 存在/归属 → body 校验 → 乐观锁（乐观锁在域层 set_enabled 内）。
"""
import json
from pathlib import Path

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from ... import auth
from ...domain import skills_lifecycle as lc
from ...storage.repository import get_repository
from .errors import ApiError

router = APIRouter()

_MANIFEST_PATH = Path(__file__).resolve().parents[2] / "skills_manifest.json"


def _require_admin(request: Request) -> str:
    """管理员四态鉴权：未登录 401 AUTH_REQUIRED / 失效 Cookie 401 SESSION_EXPIRED / 非管理员 403。"""
    identity = auth.principal(request)
    if identity != "admin":
        if identity == "visitor":
            # 携带失效 Cookie 与完全未登录分别给出可行动的错误码（沿用 admin_v1 惯例）。
            if auth.is_stale_session(request):
                raise ApiError("SESSION_EXPIRED", "登录会话已失效，请重新登录", 401)
            raise ApiError("AUTH_REQUIRED", "请先登录管理员账号", 401)
        raise ApiError("FORBIDDEN", "仅管理员可管理 Skill 生命周期", 403)
    return auth.current_user_id(request)


def _require_session(request: Request) -> str:
    """返回当前登录账号 id；未登录/身份无效 401 AUTH_REQUIRED，失效 Cookie 401 SESSION_EXPIRED。"""
    identity = auth.principal(request)
    if identity in ("user", "admin"):
        user_id = auth.current_user_id(request)
        if user_id:
            return user_id
    if auth.is_stale_session(request):
        raise ApiError("SESSION_EXPIRED", "登录已失效，请重新登录", 401)
    raise ApiError("AUTH_REQUIRED", "请先登录", 401)


def _manifest_skill_ids() -> set[str]:
    """manifest 条目 id 集合；清单不可用或条目缺 id 时返回空集（存在性一律不通过）。"""
    try:
        with _MANIFEST_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return set()
    skills = data.get("skills") if isinstance(data, dict) else None
    if not isinstance(skills, list):
        return set()
    return {
        item["id"]
        for item in skills
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item["id"]
    }


def _check_body(payload: dict) -> tuple[bool, int]:
    """body 校验：enabled 必须为布尔、expected_revision 必须为整数（bool 不计为整数）。"""
    enabled = payload.get("enabled")
    expected = payload.get("expected_revision")
    if not isinstance(enabled, bool):
        raise ApiError("VALIDATION_ERROR", "enabled 必须为布尔值", 400, {"field": "enabled"})
    if not isinstance(expected, int) or isinstance(expected, bool):
        raise ApiError("VALIDATION_ERROR", "expected_revision 必须为整数", 400, {"field": "expected_revision"})
    return enabled, expected


def _map_lifecycle_error(exc: lc.SkillLifecycleError) -> ApiError:
    """域层错误映射：存在性/归属统一 404（跨账号隔离不泄露存在性），乐观锁 409，其余 400。"""
    if isinstance(exc, (lc.LifecycleNotFoundError, lc.LifecycleOwnershipError)):
        return ApiError("NOT_FOUND", "Skill 不存在", 404)
    if isinstance(exc, lc.LifecycleRevisionConflictError):
        return ApiError("LIFECYCLE_REVISION_CONFLICT", str(exc), 409)
    return ApiError("VALIDATION_ERROR", str(exc), 400)


def _lifecycle_response(result: dict) -> JSONResponse:
    """set_enabled 返回行 → {"lifecycle": {id, enabled, revision}}。"""
    return JSONResponse(
        content={
            "lifecycle": {
                "id": result["id"],
                "enabled": result["enabled"],
                "revision": result["revision"],
            }
        }
    )


@router.patch("/api/v1/skills/project/{skill_id}/lifecycle")
def patch_project_skill_lifecycle(
    request: Request, skill_id: str, payload: dict = Body(default={})
):
    """停用/启用项目内置 Skill（仅管理员）；id 必须存在于 skills_manifest.json 条目 id。"""
    operator_id = _require_admin(request)
    if skill_id not in _manifest_skill_ids():
        raise ApiError("NOT_FOUND", "Skill 不存在", 404)
    enabled, expected = _check_body(payload)
    repo = get_repository()
    try:
        result = lc.set_enabled(
            repo, skill_id, "project", enabled, expected, operator_id, owner_id=None
        )
    except lc.SkillLifecycleError as exc:
        raise _map_lifecycle_error(exc) from exc
    return _lifecycle_response(result)


@router.patch("/api/v1/skills/imports/{import_id}/lifecycle")
def patch_import_skill_lifecycle(
    request: Request, import_id: str, payload: dict = Body(default={})
):
    """停用/启用自己的导入副本；不存在或属于他人一律 404（跨账号隔离）。"""
    user_id = _require_session(request)
    repo = get_repository()
    # 只查当前账号的导入：他人记录天然不在列表内，存在性与归属一步完成。
    if not any(row.get("id") == import_id for row in repo.list_skill_imports(user_id)):
        raise ApiError("NOT_FOUND", "Skill 不存在", 404)
    enabled, expected = _check_body(payload)
    try:
        result = lc.set_enabled(
            repo, import_id, "import", enabled, expected, user_id, owner_id=user_id
        )
    except lc.SkillLifecycleError as exc:
        raise _map_lifecycle_error(exc) from exc
    return _lifecycle_response(result)