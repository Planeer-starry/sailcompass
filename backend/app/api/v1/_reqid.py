"""X-Request-ID 中间件：透传或生成请求 ID，写入 request.state 与响应头，并记录访问日志。"""
import uuid

from starlette.middleware.base import BaseHTTPMiddleware

from ...observability.logging import get_logger

logger = get_logger("http")


class RequestIdMiddleware(BaseHTTPMiddleware):
    """为每个请求注入 X-Request-ID，并在开始/结束记录方法、路径、状态码。"""

    async def dispatch(self, request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        request.state.request_id = request_id
        logger.info("%s %s start request_id=%s", request.method, request.url.path, request_id)
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        logger.info("%s %s %s request_id=%s", request.method, request.url.path, response.status_code, request_id)
        return response