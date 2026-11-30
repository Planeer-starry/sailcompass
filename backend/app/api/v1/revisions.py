"""改写与版本路由：协商改写 / 版本列表 / 删除历史 / 重算质检。"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...agents import llm_config, quality_check
from ...domain.revision import revise as revise_business
from ...storage import memory as task_manager
from ._deps import agent_cfg, force_demo, to_response
from .schemas import RecheckRequest, RevisionDeleteRequest, ReviseRequest

router = APIRouter()

# 演示模式质检占位结论：不调模型，只给结构占位
DEMO_QUALITY = (
    "# 交叉质检（演示）\n\n"
    "> 🔧 演示模式：未调用模型，以下为结构占位结论；接入模型后会逐条核对前三段。\n\n"
    "## 一、一致性\n- 市场洞察与上架文案的核心卖点方向一致（演示占位）\n\n"
    "## 二、可执行性\n- 合规表中标「需人工核实」的项需要逐条补依据（演示占位）\n\n"
    "## 三、建议\n- 导出前先处理红色风险项，再核对标题与五点的参数是否一致（演示占位）\n"
)


@router.post("/api/revise")
def revise(req: ReviseRequest, request: Request):
    """协商改写：只改当前段；insight/listing 只重跑第 4 段质检，不重跑前两段"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    demo = forced or not llm_config.text_ready(cfg)
    payload = revise_business(
        req.task_id, req.section, req.instruction,
        demo=demo, cfg=agent_cfg(cfg),
    )
    return to_response(payload)


@router.get("/api/revisions/{task_id}/{section}")
def list_revisions(task_id: str, section: str):
    """读取某段当前内容与历史版本列表（历史只存旧版，当前版在 result 里）"""
    task = task_manager.get_task(task_id)
    if task is None:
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
def delete_revisions(task_id: str, section: str, req: RevisionDeleteRequest):
    """删除指定历史版本（可多选）；当前版本不在历史里，不受影响"""
    task = task_manager.get_task(task_id)
    if task is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "任务不存在"})
    if not req.versions:
        return JSONResponse(status_code=400, content={"ok": False, "error": "请先勾选要删除的历史版本"})
    removed = task_manager.delete_revisions(task_id, section, req.versions)
    return {"ok": True, "removed": removed, "history": task_manager.get_revisions(task_id, section)}


@router.post("/api/recheck-quality")
def recheck_quality(req: RecheckRequest, request: Request):
    """只重算第 4 段质检，不改前两段。"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    demo = forced or not llm_config.text_ready(cfg)
    task = task_manager.get_task(req.task_id)
    if task is None:
        return JSONResponse(status_code=404, content={"ok": False, "error": "任务不存在"})
    result = task.get("result", {})
    if not result.get("insight") or not result.get("listing"):
        return JSONResponse(status_code=400, content={"ok": False, "error": "前两段还没有生成，无法重算质检"})
    current_quality = result.get("quality", "")
    current_version = task_manager.get_current_version(req.task_id, "quality")
    if current_quality and not any(item.get("version") == current_version for item in task_manager.get_revisions(req.task_id, "quality")):
        task_manager.add_revision(
            req.task_id, "quality", current_quality, "当前版本补存",
            time_value=task_manager.get_section_time(req.task_id, "quality") or task.get("created"),
            version=current_version,
        )
    if demo:
        quality = DEMO_QUALITY
    else:
        try:
            quality = quality_check(task.get("info", {}), result.get("insight", ""), result.get("listing", ""), result.get("compliance", []), cfg=agent_cfg(cfg))
        except Exception as e:
            return JSONResponse(status_code=500, content={"ok": False, "error": f"重算质检失败：{e}"})
    history_full = False
    if current_quality:
        current_version += 1
        if len(task_manager.get_revisions(req.task_id, "quality")) < task_manager.MAX_REVISIONS:
            task_manager.add_revision(
                req.task_id, "quality", quality,
                "重算质检", version=current_version,
            )
        else:
            history_full = True
        task_manager.set_current_version(req.task_id, "quality", current_version)
    task_manager.append_result(req.task_id, quality=quality)
    task_manager.set_section_time(req.task_id, "quality")
    return {"ok": True, "quality": quality, "revision": current_version, "demo": demo, "history_full": history_full}