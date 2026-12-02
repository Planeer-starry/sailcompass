"""安全加固：CORS 白名单、App-Key 校验、LLM 路径限流与上传图片魔数嗅探。

所有开关均按请求实时读取环境变量，进程内无需重启即可在测试中 monkeypatch 生效；
未配置时一律放行（默认关闭），避免影响既有行为。
"""
from __future__ import annotations

import os
import re
import threading
import time
from collections import deque
from typing import Mapping, Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

CORS_ENV = "SECURITY_CORS_ORIGINS"
APP_KEY_ENV = "SECURITY_APP_KEY"
RATE_LIMIT_ENV = "SECURITY_RATE_LIMIT"

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
V1_PREFIX = "/api/v1/"

APP_KEY_MESSAGE = "缺少或错误的 X-App-Key"
RATE_LIMIT_MESSAGE = "请求过于频繁，请稍后再试"

RATE_WINDOW_SECONDS = 60.0

_V1_LLM_RE = re.compile(
    r"^/api/v1/(?:translate|translate/ocr|images/generate|images/analyze|images/analyze-table"
    r"|intent/parse|settings/test|ask"
    r"|competitors/import|competitors/compare"
    r"|tasks/[^/]+/chat|tasks/[^/]+/quality/recheck)$"
)
_LEGACY_LLM_PATHS = frozenset(
    {
        "/api/translate",
        "/api/generate-image",
        "/api/analyze-image",
        "/api/parse-intent",
        "/api/chat",
        "/api/ask",
        "/api/test-config",
    }
)

JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG"

_rate_buckets: dict[tuple[str, str], deque[float]] = {}
_rate_lock = threading.Lock()


def _env(env: Optional[Mapping[str, str]]) -> Mapping[str, str]:
    return os.environ if env is None else env


def _error_body(path: str, code: str, message: str) -> dict:
    """v1 走统一错误模型；旧 /api/* 保持字符串 error 形状。"""
    if path.startswith(V1_PREFIX):
        return {"error": {"code": code, "message": message, "details": {}}}
    return {"error": message}


def _header(headers: Mapping[str, str], name: str) -> str:
    value = headers.get(name)
    if value is None:
        value = headers.get(name.lower())
    return (value or "").strip()


def resolve_cors_origins(env: Optional[Mapping[str, str]] = None) -> list[str]:
    """SECURITY_CORS_ORIGINS 逗号分隔；空 → []（仅同源，不再放行 *）。"""
    raw = str(_env(env).get(CORS_ENV, "") or "")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def check_app_key(method: str, path: str, headers: Mapping[str, str]) -> Optional[tuple[int, dict]]:
    """写接口(/api/* 的 POST/PUT/PATCH/DELETE)校验 X-App-Key；未配置密钥时不拦截。"""
    expected = os.getenv(APP_KEY_ENV, "").strip()
    if not expected:
        return None
    if method.upper() not in WRITE_METHODS or not path.startswith("/api/"):
        return None
    if _header(headers, "X-App-Key") == expected:
        return None
    return 401, _error_body(path, "UNAUTHORIZED", APP_KEY_MESSAGE)


def is_llm_path(path: str) -> bool:
    """是否消耗模型配额的路径（v1 与旧 /api/* 两套）。"""
    return bool(_V1_LLM_RE.match(path)) or path in _LEGACY_LLM_PATHS


def _rate_limits(env: Optional[Mapping[str, str]] = None) -> Optional[tuple[int, int]]:
    """解析 "10/120" 为 (llm, other)；空或非法 → None（关闭限流）。"""
    raw = str(_env(env).get(RATE_LIMIT_ENV, "") or "").strip()
    if not raw:
        return None
    parts = raw.split("/")
    if len(parts) != 2:
        return None
    try:
        llm_limit, other_limit = int(parts[0].strip()), int(parts[1].strip())
    except ValueError:
        return None
    if llm_limit <= 0 and other_limit <= 0:
        return None
    return llm_limit, other_limit


def check_rate_limit(client_ip: str, path: str) -> Optional[tuple[int, dict]]:
    """按 (ip, 类别) 做 60s 滑动窗口计数，超限返回 429。"""
    limits = _rate_limits()
    if limits is None:
        return None
    category = "llm" if is_llm_path(path) else "other"
    limit = limits[0] if category == "llm" else limits[1]
    if limit <= 0:
        return None

    now = time.monotonic()
    cutoff = now - RATE_WINDOW_SECONDS
    key = (client_ip or "unknown", category)
    with _rate_lock:
        hits = _rate_buckets.setdefault(key, deque())
        while hits and hits[0] <= cutoff:
            hits.popleft()
        if len(hits) >= limit:
            return 429, _error_body(path, "RATE_LIMITED", RATE_LIMIT_MESSAGE)
        hits.append(now)
    return None


def reset_rate_limits() -> None:
    """清空限流计数，供测试隔离使用。"""
    with _rate_lock:
        _rate_buckets.clear()


def client_ip(request) -> str:
    """X-Forwarded-For 首段（反代场景）优先，否则取直连地址。"""
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def sniff_image_kind(head: bytes) -> Optional[str]:
    """按文件头魔数判定图片类型，只认 JPEG / PNG。"""
    if not head:
        return None
    if head.startswith(PNG_MAGIC):
        return "png"
    if head.startswith(JPEG_MAGIC):
        return "jpeg"
    return None


class AppKeyMiddleware(BaseHTTPMiddleware):
    """X-App-Key 校验；未配置 SECURITY_APP_KEY 时透明放行。"""

    async def dispatch(self, request, call_next):
        verdict = check_app_key(request.method, request.url.path, request.headers)
        if verdict is not None:
            status, body = verdict
            return JSONResponse(status_code=status, content=body)
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """LLM 路径与其它路径分档限流；未配置 SECURITY_RATE_LIMIT 时透明放行。"""

    async def dispatch(self, request, call_next):
        verdict = check_rate_limit(client_ip(request), request.url.path)
        if verdict is not None:
            status, body = verdict
            return JSONResponse(status_code=status, content=body)
        return await call_next(request)