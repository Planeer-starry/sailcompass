"""账号注册及会话路由。

返回结构仅含公开身份字段与三项 AI 能力，响应一律 Cache-Control: no-store。
"""
from unicodedata import normalize

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ... import auth
from ...agents import llm_config
from ...storage.repository import UsernameTakenError, get_repository
from .errors import ApiError
from .schemas import LoginRequest, RegisterRequest

router = APIRouter()

VISITOR_AI = {"text": False, "vision": False, "image": False}

MAX_USERNAME_LEN = 64
MIN_REGISTER_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 256


def _capabilities(role: str, user_id: str = "") -> dict:
    """当前会话可调用的能力：admin / user 对应服务端模型配置的有效状态；
    visitor 一律全 false。

    M30 变更：普通账号也能使用平台已配置的模型能力（不再强制演示）。
    """
    if role not in ("admin", "user"):
        return dict(VISITOR_AI)
    cfg = llm_config.effective_user_config(user_id) if role == "user" else llm_config.env_config()
    return {
        "text": llm_config.text_ready(cfg),
        "vision": llm_config.vision_ready(cfg),
        "image": llm_config.image_ready(cfg),
    }


def _payload(user, role: str) -> dict:
    return {"user": user, "ai": _capabilities(role, user["id"]), "registration_enabled": True}


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


def _start_session(request: Request, user: dict, status_code: int = 200) -> JSONResponse:
    token, token_hash = auth.new_session_token()
    auth.create_session(token_hash, user["id"])
    auth.revoke_token(auth._cookie_token(request))
    response = JSONResponse(status_code=status_code, content=_payload(auth.public_user(user), user["role"]))
    auth.apply_session_cookie(response, request, token)
    return _no_store(response)


@router.get("/api/v1/auth/session")
def get_session(request: Request):
    """恢复登录态：访客 / 过期 Cookie 一律返回 user:null + ai 全 false。"""
    sess = auth.current_session(request)
    if sess is None:
        body = {"user": None, "ai": dict(VISITOR_AI)}
        if auth.auth_enabled():
            body["registration_enabled"] = True
    else:
        body = _payload(sess["user"], sess["user"]["role"])
    return _no_store(JSONResponse(content=body))


@router.post("/api/v1/auth/session")
def login_session(req: LoginRequest, request: Request):
    """登录：成功设置会话 Cookie 并返回会话结构；无效凭据统一 401。"""
    if not auth.auth_enabled():
        raise ApiError("AUTH_DISABLED", "账号系统未启用", 401)

    username = (req.username or "").strip()
    password = req.password or ""
    if len(username) > MAX_USERNAME_LEN or len(password) > MAX_PASSWORD_LEN:
        raise ApiError("VALIDATION_ERROR", "用户名或密码长度超出限制", 400)

    if not auth.login_allowed(request):
        raise ApiError("RATE_LIMITED", "登录尝试过多，请稍后再试", 429)

    auth.ensure_admin_seeded()
    user = auth.authenticate(username, password)
    if user is None:
        auth.record_login_failure(request)
        raise ApiError("INVALID_CREDENTIALS", "用户名或密码无效", 401)

    auth.reset_login_attempts()
    return _start_session(request, user)


def _username_suggestions(username: str, repo) -> list[str]:
    stem = username[:MAX_USERNAME_LEN - 3]
    reserved = normalize("NFKC", auth.admin_username()).casefold()
    suggestions = []
    for suffix in range(2, 12):
        candidate = f"{stem}_{suffix}"
        if normalize("NFKC", candidate).casefold() == reserved:
            continue
        if repo.get_user_by_username(candidate) is None:
            suggestions.append(candidate)
        if len(suggestions) == 3:
            break
    return suggestions


@router.post("/api/v1/auth/register", status_code=201, responses={
    400: {"description": "用户名或密码不符合要求"},
    401: {"description": "账号系统未启用"},
    403: {"description": "请求来源不可信"},
    409: {"description": "用户名已被使用或已有有效会话"},
    429: {"description": "注册尝试过多"},
})
def register(req: RegisterRequest, request: Request):
    """注册普通账号并建立登录会话。"""
    if not auth.auth_enabled():
        raise ApiError("AUTH_DISABLED", "账号系统未启用", 401)
    if auth.current_session(request) is not None:
        raise ApiError("ALREADY_SIGNED_IN", "请退出当前账号后再注册", 409)
    if not auth.allow_registration_attempt(request):
        raise ApiError("RATE_LIMITED", "注册尝试过多，请稍后再试", 429)

    username, password = req.username.strip(), req.password
    if not 1 <= len(username) <= MAX_USERNAME_LEN or not all(
        char.isalnum() or char in "_.-" for char in username
    ) or not any(char.isalnum() for char in username):
        raise ApiError("VALIDATION_ERROR", "用户名须包含字母、数字或汉字，可使用下划线、点和连字符", 400)
    if not MIN_REGISTER_PASSWORD_LEN <= len(password) <= MAX_PASSWORD_LEN or not password.strip():
        raise ApiError("VALIDATION_ERROR", "密码须为 8 至 256 个字符", 400)

    repo = get_repository()
    reserved = normalize("NFKC", auth.admin_username()).casefold()
    try:
        if normalize("NFKC", username).casefold() == reserved or repo.get_user_by_username(username) is not None:
            raise UsernameTakenError(username)
        user = auth.create_user(username, password, repository=repo)
    except UsernameTakenError as exc:
        raise ApiError("USERNAME_TAKEN", "该用户名已被使用", 409, {
            "suggestions": _username_suggestions(username, repo),
        }) from exc
    return _start_session(request, user, status_code=201)


@router.delete("/api/v1/auth/session")
def logout_session(request: Request):
    """注销：撤销服务端会话 + 删除 Cookie，幂等返回 204。"""
    auth.revoke_token(auth._cookie_token(request))
    response = Response(status_code=204)
    auth.clear_session_cookie(response)
    return _no_store(response)
