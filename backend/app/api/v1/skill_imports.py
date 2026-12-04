"""专业版 Skill 导入路由（M18）：GET / POST /api/v1/skills/imports。

M24c：GET 响应增加顶层 can_manage 与条目 lifecycle；POST 201 的 item 也含 lifecycle。

- 需登录普通账号或管理员；无导入权益 403；
- 单个 .md multipart 文件，校验扩展名 / 大小 / UTF-8 / 非空 / YAML 元数据；
- 同账号按内容 sha256 去重（数据库唯一约束兜底），重复 409；
- 响应 Cache-Control: private, no-store，按账号隔离。
"""
from uuid import uuid4

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import JSONResponse

from ... import auth
from ...domain import entitlements
from ...domain import skill_imports as si
from ...domain import skills_lifecycle as lc
from ...storage.repository import DuplicateSkillImportError, get_repository
from .errors import ApiError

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


@router.get("/api/v1/skills/imports")
def list_skill_imports(request: Request):
    """当前账号的导入记录（倒序）与是否可导入；会员到期后仍可读取自己的记录。"""
    user_id = _require_login(request)
    repo = get_repository()
    can_import = entitlements.has_pro_entitlement(user_id, repo=repo)
    items = []
    for row in repo.list_skill_imports(user_id):
        item = si.public_item(row)
        lifecycle = lc.current_lifecycle(repo, row["id"], "import")
        item["lifecycle"] = {
            "id": lifecycle["id"],
            "enabled": lifecycle["enabled"],
            "revision": lifecycle["revision"],
        }
        items.append(item)
    return JSONResponse(
        content={"can_import": can_import, "can_manage": True, "items": items}, headers=NO_STORE
    )


@router.post("/api/v1/skills/imports", status_code=201)
async def create_skill_import(request: Request, file: UploadFile = File(...)):
    """导入单个 UTF-8 Markdown Skill 文件。"""
    user_id = _require_login(request)
    repo = get_repository()
    if not entitlements.has_pro_entitlement(user_id, repo=repo):
        raise ApiError("FORBIDDEN", "当前账号没有导入权限", 403)

    try:
        display_name = si.check_filename(file.filename or "")
    except si.SkillImportValidationError as exc:
        raise ApiError("VALIDATION_ERROR", str(exc), exc.status, {"field": exc.field})

    data = await file.read()
    try:
        si.check_size(len(data))
        text = si.decode_text(data)
        name, description = si.parse_metadata(text)
    except si.SkillImportValidationError as exc:
        code = "FILE_TOO_LARGE" if exc.status == 413 else "VALIDATION_ERROR"
        raise ApiError(code, str(exc), exc.status, {"field": exc.field})

    digest = si.digest_of(data)
    if repo.get_skill_import_by_digest(user_id, digest) is not None:
        raise ApiError("DUPLICATE_SKILL", "当前账号已导入过相同内容的 Skill", 409)

    try:
        row = repo.create_skill_import(
            "skill-" + uuid4().hex[:16],
            user_id,
            name,
            description,
            display_name,
            text,
            digest,
        )
    except DuplicateSkillImportError:
        raise ApiError("DUPLICATE_SKILL", "当前账号已导入过相同内容的 Skill", 409)
    item = si.public_item(row)
    # 新建即启用且无 DB 行：lifecycle 直接字面投影（与 current_lifecycle 默认值一致）。
    item["lifecycle"] = {"id": row["id"], "enabled": True, "revision": 1}
    return JSONResponse(content={"item": item}, status_code=201, headers=NO_STORE)