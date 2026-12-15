"""生成任务路由：创建任务与轮询状态。"""
from fastapi import APIRouter, BackgroundTasks, Request
from fastapi.responses import JSONResponse

from ...agents import llm_config
from ...domain.pipeline import run_demo_pipeline, run_pipeline
from ...domain.report_jobs import run_reserved
from .report_admission import admit_report
from .errors import ApiError
from ...domain.report_stream import PREVIEW_KEY
from ...storage import memory as task_manager
from ._deps import agent_cfg, force_demo
from ._access import is_visible, viewer
from .schemas import GenerateRequest, generate_to_info

router = APIRouter()


@router.post("/api/generate")
def generate(req: GenerateRequest, background_tasks: BackgroundTasks, request: Request):
    """创建任务并立刻返回 task_id：强制/自动演示走示例数据，否则跑 Agent"""
    forced = force_demo(request)
    viewer(request)
    cfg = llm_config.resolve_llm_config(request)
    if not req.product.strip():
        # 错误格式统一 {"error": ...}，不用 HTTPException 默认的 {"detail": ...}
        return JSONResponse(status_code=400, content={"error": "请先填写产品名称"})
    info = generate_to_info(req)
    demo = forced or not llm_config.text_ready(cfg)
    try:
        task_id, reservation = admit_report(request, info, forced, demo)
    except ApiError as exc:
        return JSONResponse(status_code=exc.status, content={"error": exc.message})
    if not reservation:
        return {"task_id": task_id}
    if demo:
        background_tasks.add_task(run_reserved, task_id, reservation, run_demo_pipeline)
    else:
        background_tasks.add_task(run_reserved, task_id, reservation, run_pipeline, info, agent_cfg(cfg))
    return {"task_id": task_id}


@router.get("/api/task/{task_id}")
def get_task_status(task_id: str, request: Request):
    """轮询端点：前端每 1.5 秒查一次；按会话归属校验。"""
    task = task_manager.get_task(task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    return {
        "status": task["status"],
        "stage": task["stage"],
        "progress": task["progress"],
        "result": {key: value for key, value in task["result"].items() if key not in (PREVIEW_KEY, "_agent_lease", "_request_hash")},
        "error": task["error"],
    }
