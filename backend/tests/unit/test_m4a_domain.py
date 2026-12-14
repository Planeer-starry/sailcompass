"""M4a domain 层单测：revise content/needs_review、重算质检/合规、版本回退与删除、仓储 needs_review。"""
from __future__ import annotations

from app.domain.compliance import recheck_compliance_business
from app.domain.revision import (
    DEMO_QUALITY,
    delete_revisions_business,
    recheck_quality_business,
    restore_business,
    revise,
)
from app.storage import memory as task_manager
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository

COMPLIANCE_ROW = {
    "item": "认证文件",
    "risk_level": "红",
    "basis": "目标市场常见要求",
    "action": "准备检测报告",
    "need_verify": "是",
    "action_status": "待处理",
}


def _make_task(sections: dict, needs_review=None, workflow_version=1) -> str:
    """建带结果的任务，并为已生成段设置当前版本 1。"""
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info={"product": "保温杯"}, result=dict(sections), workflow_version=workflow_version)
    for section in ("insight", "listing", "quality"):
        if sections.get(section):
            task_manager.set_current_version(task_id, section, 1)
    if needs_review is not None:
        task_manager.update_task(task_id, needs_review=needs_review)
    return task_id


# ---------- revise: content 直接替换 + needs_review ----------

def test_revise_content_replaces_section_and_marks_downstream() -> None:
    task_id = _make_task({
        "insight": "洞察",
        "listing": "旧文案",
        "compliance": [COMPLIANCE_ROW],
        "quality": "旧质检",
    })

    payload = revise(task_id, "listing", "", True, content="人工改写后的文案")

    assert payload["ok"] is True
    assert payload["content"] == "人工改写后的文案"
    assert payload["revision"] == 2
    assert payload["quality"] == DEMO_QUALITY
    task = task_manager.get_task(task_id)
    assert task["result"]["listing"] == "人工改写后的文案"
    assert task["result"]["quality"] == DEMO_QUALITY
    assert task["needs_review"] == ["compliance", "quality"]


def test_revise_instruction_takes_priority_over_content() -> None:
    task_id = _make_task({"listing": "旧文案", "quality": "旧质检"})

    payload = revise(task_id, "listing", "语气更活泼", True, content="不应被采用")

    assert payload["ok"] is True
    assert payload["content"].startswith("旧文案")
    assert "语气更活泼" in payload["content"]
    assert "不应被采用" not in payload["content"]
    assert payload["quality"] == "旧质检"
    assert task_manager.get_task(task_id)["needs_review"] == ["quality"]


def test_revise_content_insight_marks_generated_downstream() -> None:
    task_id = _make_task({"insight": "旧洞察", "listing": "文案"})

    payload = revise(task_id, "insight", "", True, content="新洞察")

    assert payload["ok"] is True
    assert task_manager.get_task(task_id)["needs_review"] == ["listing", "quality"]


def test_revise_instruction_only_marks_generated_sections() -> None:
    task_id = _make_task({"insight": "旧洞察", "listing": "文案"})

    payload = revise(task_id, "insight", "再具体一点", True)

    assert payload["ok"] is True
    assert task_manager.get_task(task_id)["needs_review"] == ["listing"]


def test_revise_content_on_quality_keeps_quality_in_sync() -> None:
    task_id = _make_task({"insight": "洞察", "listing": "文案", "quality": "旧质检"})

    payload = revise(task_id, "quality", "", True, content="新质检")

    assert payload["ok"] is True
    assert payload["quality"] == "新质检"
    task = task_manager.get_task(task_id)
    assert task["result"]["quality"] == "新质检"
    assert task["needs_review"] == []


def test_revise_without_instruction_and_content_is_rejected() -> None:
    task_id = _make_task({"listing": "文案"})

    payload = revise(task_id, "listing", "   ", True)

    assert payload["status"] == 400
    assert payload["error"] == "请先写一句要怎么改"


def test_revise_content_hits_version_limit() -> None:
    task_id = _make_task({"listing": "旧文案"})
    for version in range(1, task_manager.MAX_REVISIONS + 1):
        task_manager.add_revision(task_id, "listing", f"历史 {version}", version=version)

    payload = revise(task_id, "listing", "", True, content="新文案")

    assert payload["status"] == 400
    assert str(task_manager.MAX_REVISIONS) in payload["error"]


# ---------- recheck_quality_business ----------

def test_recheck_quality_business_clears_needs_review() -> None:
    task_id = _make_task(
        {"insight": "洞察", "listing": "文案", "quality": "旧质检"},
        needs_review=["quality", "compliance"],
        workflow_version=2,
    )
    # M28（C-TEST-ADAPT@1）：quality 重算是 v1 语义，种子显式降级保持旧行为断言
    task_manager.update_task(task_id, workflow_version=1)
    task_manager.add_revision(task_id, "quality", "旧质检", "首次直出", version=1)

    payload = recheck_quality_business(task_id, demo=True)

    assert payload["ok"] is True
    assert payload["quality"] == DEMO_QUALITY
    assert payload["demo"] is True
    assert payload["revision"] == 2
    assert task_manager.get_task(task_id)["result"]["quality"] == DEMO_QUALITY
    assert task_manager.get_task(task_id)["needs_review"] == ["compliance"]


def test_recheck_quality_business_requires_first_two_sections() -> None:
    task_id = _make_task({"quality": "旧质检"})
    # M28（C-TEST-ADAPT@1）：「前两段未生成」是 v1 语义校验，种子显式降级保持原断言
    task_manager.update_task(task_id, workflow_version=1)

    payload = recheck_quality_business(task_id, demo=True)

    assert payload["status"] == 400
    assert "前两段" in payload["error"]


def test_recheck_quality_business_missing_task() -> None:
    payload = recheck_quality_business("missing-task", demo=True)

    assert payload["status"] == 404
    assert payload["error"] == "任务不存在"


# ---------- restore / delete ----------

def test_restore_business_rolls_back_and_keeps_current_as_history() -> None:
    task_id = _make_task({"listing": "当前文案"})
    task_manager.add_revision(task_id, "listing", "旧文案", "首次直出", version=1)
    task_manager.set_current_version(task_id, "listing", 2)

    payload = restore_business(task_id, "listing", 1)

    assert payload == {"section": "listing", "content": "旧文案"}
    assert task_manager.get_task(task_id)["result"]["listing"] == "旧文案"
    assert task_manager.get_current_version(task_id, "listing") == 3
    history = task_manager.get_revisions(task_id, "listing")
    assert [item["version"] for item in history] == [1, 2]
    assert history[1]["content"] == "当前文案"


def test_restore_business_rejects_unknown_version_and_task() -> None:
    task_id = _make_task({"listing": "当前文案"})
    task_manager.add_revision(task_id, "listing", "旧文案", version=1)

    assert restore_business(task_id, "listing", 9)["status"] == 404
    assert restore_business("missing-task", "listing", 1)["status"] == 404


def test_delete_revisions_business() -> None:
    task_id = _make_task({"listing": "当前文案"})
    task_manager.add_revision(task_id, "listing", "旧文案 1", version=1)
    task_manager.add_revision(task_id, "listing", "旧文案 2", version=2)

    payload = delete_revisions_business(task_id, "listing", [2])

    assert payload["removed"] == 1
    assert [item["version"] for item in payload["history"]] == [1]
    assert delete_revisions_business(task_id, "listing", [])["status"] == 400
    assert delete_revisions_business("missing-task", "listing", [1])["status"] == 404


# ---------- recheck_compliance_business ----------

def test_recheck_compliance_preserves_row_key_status_and_clears_flag() -> None:
    # M27（C-REVIEW-RECHECK@1）：v2 recheck 前三段齐备才能核验，种子补 product 段
    task_id = _make_task(
        {"product": "产品正文", "insight": "洞察", "listing": "文案", "compliance": [{
            "item": "旧风险",
            "basis": "旧依据",
            "risk_level": "红",
            "action": "整改",
            "need_verify": "是",
            "action_status": "待处理",
        }]},
        needs_review=["quality", "compliance"],
        workflow_version=2,
    )
    old_key = get_repository().get_compliance_rows(task_id)[0]["row_key"]
    get_repository().set_compliance_status(task_id, old_key, "已确认")

    payload = recheck_compliance_business(task_id, demo=True)

    assert set(payload) == {"rows", "preserved"}
    assert payload["preserved"] == []
    assert payload["rows"]
    assert all(row["action_status"] == "待处理" for row in payload["rows"])
    assert all(old_key != row["row_key"] for row in payload["rows"])
    assert task_manager.get_task(task_id)["needs_review"] == ["quality"]

    first_key = payload["rows"][0]["row_key"]
    get_repository().set_compliance_status(task_id, first_key, "已确认")
    again = recheck_compliance_business(task_id, demo=True)

    kept = next(row for row in again["rows"] if row["row_key"] == first_key)
    assert kept["action_status"] == "已确认"
    assert first_key in again["preserved"]


def test_recheck_compliance_business_requires_first_three_sections() -> None:
    # M27（C-REVIEW-RECHECK@1）：v2 recheck 前置语义从「前两段」演进为「前三段」（product 也必须生成）
    task_id = _make_task({"quality": "旧质检"}, workflow_version=2)

    payload = recheck_compliance_business(task_id, demo=True)

    assert payload["status"] == 400
    assert "前三段" in payload["error"]
    assert recheck_compliance_business("missing-task", demo=True)["status"] == 404


# ---------- 仓储 needs_review ----------

def test_memory_get_task_returns_needs_review() -> None:
    task_id = _make_task({"listing": "文案"}, needs_review=["listing", "quality"])

    assert task_manager.get_task(task_id)["needs_review"] == ["listing", "quality"]


def test_sql_get_task_returns_needs_review(tmp_path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/m4a_review.db")
    repo = SqlRepository(engine=engine)
    try:
        task_id = repo.create_task()
        repo.update_task(task_id, needs_review=["listing", "quality"])

        assert repo.get_task(task_id)["needs_review"] == ["listing", "quality"]
    finally:
        engine.dispose()