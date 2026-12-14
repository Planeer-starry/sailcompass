"""M8b 单元：pipeline 分段恢复（has_result / check_prerequisites / run_* 的 from_stage）。

覆盖契约 C-RETRY-PIPELINE@1：前置段只读复用、失败段记录、未知起始段回退、前置缺失。
"""
from __future__ import annotations

import pytest

from app.domain import pipeline
from app.storage import memory as task_manager

INFO = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

SECTIONS = ("insight", "listing", "compliance", "quality")


class TaskManagerSpy:
    """包装 storage.memory：记录内容写入的段落，并可在指定段写入时抛错注入段级失败。"""

    def __init__(self, real, fail_section: str | None = None):
        self._real = real
        self.fail_section = fail_section
        self.written: list[str] = []

    def __getattr__(self, name):
        return getattr(self._real, name)

    def _write(self, section: str, action):
        if section and section not in self.written:
            self.written.append(section)
        if section == self.fail_section:
            raise RuntimeError(f"{section} 段生成失败")
        return action()

    def append_result(self, task_id, **kwargs):
        section = next((name for name in SECTIONS if name in kwargs), "")
        return self._write(section, lambda: self._real.append_result(task_id, **kwargs))

    def set_section_time(self, task_id, section, time_value=None):
        return self._write(
            section, lambda: self._real.set_section_time(task_id, section, time_value=time_value)
        )

    def set_current_version(self, task_id, section, version):
        return self._write(
            section, lambda: self._real.set_current_version(task_id, section, version)
        )

    def add_revision(self, task_id, section, content, instruction="", time_value=None, version=None):
        return self._write(
            section,
            lambda: self._real.add_revision(
                task_id,
                section,
                content,
                instruction=instruction,
                time_value=time_value,
                version=version,
            ),
        )


@pytest.fixture(autouse=True)
def _no_demo_delay(monkeypatch):
    """演示流水线每段 0.6s 的模拟耗时对断言无意义，压到 0 让用例快速执行。"""
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)


def _seed_task() -> str:
    # M24a：本文件断言的是旧四段（v1）行为；新任务默认 v2，种子显式降级保持被测语义不变
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, info=dict(INFO), workflow_version=1)
    return task_id


def _snapshot(task_id: str, section: str) -> dict:
    task = task_manager.get_task(task_id) or {}
    return {
        "content": (task.get("result") or {}).get(section),
        "version": (task.get("current_versions") or {}).get(section),
        "time": (task.get("section_times") or {}).get(section),
        "revisions": [dict(item) for item in (task.get("revisions") or {}).get(section) or []],
    }


def _seed_sections(task_id: str, sections=SECTIONS) -> None:
    """写入指定段落的内容与元数据（revision 正文刻意不同于 result，便于识别重写）。"""
    for section in sections:
        if section == "compliance":
            task_manager.append_result(
                task_id, compliance=[{"item": "CE 认证", "risk_level": "红"}], compliance_raw="raw"
            )
        else:
            task_manager.append_result(task_id, **{section: f"原{section}正文"})
        task_manager.set_section_time(task_id, section)
        task_manager.set_current_version(task_id, section, 1)
        task_manager.add_revision(task_id, section, f"orig-{section}", "首次直出", version=1)


# ---------- has_result ----------

@pytest.mark.parametrize(
    "value, expected",
    [
        ("正文", True),
        ("   ", False),
        (["CE"], True),
        ([], False),
        ({"item": "CE"}, True),
        ({}, False),
        (None, False),
        (0, True),
    ],
)
def test_has_result_judges_section_content(value, expected):
    assert pipeline.has_result({"result": {"insight": value}}, "insight") is expected


def test_has_result_handles_missing_result_key():
    assert pipeline.has_result({}, "insight") is False
    assert pipeline.has_result({"result": None}, "insight") is False


# ---------- check_prerequisites ----------

def test_check_prerequisites_reports_all_missing_sections():
    with pytest.raises(pipeline.MissingPrerequisiteError) as excinfo:
        pipeline.check_prerequisites({}, "quality")

    exc = excinfo.value
    assert exc.stage == "quality"
    assert exc.missing == ("insight", "listing", "compliance")
    assert "缺少「quality」的前置段落：insight、listing、compliance" in str(exc)
    assert str(exc).endswith("请先生成前置段落后再重试")


def test_check_prerequisites_passes_when_prerequisites_present():
    task = {
        "result": {
            "insight": "洞察",
            "listing": "文案",
            "compliance": [{"item": "CE 认证"}],
        }
    }

    assert pipeline.check_prerequisites(task, "quality") is None
    assert pipeline.check_prerequisites(task, "insight") is None


def test_check_prerequisites_ignores_unknown_stage():
    assert pipeline.check_prerequisites({}, "translate") is None


def test_check_prerequisites_skips_blank_prerequisite_content():
    task = {"result": {"insight": "洞察", "listing": "  "}}

    with pytest.raises(pipeline.MissingPrerequisiteError) as excinfo:
        pipeline.check_prerequisites(task, "compliance")

    assert excinfo.value.missing == ("listing",)


# ---------- run_demo_pipeline ----------

def test_demo_pipeline_reuses_prerequisite_sections(monkeypatch):
    task_id = _seed_task()
    _seed_sections(task_id, ("insight",))
    before = _snapshot(task_id, "insight")
    spy = TaskManagerSpy(task_manager)
    monkeypatch.setattr(pipeline, "task_manager", spy)

    pipeline.run_demo_pipeline(task_id, from_stage="listing")

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert spy.written == ["listing", "compliance", "quality"]
    assert _snapshot(task_id, "insight") == before
    assert task["result"]["listing"] and task["result"]["quality"]


def test_demo_pipeline_from_compliance_keeps_first_two_sections(monkeypatch):
    task_id = _seed_task()
    _seed_sections(task_id, ("insight", "listing"))
    before_insight = _snapshot(task_id, "insight")
    before_listing = _snapshot(task_id, "listing")
    spy = TaskManagerSpy(task_manager)
    monkeypatch.setattr(pipeline, "task_manager", spy)

    pipeline.run_demo_pipeline(task_id, from_stage="compliance")

    assert spy.written == ["compliance", "quality"]
    assert _snapshot(task_id, "insight") == before_insight
    assert _snapshot(task_id, "listing") == before_listing


def test_demo_pipeline_missing_prerequisite_marks_failed_without_writing(monkeypatch):
    task_id = _seed_task()
    spy = TaskManagerSpy(task_manager)
    monkeypatch.setattr(pipeline, "task_manager", spy)

    pipeline.run_demo_pipeline(task_id, from_stage="quality")

    task = task_manager.get_task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "quality"
    assert "缺少「quality」的前置段落" in task["error"]
    assert spy.written == []
    assert not any(task["result"].get(section) for section in SECTIONS)


def test_demo_pipeline_unknown_stage_falls_back_to_insight(monkeypatch):
    task_id = _seed_task()
    spy = TaskManagerSpy(task_manager)
    monkeypatch.setattr(pipeline, "task_manager", spy)

    pipeline.run_demo_pipeline(task_id, from_stage="translate")

    assert spy.written == list(SECTIONS)
    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert all(task["result"].get(section) for section in SECTIONS)


# ---------- run_pipeline（真实模式，模型调用全部 stub） ----------

def _stub_agents(monkeypatch, calls: list, fail_section: str | None = None, rows_seen: list | None = None):
    def market_insight(info, cfg=None):
        calls.append("insight")
        return "新洞察正文"

    def localize_listing(info, insight, cfg=None):
        calls.append("listing")
        return "新文案正文"

    def compliance_check(info, listing, cfg=None, word_result=None):
        calls.append("compliance")
        if fail_section == "compliance":
            raise RuntimeError("compliance 段生成失败")
        return [{"item": "CE 认证", "risk_level": "红", "basis": "b", "action": "a"}], "raw"

    def quality_check(info, insight, listing, rows, cfg=None):
        calls.append("quality")
        if rows_seen is not None:
            rows_seen.append(rows)
        if fail_section == "quality":
            raise RuntimeError("quality 段生成失败")
        return "新质检正文"

    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)


def test_run_pipeline_from_quality_reuses_previous_results(monkeypatch):
    task_id = _seed_task()
    _seed_sections(task_id, ("insight", "listing", "compliance"))
    before = {section: _snapshot(task_id, section) for section in ("insight", "listing", "compliance")}
    calls: list[str] = []
    rows_seen: list = []
    _stub_agents(monkeypatch, calls, rows_seen=rows_seen)
    spy = TaskManagerSpy(task_manager)
    monkeypatch.setattr(pipeline, "task_manager", spy)

    pipeline.run_pipeline(task_id, dict(INFO), from_stage="quality")

    task = task_manager.get_task(task_id)
    assert task["status"] == "done"
    assert calls == ["quality"]
    assert spy.written == ["quality"]
    for section, snapshot in before.items():
        assert _snapshot(task_id, section) == snapshot
    assert task["result"]["quality"] == "新质检正文"
    # 质检入参复用已有合规行，而不是空列表
    assert rows_seen and rows_seen[0] == [dict(task["result"]["compliance"][0])]


def test_run_pipeline_records_failed_stage_and_keeps_previous_results(monkeypatch):
    task_id = _seed_task()
    _seed_sections(task_id, ("insight", "listing", "compliance"))
    before = {section: _snapshot(task_id, section) for section in ("insight", "listing", "compliance")}
    calls: list[str] = []
    _stub_agents(monkeypatch, calls, fail_section="quality")

    pipeline.run_pipeline(task_id, dict(INFO), from_stage="quality")

    task = task_manager.get_task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "quality"
    assert task["error"] == "该阶段生成失败，请重试或检查模型配置。"
    for section, snapshot in before.items():
        assert _snapshot(task_id, section) == snapshot
    assert not task["result"].get("quality")


def test_run_pipeline_missing_prerequisite_skips_agents(monkeypatch):
    task_id = _seed_task()
    calls: list[str] = []
    _stub_agents(monkeypatch, calls)

    pipeline.run_pipeline(task_id, dict(INFO), from_stage="compliance")

    task = task_manager.get_task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "compliance"
    assert "缺少「compliance」的前置段落：listing" in task["error"]
    assert calls == []
