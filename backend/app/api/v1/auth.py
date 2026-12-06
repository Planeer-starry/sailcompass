"""登录会话路由（M12a）：GET / POST / DELETE /api/v1/auth/session。

返回结构仅含公开身份字段与三项 AI 能力，响应一律 Cache-Control: no-store。
"""
from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ... import auth
from ...agents import llm_config
from .errors import ApiError
from .schemas import LoginRequest

router = APIRouter()

VISITOR_AI = {"text": False, "vision": False, "image": False}

MAX_USERNAME_LEN = 64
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
    return {"user": user, "ai": _capabilities(role, user["id"])}


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    return response


@router.get("/api/v1/auth/session")
def get_session(request: Request):
    """恢复登录态：访客 / 过期 Cookie 一律返回 user:null + ai 全 false。"""
    sess = auth.current_session(request)
    if sess is None:
        body = {"user": None, "ai": dict(VISITOR_AI)}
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
    # 会话固定防护：登录成功即撤销请求携带的旧会话并轮换出全新标识
    auth.revoke_token(auth._cookie_token(request))
    token, token_hash = auth.new_session_token()
    auth.create_session(token_hash, user["id"])

    response = JSONResponse(content=_payload(auth.public_user(user), user["role"]))
    auth.apply_session_cookie(response, request, token)
    return _no_store(response)


@router.delete("/api/v1/auth/session")
def logout_session(request: Request):
    """注销：撤销服务端会话 + 删除 Cookie，幂等返回 204。"""
    auth.revoke_token(auth._cookie_token(request))
    response = Response(status_code=204)
    auth.clear_session_cookie(response)
    return _no_store(response)
