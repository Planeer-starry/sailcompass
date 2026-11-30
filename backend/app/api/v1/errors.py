"""统一错误模型：仅对 /api/v1/* 生效，旧 /api/* 形状保持不变。"""
from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

V1_PREFIX = "/api/v1/"


class ApiError(Exception):
    """业务异常：携带错误码、文案、状态码与可选细节。"""

    def __init__(self, code: str, message: str, status: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details


def _error_body(code: str, message: str, details: dict | None = None) -> dict:
    return {"error": {"code": code, "message": message, "details": details or {}}}


def _is_v1(request: Request) -> bool:
    return request.url.path.startswith(V1_PREFIX)


async def api_error_handler(request: Request, exc: ApiError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content=_error_body(exc.code, exc.message, exc.details))


async def validation_exception_handler(request: Request, exc: RequestValidationError):
    if not _is_v1(request):
        return await request_validation_exception_handler(request, exc)
    return JSONResponse(
        status_code=422,
        content=_error_body("VALIDATION_ERROR", "请求参数不合法", {"errors": jsonable_encoder(exc.errors())}),
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    message = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    if not _is_v1(request):
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=getattr(exc, "headers", None))
    return JSONResponse(
        status_code=exc.status_code,
        content=_error_body(f"HTTP_{exc.status_code}", message),
        headers=getattr(exc, "headers", None),
    )


async def unhandled_exception_handler(request: Request, exc: Exception):
    if not _is_v1(request):
        return PlainTextResponse("Internal Server Error", status_code=500)
    return JSONResponse(status_code=500, content=_error_body("INTERNAL_ERROR", "服务内部错误"))