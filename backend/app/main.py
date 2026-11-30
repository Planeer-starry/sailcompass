"""出海罗盘 SailCompass · 应用装配层（中间件 + 静态资源 + 路由挂载）"""
import time

import uvicorn
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.v1 import router as api_router
from .api.v1._reqid import RequestIdMiddleware
from .api.v1.errors import (
    ApiError,
    api_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from .config import FRONTEND_DIR
from .settings import get_settings
from .storage.db import init_db

app = FastAPI(title="出海罗盘 SailCompass")

_settings = get_settings()
_cors_origins = [origin.strip() for origin in _settings.security_cors_origins.split(",") if origin.strip()] or ["*"]

# CORS 来源由 SECURITY_CORS_ORIGINS 配置（逗号分隔，默认 *）
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
# 静态资源（尤其 400KB 的 Tailwind 运行时）启用 gzip：慢网络下页面样式不会加载一半而错位
app.add_middleware(GZipMiddleware, minimum_size=1024)
# X-Request-ID：覆盖全应用（含旧 /api/*、静态）
app.add_middleware(RequestIdMiddleware)

# 统一错误模型：仅 /api/v1/* 生效；旧 /api/* 由各处理器按 path 分流保持原形状
app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)


class NoCacheStaticFiles(StaticFiles):
    """静态文件禁用缓存：开发期改完立即生效，部署后也不会拿到旧版。

    no-cache = 可以缓存但每次使用前必须向服务器确认（有 304 协商，不全量重下）。
    file_response 在本机 starlette 为同步方法，覆盖它可同时给 200 与 304 加头。
    """

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp


# 静态资源只挂子路径，绝不挂根路径（避免吞掉 /api/* 路由）
app.mount("/static", NoCacheStaticFiles(directory=str(FRONTEND_DIR)), name="static")

# 全部业务路由：前缀写在各路由路径字面里（/api/...）
app.include_router(api_router)

# 装配时建表（sqlite/pg 生效；memory backend 时 init_db 内部直接跳过）
init_db()


# 静态资源版本号：进程启动时刻（模块级常量）。重启即变 → 链接变 → 浏览器强制拉新文件；部署本来就要重启，等于"部署即生效"，零维护
BUILD_ID = str(int(time.time()))
app.state.build_id = BUILD_ID


def _render_frontend(frontend_dir):
    """读 index.html 并把 __BUILD_ID__ 占位符替换为启动版本号

    html 本身也加 no-cache（与静态资源同策略）：防止浏览器导航缓存钉住旧版本号链接。
    """
    html = (frontend_dir / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(
        html.replace("__BUILD_ID__", BUILD_ID),
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


@app.get("/")
def index():
    """首页：读取 frontend/index.html 并替换构建版本号"""
    return _render_frontend(FRONTEND_DIR)


if __name__ == "__main__":
    # 启动方式（在项目根目录执行）：python -m backend.app.main
    # 绑 0.0.0.0：部署到云服务器后外网（浏览器）才能访问；绑 127.0.0.1 只有服务器自己能访问
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000)