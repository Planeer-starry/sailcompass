"""Task SSE with committed section notifications and in-progress text previews."""
import json
import time
from collections.abc import AsyncIterator
from contextlib import aclosing

import anyio
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...domain.pipeline import stages_for
from ...domain.report_stream import PREVIEW_KEY
from ...storage import memory as task_manager
from ._access import is_visible, viewer
from ._sse import HEARTBEAT_SECONDS, EventStreamResponse, format_event

router = APIRouter()


# 轮询间隔 0.3s：前端体验上近实时，同时避免空转压垮只读查询
POLL_INTERVAL_SECONDS = 0.3

# 总超时 600s：最长任务也够用，超时后关闭连接让前端回落轮询
TOTAL_TIMEOUT_SECONDS = 600.0

def _section_chars(content) -> int:
    """已生成体量：合规段是行列表，按序列化长度计。"""
    if isinstance(content, str):
        return len(content)
    return len(json.dumps(content, ensure_ascii=False))


async def _event_stream(task_id: str) -> AsyncIterator[str]:
    started_at = time.monotonic()
    last_ping_at = started_at
    last_status = None
    sent_sections: dict[str, float | None] = {}
    preview_id = None
    preview_prefix = ""

    while True:
        now = time.monotonic()
        if now - started_at >= TOTAL_TIMEOUT_SECONDS:
            return

        task = await anyio.to_thread.run_sync(task_manager.get_task, task_id)
        if task is None:
            # 任务被 cleanup 删除：无法再推事件，直接结束（前端靠轮询兜底）
            return

        snapshot = {
            "status": task["status"],
            "stage": task["stage"],
            "progress": task["progress"],
        }
        if snapshot != last_status:
            yield format_event("status", snapshot)
            last_status = snapshot

        result = task.get("result") or {}
        preview = result.get(PREVIEW_KEY)
        if task["status"] != "done" and preview and preview["section"] == task["stage"]:
            section, text = preview["section"], preview["text"]
            key = (preview["run_id"], section)
            if key != preview_id or not text.startswith(preview_prefix):
                preview_id, preview_prefix = key, ""
            if len(text) > len(preview_prefix):
                yield format_event("section_delta", {
                    "section": section,
                    "offset": len(preview_prefix.encode("utf-16-le")) // 2,
                    "text": text[len(preview_prefix):],
                })
                preview_prefix = text

        # M24a：段序列按任务版本（v2 五段含 product，无内容段由既有跳过逻辑兜住）
        stages = stages_for(task.get("workflow_version", 1))
        section_times = task.get("section_times") or {}
        for section in stages:
            stamp = section_times.get(section)
            content = result.get(section)
            if section in sent_sections and sent_sections[section] == stamp:
                continue
            if not stamp and not content:
                continue
            sent_sections[section] = stamp
            yield format_event(
                "section", {"section": section, "chars": _section_chars(content if content is not None else "")}
            )

        if task["status"] in ("done", "failed"):
            yield format_event(
                "done", {"status": task["status"], "error": task.get("error", "")}
            )
            return

        if now - last_ping_at >= HEARTBEAT_SECONDS:
            yield ": ping\n\n"
            last_ping_at = now

        await anyio.sleep(POLL_INTERVAL_SECONDS)


async def _numbered_stream(task_id: str) -> AsyncIterator[str]:
    """Sequence numbers are connection-local. Reconnects sync a fresh snapshot,
    including the full current preview from offset zero, not historical deltas.
    """
    sequence = 0
    async with aclosing(_event_stream(task_id)) as events:
        async for frame in events:
            if frame.startswith("event:"):
                sequence += 1
                frame = f"id: {sequence}\n{frame}"
            yield frame


@router.get("/api/v1/tasks/{task_id}/stream", responses={
    200: {"content": {"text/event-stream": {"schema": {"type": "string"}}},
          "description": "JSON SSE events: status, section_delta, section, done"},
})
def stream_task(task_id: str, request: Request):
    """SSE：任务不存在或非当前会话可见时，在建流之前就返回 404。"""
    viewer(request)
    task = task_manager.get_task(task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    return EventStreamResponse(_numbered_stream(task_id))
