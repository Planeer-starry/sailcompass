"""个人 API 配置路由（M15）：GET / PUT / POST test / DELETE /api/v1/account/models。

权限：普通账号各自维护三类能力；管理员 403（用平台配置）；访客/未登录 401。
密钥只写不读：响应摘要仅含 base_url / model / configured，永不回显密钥。
"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ... import auth
from ...agents import llm_config
from ...domain import personal_models as pm
from ...secure_store import decrypt_secret, encrypt_secret
from ...storage.repository import get_repository
from .errors import ApiError
from .schemas import PersonalModelPutRequest

router = APIRouter()

NO_STORE = {"Cache-Control": "no-store"}


def _require_account(request: Request) -> str:
    """返回当前普通账号 user_id；管理员 403、访客与未登录 401。"""
    identity = auth.principal(request)
    if identity == "admin":
        raise ApiError("FORBIDDEN", "管理员使用平台配置，不能配置个人 API", 403)
    if identity == "user":
        user_id = auth.current_user_id(request)
        if not user_id:
            raise ApiError("SESSION_EXPIRED", "登录已失效，请重新登录", 401)
        return user_id
    raise ApiError("UNAUTHORIZED", "请先登录普通账号", 401)


def _summary(user_id: str) -> JSONResponse:
    """读取当前账号全部配置并组装摘要（含 no-store）。"""
    rows = get_repository().list_personal_models(user_id)
    content = pm.build_summary(rows)
    config = llm_config.effective_user_config(user_id)
    content["effective_ai"] = {kind: llm_config.capability_ready(config, kind) for kind in pm.KINDS}
    return JSONResponse(content=content, headers=NO_STORE)


def _validated_kind(kind: str) -> str:
    try:
        return pm.normalize_kind(kind)
    except pm.PersonalModelValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "不支持的模型能力", 400, exc.details)


@router.get("/api/v1/account/models")
def get_personal_models(request: Request):
    """读取本人三类模型配置。ai 表示个人配置，effective_ai 表示当前实际可用能力。"""
    return _summary(_require_account(request))


@router.put("/api/v1/account/models/{kind}")
def put_personal_model(kind: str, req: PersonalModelPutRequest, request: Request):
    """新建或修改某项配置；换地址必须提供新密钥，同地址可省略密钥沿用已存值。"""
    user_id = _require_account(request)
    kind = _validated_kind(kind)
    try:
        base_url = pm.validate_base_url(req.base_url)
        model = pm.validate_model(req.model)
        api_key = pm.validate_api_key(req.api_key)
    except pm.PersonalModelValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "配置字段不合法", 400, exc.details)

    repo = get_repository()
    existing = repo.get_personal_model(user_id, kind)
    if existing is None or existing.get("base_url") != base_url:
        if not api_key:
            raise ApiError("API_KEY_REQUIRED", "更换或新建地址时必须提供新密钥", 400, {"field": "api_key"})
        key_enc = encrypt_secret(api_key)
    else:
        key_enc = encrypt_secret(api_key) if api_key else existing.get("api_key_enc", "")
    repo.save_personal_model(user_id, kind, base_url, model, key_enc)
    return _summary(user_id)


@router.post("/api/v1/account/models/{kind}/test")
def test_personal_model(kind: str, request: Request):
    """使用当前账号已存配置做最小连通测试；不返回密钥与原始错误。"""
    user_id = _require_account(request)
    kind = _validated_kind(kind)
    repo = get_repository()
    cfg = repo.get_personal_model(user_id, kind)
    if cfg is None or not cfg.get("api_key_enc"):
        raise ApiError("MODEL_NOT_CONFIGURED", "尚未配置该能力", 400)
    api_key = decrypt_secret(cfg.get("api_key_enc", ""))
    if not api_key:
        raise ApiError("MODEL_NOT_CONFIGURED", "已存密钥不可用，请重新填写", 400)
    result = llm_config.test_llm_config(cfg.get("base_url", ""), api_key, cfg.get("model", ""), personal_kind=kind)
    if result.get("ok"):
        return {"ok": True, "latency_ms": int(result.get("latency_ms", 0) or 0)}
    return {"ok": False}


@router.delete("/api/v1/account/models/{kind}")
def delete_personal_model(kind: str, request: Request):
    """幂等移除某项配置与密钥，返回更新后的完整摘要。"""
    user_id = _require_account(request)
    kind = _validated_kind(kind)
    get_repository().delete_personal_model(user_id, kind)
    return _summary(user_id)
