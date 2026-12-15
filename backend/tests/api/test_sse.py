"""SSE 端点测试：事件序列（status/section 四段/done）、响应头、404 与心跳/超时常量。"""
from __future__ import annotations

import json

from app.api.v1 import stream as stream_module
from app.storage import memory as task_manager

SSE_URL = "/api/v1/tasks/{task_id}/stream"


def _parse_events(body: str) -> list[tuple[str, dict]]:
    """解析 SSE 文本，忽略心跳注释行。"""
    events: list[tuple[str, dict]] = []
    for block in body.split("\n\n"):
        if not block.strip() or block.lstrip().startswith(":"):
            continue
        name = ""
        data = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data = line.split(":", 1)[1].strip()
        if name:
            events.append((name, json.loads(data)))
    return events


def _seed_task(
    status: str = "done",
    insight: str = "洞察内容",
    listing: str = "Listing 内容",
    quality: str = "质检内容",
    error: str = "",
) -> str:
    task_id = task_manager.create_task()
    # M28（C-TEST-ADAPT@1）：段序列断言为旧四段语义（含 quality），种子显式降级 v1
    task_manager.update_task(task_id, workflow_version=1)
    task_manager.append_result(
        task_id,
        insight=insight,
        listing=listing,
        compliance=[{"item": "CE 认证", "risk_level": "中", "action": "补充证书"}],
        quality=quality,
    )
    task_manager.update_task(
        task_id, status=status, stage="完成", progress=100, error=error
    )
    return task_id


def test_stream_response_headers(client) -> None:
    task_id = _seed_task()

    with client.stream("GET", SSE_URL.format(task_id=task_id)) as resp:
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        assert resp.headers["cache-control"] == "no-cache"
        assert resp.headers["x-accel-buffering"] == "no"


def test_stream_emits_four_sections_then_done(client) -> None:
    insight, listing, quality = "洞察内容", "Listing 内容", "质检内容"
    task_id = _seed_task(insight=insight, listing=listing, quality=quality)

    events = _parse_events(client.get(SSE_URL.format(task_id=task_id)).text)

    names = [name for name, _ in events]
    assert names[0] == "status"
    assert names[-1] == "done"
    assert events[0][1] == {"status": "done", "stage": "完成", "progress": 100}
    assert events[-1][1] == {"status": "done", "error": ""}

    sections = [data for name, data in events if name == "section"]
    assert [item["section"] for item in sections] == ["insight", "listing", "compliance", "quality"]
    chars = {item["section"]: item["chars"] for item in sections}
    assert chars["insight"] == len(insight)
    assert chars["listing"] == len(listing)
    assert chars["quality"] == len(quality)
    assert chars["compliance"] > 0


def test_reconnect_gets_full_snapshot_and_connection_local_ids(client):
    url = SSE_URL.format(task_id=_seed_task())
    for headers in ({}, {"Last-Event-ID": "9999"}):
        body = client.get(url, headers=headers).text
        ids = [int(line[4:]) for line in body.splitlines() if line.startswith("id: ")]
        events = _parse_events(body)
        assert ids == list(range(1, len(events) + 1))
        assert events[0][0] == "status"
        assert events[-1][0] == "done"
        assert len([name for name, _ in events if name == "section"]) == 4


def test_stream_done_reports_failure(client) -> None:
    task_id = _seed_task(status="failed", error="模型调用失败")

    events = _parse_events(client.get(SSE_URL.format(task_id=task_id)).text)

    assert events[-1] == ("done", {"status": "failed", "error": "模型调用失败"})


def test_stream_task_not_found(client) -> None:
    resp = client.get(SSE_URL.format(task_id="not-exist"))

    assert resp.status_code == 404
    assert resp.json() == {"error": "任务不存在"}


def test_stream_heartbeat_and_timeout_constants() -> None:
    assert stream_module.HEARTBEAT_SECONDS == 15.0
    assert stream_module.TOTAL_TIMEOUT_SECONDS == 600.0
    assert stream_module.POLL_INTERVAL_SECONDS == 0.3
