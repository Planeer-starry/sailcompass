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


# 前端静态根：优先 Vite 构建产物 frontend/dist；未构建（开发/测试环境）时回退旧站 frontend-legacy
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"
FRONTEND_LEGACY_DIR = FRONTEND_DIR.parent / "frontend-legacy"
# 生图固定落盘 frontend/generated（见 app/demo/image.py），单独映射以免切到 dist 根后 /static/generated 404
FRONTEND_GENERATED_DIR = FRONTEND_DIR / "generated"


def _has_dist() -> bool:
    return (FRONTEND_DIST_DIR / "index.html").is_file()


# 静态资源只挂子路径，绝不挂根路径（避免吞掉 /api/* 路由）。
# /static/generated 先注册：Starlette 按注册顺序匹配，须先于 /static 根。
app.mount(
    "/static/generated",
    NoCacheStaticFiles(directory=str(FRONTEND_GENERATED_DIR), check_dir=False),
    name="static-generated",
)
if _has_dist():
    # dist 存在：/static 服务构建产物，Vite base='/' 的资源经 /assets/* 单独挂载
    app.mount(
        "/static",
        NoCacheStaticFiles(directory=str(FRONTEND_DIST_DIR), check_dir=False),
        name="static",
    )
    app.mount(
        "/assets",
        NoCacheStaticFiles(directory=str(FRONTEND_DIST_DIR / "assets"), check_dir=False),
        name="assets",
    )
else:
    # 未构建：回退旧站，保持既有 /static/* 引用可用
    app.mount(
        "/static",
        NoCacheStaticFiles(directory=str(FRONTEND_LEGACY_DIR), check_dir=False),
        name="static",
    )

# 全部业务路由：前缀写在各路由路径字面里（/api/...）
app.include_router(api_router)

# 装配时建表（sqlite/pg 生效；memory backend 时 init_db 内部直接跳过）
init_db()


# 静态资源版本号：进程启动时刻（模块级常量）。重启即变 → 链接变 → 浏览器强制拉新文件；部署本来就要重启，等于"部署即生效"，零维护
BUILD_ID = str(int(time.time()))
app.state.build_id = BUILD_ID


def _render_frontend(frontend_dir):
    """读 <frontend_dir>/index.html 并把 __BUILD_ID__ 占位符替换为启动版本号

    html 本身也加 no-cache（与静态资源同策略）：防止浏览器导航缓存钉住旧版本号链接。
    """
    html = (frontend_dir / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(
        html.replace("__BUILD_ID__", BUILD_ID),
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


def _active_frontend_dir():
    """dist 优先，其次 legacy；两者都不存在（测试/未构建）时返回 None，不抛错"""
    for candidate in (FRONTEND_DIST_DIR, FRONTEND_LEGACY_DIR):
        if (candidate / "index.html").is_file():
            return candidate
    return None


@app.get("/")
def index():
    """首页：读构建产物或旧站 index.html，并替换构建版本号"""
    frontend_dir = _active_frontend_dir()
    if frontend_dir is None:
        return HTMLResponse(
            "<!doctype html><meta charset='utf-8'><title>SailCompass</title>"
            "<p>前端尚未构建：请先在 frontend/ 执行 npm run build。</p>",
            headers={"Cache-Control": "no-cache, must-revalidate"},
        )
    return _render_frontend(frontend_dir)


if __name__ == "__main__":
    # 启动方式（在项目根目录执行）：python -m backend.app.main
    # 绑 0.0.0.0：部署到云服务器后外网（浏览器）才能访问；绑 127.0.0.1 只有服务器自己能访问
    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=8000)