"""任务流式进度（SSE）：轮询 Repository 门面，推送 status/section/done 事件。

与 backend 无关：只读 `task_manager.get_task`，memory/sqlite 两种实现行为一致。
保留 `/api/task/{id}` 轮询作为降级通道。
"""
import json
import time
from typing import Iterator

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from ...storage import memory as task_manager

router = APIRouter()

SECTIONS = ("insight", "listing", "compliance", "quality")

# 轮询间隔 0.3s：前端体验上近实时，同时避免空转压垮只读查询
POLL_INTERVAL_SECONDS = 0.3

# 心跳 15s：穿过反向代理/网关的空闲超时，避免连接被判死
HEARTBEAT_SECONDS = 15.0

# 总超时 600s：最长任务也够用，超时后关闭连接让前端回落轮询
TOTAL_TIMEOUT_SECONDS = 600.0

SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


def _format_event(event: str, data: dict) -> str:
    """SSE 帧：每个事件一行 event、一行 data，空行结束。"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _section_chars(content) -> int:
    """已生成体量：合规段是行列表，按序列化长度计。"""
    if isinstance(content, str):
        return len(content)
    return len(json.dumps(content, ensure_ascii=False))


def _event_stream(task_id: str) -> Iterator[str]:
    started_at = time.monotonic()
    last_ping_at = started_at
    last_status = None
    sent_sections: set[str] = set()

    while True:
        now = time.monotonic()
        if now - started_at >= TOTAL_TIMEOUT_SECONDS:
            return

        task = task_manager.get_task(task_id)
        if task is None:
            # 任务被 cleanup 删除：无法再推事件，直接结束（前端靠轮询兜底）
            return

        snapshot = {
            "status": task["status"],
            "stage": task["stage"],
            "progress": task["progress"],
        }
        if snapshot != last_status:
            yield _format_event("status", snapshot)
            last_status = snapshot

        result = task.get("result") or {}
        for section in SECTIONS:
            if section in sent_sections or not result.get(section):
                continue
            sent_sections.add(section)
            yield _format_event(
                "section", {"section": section, "chars": _section_chars(result[section])}
            )

        if task["status"] in ("done", "failed"):
            yield _format_event(
                "done", {"status": task["status"], "error": task.get("error", "")}
            )
            return

        if now - last_ping_at >= HEARTBEAT_SECONDS:
            yield ": ping\n\n"
            last_ping_at = now

        time.sleep(POLL_INTERVAL_SECONDS)


@router.get("/api/v1/tasks/{task_id}/stream")
def stream_task(task_id: str):
    """SSE：任务不存在时在建流之前就返回 404（JSON 错误格式与其它路由一致）。"""
    if task_manager.get_task(task_id) is None:
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    return StreamingResponse(
        _event_stream(task_id),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )