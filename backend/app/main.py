"""出海罗盘 SailCompass · 应用装配层（中间件 + 静态资源 + 路由挂载）"""
import asyncio
import logging
import time
from contextlib import asynccontextmanager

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
from .api.v1.metrics import router as metrics_router
from .auth import OriginGuardMiddleware, ensure_admin_seeded
from .api.v1.errors import (
    ApiError,
    api_error_handler,
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from .config import FRONTEND_DIR
from .domain.report_jobs import recover_reports
from .observability.metrics import MetricsMiddleware
from .security import AppKeyMiddleware, RateLimitMiddleware, resolve_cors_origins
from .storage.db import init_db

@asynccontextmanager
async def lifespan(_app):
    async def check():
        try:
            await asyncio.to_thread(recover_reports)
        except Exception:
            logging.getLogger(__name__).exception("Report lease recovery deferred to next scan")

    async def monitor():
        while True:
            await asyncio.sleep(60)
            await check()

    await check()
    monitor_task = asyncio.create_task(monitor())
    try:
        yield
    finally:
        monitor_task.cancel()
        await asyncio.gather(monitor_task, return_exceptions=True)


app = FastAPI(title="出海罗盘 SailCompass", lifespan=lifespan)

# 安全中间件开关均由 env 动态读取（未配置即关闭），响应形状见 app/security.py
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(AppKeyMiddleware)
app.add_middleware(OriginGuardMiddleware)
app.add_middleware(RateLimitMiddleware)
# X-Request-ID：覆盖全应用（含旧 /api/*、静态）
app.add_middleware(RequestIdMiddleware)
# 指标：位于安全中间件外层，401/429 等短路响应也会被计入
app.add_middleware(MetricsMiddleware)
# CORS 最后添加 = 最外层：短路响应（401/429）也能带上跨域头；只放行白名单，默认 [] 即仅同源
app.add_middleware(
    CORSMiddleware,
    allow_origins=resolve_cors_origins(),
    allow_methods=["*"],
    allow_headers=["*"],
)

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


# 前端静态根：Vite 构建产物 frontend/dist（M5b 已删除旧的 frontend-legacy，不再回退）
FRONTEND_DIST_DIR = FRONTEND_DIR / "dist"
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
    # 前端未构建：不挂 /static（API 照常可用），首页会提示先 npm run build
    pass

# 全部业务路由：前缀写在各路由路径字面里（/api/...）
app.include_router(api_router)
# M6a 可观测指标（Prometheus 文本）
app.include_router(metrics_router)

# 装配时建表（sqlite/pg 生效；memory backend 时 init_db 内部直接跳过）
init_db()
# 账号系统启用时幂等初始化管理员（未配置密码则不创建，保持既有行为）
ensure_admin_seeded()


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
    """dist 存在则返回；未构建（测试/开发环境）时返回 None，不抛错"""
    if (FRONTEND_DIST_DIR / "index.html").is_file():
        return FRONTEND_DIST_DIR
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
