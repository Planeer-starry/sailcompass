"""并发隔离：多个 task_id 的结果与 SSE 事件互不串。"""
from __future__ import annotations

import json

from app.storage import memory as task_manager


def _parse_events(body: str) -> list[tuple[str, dict]]:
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


def _seed_done_task(insight: str) -> str:
    task_id = task_manager.create_task()
    task_manager.append_result(task_id, insight=insight)
    task_manager.update_task(task_id, status="done", stage="完成", progress=100)
    return task_id


def test_two_tasks_keep_separate_results(client) -> None:
    first, second = _seed_done_task("甲" * 10), _seed_done_task("乙" * 30)

    assert task_manager.get_task(first)["result"]["insight"] == "甲" * 10
    assert task_manager.get_task(second)["result"]["insight"] == "乙" * 30
    assert client.get(f"/api/task/{first}").json()["result"]["insight"] == "甲" * 10
    assert client.get(f"/api/task/{second}").json()["result"]["insight"] == "乙" * 30


def test_streams_do_not_cross_tasks(client) -> None:
    first, second = _seed_done_task("甲" * 10), _seed_done_task("乙" * 30)

    first_events = _parse_events(client.get(f"/api/v1/tasks/{first}/stream").text)
    second_events = _parse_events(client.get(f"/api/v1/tasks/{second}/stream").text)

    first_chars = [d["chars"] for n, d in first_events if n == "section" and d["section"] == "insight"]
    second_chars = [d["chars"] for n, d in second_events if n == "section" and d["section"] == "insight"]
    assert first_chars == [10]
    assert second_chars == [30]
    assert first_events[-1][0] == "done" and second_events[-1][0] == "done"