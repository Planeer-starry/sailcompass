"""登录会话与管理员模型权限（M12a）。

设计要点：
- 账号体系是否启用，由 ``SAILCOMPASS_ADMIN_PASSWORD`` 是否为空决定：
  未配置密码时完全不启用，保持既有行为（避免部署环境误锁死）。
- 口令用标准库 ``hashlib.scrypt`` 加盐哈希（不引入 argon2-cffi，规避额外原生依赖风险；
  scrypt 与 Argon2id 同属内存硬算法，强度满足本场景）。
- 服务端会话只存 token 的 sha256 哈希（数据库泄露也无法直接劫持会话）；
  登录成功轮换会话标识，防会话固定攻击。
- 权限只由服务端会话决定：浏览器提交的 X-Force-Mode / X-LLM-* / 角色字段均不参与提权。
- 迁移期兼容：携带有效 ``X-App-Key`` 的机器调用保留旧语义（``legacy``/``machine``）。
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import threading
import time
from collections import deque
from typing import Optional
from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .storage.repository import UsernameTakenError, get_repository

ADMIN_USERNAME_ENV = "SAILCOMPASS_ADMIN_USERNAME"
ADMIN_PASSWORD_ENV = "SAILCOMPASS_ADMIN_PASSWORD"
SESSION_TTL_ENV = "SAILCOMPASS_SESSION_TTL_SECONDS"
COOKIE_SECURE_ENV = "SAILCOMPASS_COOKIE_SECURE"
LOGIN_MAX_ENV = "SAILCOMPASS_LOGIN_MAX_ATTEMPTS"
APP_KEY_ENV = "SECURITY_APP_KEY"
CORS_ENV = "SECURITY_CORS_ORIGINS"

SESSION_COOKIE_NAME = "sailcompass_session"
DEFAULT_TTL_SECONDS = 7 * 24 * 3600
DEFAULT_LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60.0
REGISTRATION_WINDOW_SECONDS = 60.0
REGISTRATION_LIMIT_PER_CLIENT = 10
REGISTRATION_LIMIT_TOTAL = 60

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# scrypt 参数：N=2^14, r=8, p=1, dklen=64（约 16MB 内存，适合服务端按需校验）
_SCRYPT_N = 2 ** 14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 64
_SCRYPT_MAXMEM = 64 * 1024 * 1024

_login_failures: dict[str, deque[float]] = {}
_login_lock = threading.Lock()
_registration_attempts: deque[tuple[float, str]] = deque()
_registration_lock = threading.Lock()


# ---------------------------------------------------------------------------
# 配置读取（按请求实时读取，便于测试 monkeypatch 生效）
# ---------------------------------------------------------------------------
def admin_username() -> str:
    """管理员登录名，缺省 admin。"""
    return (os.getenv(ADMIN_USERNAME_ENV, "admin") or "admin").strip() or "admin"


def admin_password() -> str:
    """管理员初始密码；为空表示不启用账号系统。"""
    return os.getenv(ADMIN_PASSWORD_ENV, "") or ""


def auth_enabled() -> bool:
    """账号系统是否启用：配置了管理员密码即启用。"""
    return bool(admin_password().strip())


def session_ttl_seconds() -> int:
    """会话有效期（秒），缺省 7 天，非法或非正数回退缺省值。"""
    raw = (os.getenv(SESSION_TTL_ENV, "") or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_TTL_SECONDS
    return value if value > 0 else DEFAULT_TTL_SECONDS


def login_max_attempts() -> int:
    """登录失败允许次数（窗口内），缺省 5，<=0 视为不限流。"""
    raw = (os.getenv(LOGIN_MAX_ENV, "") or "").strip()
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_LOGIN_MAX_ATTEMPTS
    return value


def _cors_origins() -> list[str]:
    raw = (os.getenv(CORS_ENV, "") or "").strip()
    return [item.strip() for item in raw.split(",") if item.strip()]


# ---------------------------------------------------------------------------
# 口令哈希（hashlib.scrypt，加盐）
# ---------------------------------------------------------------------------
def hash_password(password: str, *, salt: Optional[bytes] = None) -> str:
    """生成 ``scrypt$N$r$p$salt_hex$hash_hex`` 格式的加盐口令哈希。"""
    salt = salt or secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=_SCRYPT_MAXMEM,
    )
    return f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """校验口令；格式非法或算法不符一律返回 False（异常不外泄）。"""
    try:
        algo, n, r, p, salt_hex, hash_hex = (stored or "").split("$")
        if algo != "scrypt":
            return False
        expected = bytes.fromhex(hash_hex)
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=bytes.fromhex(salt_hex),
            n=int(n),
            r=int(r),
            p=int(p),
            dklen=len(expected),
            maxmem=_SCRYPT_MAXMEM,
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(derived.hex(), hash_hex)


# ---------------------------------------------------------------------------
# 会话标识生成与哈希
# ---------------------------------------------------------------------------
def hash_token(token: str) -> str:
    """会话 token 的 sha256 十六进制哈希（落库的是它，不是明文）。"""
    return hashlib.sha256((token or "").encode("utf-8")).hexdigest()


def new_session_token() -> tuple[str, str]:
    """生成随机会话 token 与其哈希。"""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


# ---------------------------------------------------------------------------
# 账号初始化 / 认证
# ---------------------------------------------------------------------------
def ensure_admin_seeded(repository=None) -> Optional[dict]:
    """幂等初始化管理员：已存在同名账号则保留原账号与角色，不覆盖。"""
    if not auth_enabled():
        return None
    repo = repository or get_repository()
    username = admin_username()
    existing = repo.get_user_by_username(username)
    if existing is not None:
        return existing
    try:
        return repo.create_user(username=username, password_hash=hash_password(admin_password()), role="admin")
    except UsernameTakenError:
        return repo.get_user_by_username(username)


def create_user(username: str, password: str, role: str = "user", repository=None) -> dict:
    """部署侧受控创建普通账号（测试与初始化使用）。"""
    repo = repository or get_repository()
    return repo.create_user(username=username, password_hash=hash_password(password), role=role)


def authenticate(username: str, password: str, repository=None) -> Optional[dict]:
    """校验用户名口令；用户不存在或密码错误都返回 None（调用方统一 401）。"""
    repo = repository or get_repository()
    user = repo.get_user_by_username(username)
    if user is None:
        return None
    if not verify_password(password, user.get("password_hash", "")):
        return None
    if (user.get("status") or "active") != "active":
        # M25：停用账号拒绝登录（与凭据错误同响应，不向调用方泄露账号状态差异）
        return None
    return user


def public_user(user: dict) -> dict:
    """只暴露公开身份字段（绝不含口令哈希）。"""
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "status": user.get("status") or "active",
    }


# ---------------------------------------------------------------------------
# 服务端会话读写
# ---------------------------------------------------------------------------
def create_session(token_hash: str, user_id: str, ttl: Optional[int] = None) -> None:
    now = time.time()
    get_repository().create_session(
        token_hash=token_hash,
        user_id=user_id,
        created_at=now,
        expires_at=now + (ttl or session_ttl_seconds()),
    )


def revoke_token(token: str) -> None:
    """撤销某 token 对应的服务端会话（幂等，异常吞掉）。"""
    if not token:
        return
    try:
        get_repository().delete_session(hash_token(token))
    except Exception:
        pass


def _cookie_token(request) -> str:
    """从请求 Cookie 读取会话 token；无 Cookie 返回空串。"""
    cookies = getattr(request, "cookies", None) or {}
    try:
        return (cookies.get(SESSION_COOKIE_NAME) or "").strip()
    except AttributeError:
        return ""


def current_session(request) -> Optional[dict]:
    """按 Cookie 解析有效会话；过期或用户已删除则当作访客并清理。"""
    if not auth_enabled():
        return None
    token = _cookie_token(request)
    if not token:
        return None
    repo = get_repository()
    record = repo.get_session_by_token_hash(hash_token(token))
    if record is None:
        return None
    if float(record.get("expires_at", 0) or 0) <= time.time():
        repo.delete_session(record["token_hash"])
        return None
    user = repo.get_user_by_id(record["user_id"])
    if user is None:
        repo.delete_session(record["token_hash"])
        return None
    if (user.get("status") or "active") != "active":
        # M25：停用账号的会话视为失效（纵深防御——即便会话漏撤销也不能继续使用）
        repo.delete_session(record["token_hash"])
        return None
    return {"user": public_user(user), "session": record}


def current_user_id(request) -> str:
    """当前有效账号会话的用户 id；访客 / legacy / machine 无账号会话返回空串。"""
    sess = current_session(request)
    return sess["user"]["id"] if sess else ""


def is_stale_session(request) -> bool:
    """请求携带会话 Cookie 但会话无效/已过期（用于业务路由返回 401 SESSION_EXPIRED）。"""
    if not auth_enabled():
        return False
    if not _cookie_token(request):
        return False
    return current_session(request) is None


# ---------------------------------------------------------------------------
# 请求身份判定（权限的唯一来源）
# ---------------------------------------------------------------------------
def _valid_app_key(headers) -> bool:
    """请求是否携带配置中的有效 X-App-Key（未配置密钥则视为无机器身份）。"""
    expected = (os.getenv(APP_KEY_ENV, "") or "").strip()
    if not expected:
        return False
    value = headers.get("X-App-Key") or headers.get("x-app-key") or ""
    return value.strip() == expected


def principal(request) -> str:
    """返回请求身份：legacy / admin / user / machine / visitor。

    - legacy：账号系统未启用，沿用旧行为。
    - admin：有效管理员会话。
    - user：有效普通账号会话。
    - machine：携带有效 X-App-Key 的机器调用（迁移兼容）。
    - visitor：其余访客。
    """
    state = getattr(request, "state", None)
    cached = getattr(state, "_sc_principal", None) if state is not None else None
    if cached is not None:
        return cached

    if not auth_enabled():
        result = "legacy"
    else:
        sess = current_session(request)
        role = (sess or {}).get("user", {}).get("role")
        if sess is not None and role == "admin":
            result = "admin"
        elif sess is not None and role == "user":
            result = "user"
        elif _valid_app_key(getattr(request, "headers", {}) or {}):
            result = "machine"
        else:
            result = "visitor"

    if state is not None:
        try:
            state._sc_principal = result
        except Exception:
            pass
    return result


# ---------------------------------------------------------------------------
# Cookie 属性
# ---------------------------------------------------------------------------
def cookie_secure(request) -> bool:
    """Cookie 是否加 Secure。

    生产（https）必须 Secure；开发走 http 时放宽（否则浏览器不回传 Cookie）。
    显式环境变量 SAILCOMPASS_COOKIE_SECURE 优先；否则按请求协议 / X-Forwarded-Proto 判断。
    """
    raw = (os.getenv(COOKIE_SECURE_ENV, "") or "").strip().lower()
    if raw in ("1", "true", "yes"):
        return True
    if raw in ("0", "false", "no"):
        return False
    headers = getattr(request, "headers", {}) or {}
    proto = (headers.get("X-Forwarded-Proto") or "").strip().lower()
    if proto:
        return proto == "https"
    try:
        return request.url.scheme == "https"
    except Exception:
        return False


def apply_session_cookie(response, request, token: str) -> None:
    """设置会话 Cookie：HttpOnly + SameSite=Strict + Path=/；Secure 依环境判定。"""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=session_ttl_seconds(),
        path="/",
        httponly=True,
        secure=cookie_secure(request),
        samesite="strict",
    )


def clear_session_cookie(response) -> None:
    """删除会话 Cookie（值留空 + 过期）。"""
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")


# ---------------------------------------------------------------------------
# 登录尝试限流
# ---------------------------------------------------------------------------
def _client_key(request) -> str:
    headers = getattr(request, "headers", {}) or {}
    forwarded = (headers.get("X-Forwarded-For") or "").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    client = getattr(request, "client", None)
    return getattr(client, "host", "") or "unknown"


def login_allowed(request) -> bool:
    """当前客户端是否仍可尝试登录（超阈值返回 False）。"""
    limit = login_max_attempts()
    if limit <= 0:
        return True
    now = time.time()
    key = _client_key(request)
    with _login_lock:
        hits = _login_failures.setdefault(key, deque())
        while hits and hits[0] <= now - LOGIN_WINDOW_SECONDS:
            hits.popleft()
        return len(hits) < limit


def record_login_failure(request) -> None:
    """记录一次登录失败（按客户端 IP 滑动窗口）。"""
    if login_max_attempts() <= 0:
        return
    with _login_lock:
        _login_failures.setdefault(_client_key(request), deque()).append(time.time())


def reset_login_attempts() -> None:
    """清空登录失败计数（测试隔离用）。"""
    with _login_lock:
        _login_failures.clear()


def allow_registration_attempt(request) -> bool:
    """Count attempts atomically before hashing, using the ASGI client address."""
    client = request.client.host if request.client else "unknown"
    with _registration_lock:
        now = time.monotonic()
        cutoff = now - REGISTRATION_WINDOW_SECONDS
        while _registration_attempts and _registration_attempts[0][0] <= cutoff:
            _registration_attempts.popleft()
        if len(_registration_attempts) >= REGISTRATION_LIMIT_TOTAL:
            return False
        if sum(address == client for _, address in _registration_attempts) >= REGISTRATION_LIMIT_PER_CLIENT:
            return False
        _registration_attempts.append((now, client))
        return True


# ---------------------------------------------------------------------------
# 同源校验（仅账号系统启用时对浏览器 Cookie 写请求生效）
# ---------------------------------------------------------------------------
def _is_trusted_origin(request) -> bool:
    headers = getattr(request, "headers", {}) or {}
    origin = (headers.get("Origin") or headers.get("origin") or "").strip()
    if not origin:
        return False
    if origin in _cors_origins():
        return True
    try:
        parsed = urlsplit(origin)
    except ValueError:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    host = (headers.get("Host") or headers.get("host") or "").strip()
    if not host:
        try:
            host = request.url.netloc
        except Exception:
            host = ""
    return parsed.netloc == host


def check_origin(request) -> bool:
    """返回 True 表示应拒绝（403），False 表示放行。

    仅账号系统启用时校验；注册、登录和注销始终校验；其它写请求仅当携带会话 Cookie
    时校验（无 Cookie 的 X-App-Key 机器调用不校验，保证迁移兼容）。
    """
    if not auth_enabled():
        return False
    if request.method.upper() not in WRITE_METHODS:
        return False
    path = getattr(request.url, "path", "")
    if not path.startswith("/api/"):
        return False
    has_cookie = bool(_cookie_token(request))
    is_auth_path = path in {"/api/v1/auth/session", "/api/v1/auth/register"}
    if not is_auth_path and not has_cookie:
        return False
    return not _is_trusted_origin(request)


class OriginGuardMiddleware(BaseHTTPMiddleware):
    """可信同源校验中间件：拒绝缺失或不可信 Origin 的账号相关写请求（403）。"""

    async def dispatch(self, request, call_next):
        if check_origin(request):
            return JSONResponse(
                status_code=403,
                content={
                    "error": {
                        "code": "FORBIDDEN",
                        "message": "不可信的请求来源",
                        "details": {},
                    }
                },
            )
        return await call_next(request)
