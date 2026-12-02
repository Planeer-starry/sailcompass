"""改写与版本路由：协商改写 / 版本列表 / 删除历史 / 重算质检。"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...agents import llm_config
from ...domain.revision import (
    DEMO_QUALITY,
    recheck_quality_business,
    revise as revise_business,
)
from ...storage import memory as task_manager
from ._deps import agent_cfg, force_demo, to_response
from ._access import is_visible, viewer
from .schemas import RecheckRequest, RevisionDeleteRequest, ReviseRequest

router = APIRouter()


@router.post("/api/revise")
def revise(req: ReviseRequest, request: Request):
    """协商改写：只改当前段；insight/listing 只重跑第 4 段质检，不重跑前两段"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    viewer(request)
    current = task_manager.get_task(req.task_id)
    # 保留旧接口的字段校验顺序：任务不存在时交给 domain 返回 400/404；
    # 仅当任务存在但不属于当前会话时返回 404。
    if current is not None and not is_visible(request, current):
        return JSONResponse(status_code=404, content={"ok": False, "error": "任务不存在"})
    demo = forced or not llm_config.text_ready(cfg)
    payload = revise_business(
        req.task_id, req.section, req.instruction,
        demo=demo, cfg=agent_cfg(cfg),
    )
    return to_response(payload)


@router.get("/api/revisions/{task_id}/{section}")
def list_revisions(task_id: str, section: str, request: Request):
    """读取某段当前内容与历史版本列表（历史只存旧版，当前版在 result 里）"""
    task = task_manager.get_task(task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"ok": False, "error": "任务不存在"})
    result = task.get("result", {})
    current_version = task_manager.get_current_version(task_id, section)
    return {
        "ok": True,
        "section": section,
        "current": result.get(section, ""),
        "current_time": task_manager.get_section_time(task_id, section) or task.get("created"),
        "current_version": current_version,
        "history": task_manager.get_revisions(task_id, section),
        "limit": task_manager.MAX_REVISIONS,
    }


@router.post("/api/revisions/{task_id}/{section}/delete")
def delete_revisions(task_id: str, section: str, req: RevisionDeleteRequest, request: Request):
    """删除指定历史版本（可多选）；当前版本不在历史里，不受影响"""
    task = task_manager.get_task(task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"ok": False, "error": "任务不存在"})
    if not req.versions:
        return JSONResponse(status_code=400, content={"ok": False, "error": "请先勾选要删除的历史版本"})
    removed = task_manager.delete_revisions(task_id, section, req.versions)
    return {"ok": True, "removed": removed, "history": task_manager.get_revisions(task_id, section)}


@router.post("/api/recheck-quality")
def recheck_quality(req: RecheckRequest, request: Request):
    """只重算第 4 段质检，不改前两段。"""
    current = task_manager.get_task(req.task_id)
    if current is None or not is_visible(request, current):
        return JSONResponse(status_code=404, content={"ok": False, "error": "任务不存在"})
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    demo = forced or not llm_config.text_ready(cfg)
    payload = recheck_quality_business(req.task_id, demo=demo, cfg=agent_cfg(cfg))
    return to_response(payload)