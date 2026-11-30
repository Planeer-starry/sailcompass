"""domain/revision.py 单测：改写前的校验门槛与演示模式版本推进（不调模型）。"""
from __future__ import annotations

from app.domain.revision import revise
from app.storage import memory as task_manager


def _make_task(result: dict) -> str:
    """建一个带结果的任务，模拟四段直出完成后的状态"""
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info={"product": "保温杯"}, result=dict(result))
    task_manager.set_current_version(task_id, "listing", 1)
    task_manager.set_current_version(task_id, "quality", 1)
    return task_id


def test_compliance_section_is_rejected() -> None:
    payload = revise("no-such-task", "compliance", "改一下", demo=True)

    assert payload["status"] == 400
    assert payload["ok"] is False
    assert "结构化结果" in payload["error"]


def test_unknown_section_is_rejected() -> None:
    payload = revise("no-such-task", "unknown", "改一下", demo=True)

    assert payload["status"] == 400
    assert payload["error"] == "未知段落：unknown"


def test_blank_instruction_is_rejected() -> None:
    payload = revise("no-such-task", "listing", "   ", demo=True)

    assert payload["status"] == 400
    assert payload["error"] == "请先写一句要怎么改"


def test_missing_task_returns_404() -> None:
    payload = revise("missing-task-id", "listing", "改一下", demo=True)

    assert payload["status"] == 404
    assert payload["error"] == "任务不存在"


def test_empty_section_returns_400() -> None:
    task_id = _make_task({"listing": "", "quality": ""})

    payload = revise(task_id, "listing", "改一下", demo=True)

    assert payload["status"] == 400
    assert payload["error"] == "这一段还没有生成内容"


def test_demo_revise_appends_version_without_model() -> None:
    task_id = _make_task({"listing": "原始文案", "quality": "原质检"})

    payload = revise(task_id, "listing", "语气更活泼", demo=True)

    assert payload["ok"] is True
    assert payload["section"] == "listing"
    assert payload["previous"] == 1
    assert payload["revision"] == 2
    assert payload["quality_history_full"] is False
    assert "语气更活泼" in payload["content"]
    assert task_manager.get_current_version(task_id, "listing") == 2
    assert task_manager.get_task(task_id)["result"]["listing"] == payload["content"]


def test_history_limit_blocks_revise() -> None:
    task_id = _make_task({"listing": "原始文案", "quality": ""})
    for version in range(1, task_manager.MAX_REVISIONS + 1):
        task_manager.add_revision(task_id, "listing", f"历史 {version}", version=version)

    payload = revise(task_id, "listing", "改一下", demo=True)

    assert payload["status"] == 400
    assert str(task_manager.MAX_REVISIONS) in payload["error"]