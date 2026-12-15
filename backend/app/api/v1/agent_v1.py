"""Agent 3.0 对外别名与工具目录（后端）。

- GET  /api/v1/agent/tools                 工具注册中心目录（需要登录）
- POST /api/v1/agent/plans                  等价于 POST /api/v1/planner（预览计划 / 发确认凭据）
- GET  /api/v1/agent/plans/{plan_id}        等价于 GET /api/v1/planner/{plan_id}
- POST /api/v1/agent/plans/{plan_id}/execute 等价于 POST /api/v1/planner/{plan_id}/execute

实现完全复用 planner_v1；别名只做转发，不新增写路径，不改变既有契约。
"""
from fastapi import APIRouter, BackgroundTasks, Request, Response

from ...domain import tool_registry
from . import planner_v1
from ._access import viewer
from .errors import ApiError

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


@router.get("/tools")
def list_tools(request: Request, response: Response):
    """工具注册中心目录：enabled 的工具才是 Planner 可调度的受限工具。"""
    if viewer(request) not in ("admin", "user"):
        raise ApiError("AUTH_REQUIRED", "登录后才能查看工具目录。", 401)
    response.headers["Cache-Control"] = "private, no-store"
    return {**tool_registry.summary(), "tools": tool_registry.catalog()}


@router.post("/plans")
def create_plan(body: planner_v1.Preview, request: Request, response: Response):
    return planner_v1.preview(body, request, response)


@router.get("/plans/{plan_id}")
def get_plan(plan_id: str, request: Request, response: Response):
    return planner_v1.status(plan_id, request, response)


@router.post("/plans/{plan_id}/execute")
def execute_plan(plan_id: str, body: planner_v1.Approval, request: Request, response: Response,
                 background: BackgroundTasks):
    return planner_v1.execute(plan_id, body, request, response, background)
