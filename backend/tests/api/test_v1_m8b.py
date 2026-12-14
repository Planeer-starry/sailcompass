"""M8b 验收：retry 按失败段恢复、前置缺失 409、非法段 400、并发守卫、stream 与演示/真实共用规则。

默认用 conftest 的 demo client；“真实模式”用例用 REAL_LLM_HEADERS 让 text_ready 为真，
并把四个 Agent 全部 stub，禁止访问真实模型。
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import tasks_v1
from app.domain import pipeline
from app.main import app
from app.storage import memory as task_manager

REAL_LLM_HEADERS = {
    "X-Force-Mode": "",
    "X-LLM-Base-Url": "https://llm.invalid/v1",
    "X-LLM-Key": "test-key",
    "X-LLM-Model": "test-model",
}

CREATE_BODY = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时、316 不锈钢内胆",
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
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)


@pytest.fixture(autouse=True)
def _clean_retry_guard():
    """重跑标记是进程级状态，用例前后清空，避免与其它模块串扰。"""
    with tasks_v1._retry_guard:
        tasks_v1._retry_inflight.clear()
    try:
        yield
    finally:
        with tasks_v1._retry_guard:
            tasks_v1._retry_inflight.clear()


@pytest.fixture
def real_client():
    with TestClient(app, headers=REAL_LLM_HEADERS) as test_client:
        yield test_client


def _create(client, product: str = "316 不锈钢保温杯") -> str:
    body = dict(CREATE_BODY, product=product)
    resp = client.post("/api/v1/tasks", json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]["id"]


def _task(task_id: str) -> dict:
    return task_manager.get_task(task_id)


def _snapshot(task_id: str, section: str) -> dict:
    task = _task(task_id)
    return {
        "content": (task.get("result") or {}).get(section),
        "version": (task.get("current_versions") or {}).get(section),
        "time": (task.get("section_times") or {}).get(section),
        "revisions": [dict(item) for item in (task.get("revisions") or {}).get(section) or []],
    }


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


# ---------- R1：缺省起始段 ----------

def test_retry_defaults_to_failed_stage(client):
    task_id = _create(client)
    # M28（C-TEST-ADAPT@1）：failed_stage=quality 恢复是 v1 语义（v2 无 quality 段），种子显式降级
    task_manager.update_task(task_id, workflow_version=1, failed_stage="quality")

    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.status_code == 200, resp.text
    assert resp.json()["from_stage"] == "quality"
    assert _task(task_id)["status"] == "done"
    assert not (_task(task_id)["result"].get("failed_stage"))


def test_retry_falls_back_to_task_stage_when_failed_stage_absent(client):
    task_id = _create(client)
    task_manager.update_task(task_id, stage="compliance")

    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.status_code == 200, resp.text
    assert resp.json()["from_stage"] == "compliance"
    assert _task(task_id)["status"] == "done"


# ---------- R1/R3：insight 失败后恢复 ----------

def test_retry_after_insight_failure_restarts_from_insight(client, monkeypatch):
    spy = TaskManagerSpy(task_manager, fail_section="insight")
    monkeypatch.setattr(pipeline, "task_manager", spy)

    task_id = _create(client)
    task = _task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "insight"
    assert "insight 段生成失败" in task["error"]
    # M24a：v2 任务首段 product 先成功落库（spy 经 set_section_time 记录），insight 段失败
    assert spy.written == ["product", "insight"]
    assert not any(
        task["result"].get(section) for section in ("insight", "listing", "compliance")
    )

    spy.fail_section = None
    spy.written.clear()
    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.json()["from_stage"] == "insight"
    # M28：v2 重试只写 insight/listing/compliance 三段，不再执行 quality 段
    assert spy.written == ["insight", "listing", "compliance"]
    assert _task(task_id)["status"] == "done"
    detail = client.get(f"/api/v1/tasks/{task_id}").json()["task"]
    assert detail["sections"]["insight"] and detail["sections"]["listing"]
    assert detail["sections"]["compliance"]
    # M28：v2 详情无 quality 键
    assert "quality" not in detail["sections"]


# ---------- R1/R3：listing 失败后恢复，前置段正文/版本/时间/追问不变 ----------

def test_retry_after_listing_failure_preserves_insight_snapshot(client, monkeypatch):
    task_id = _create(client)
    task_manager.append_chat(task_id, "insight", "为什么先做美国市场？", "体量大且规则成熟")
    before = _snapshot(task_id, "insight")
    before_chat = task_manager.get_chat_history(task_id, "insight")

    spy = TaskManagerSpy(task_manager, fail_section="listing")
    monkeypatch.setattr(pipeline, "task_manager", spy)
    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "listing"})

    assert resp.status_code == 200, resp.text
    assert resp.json()["from_stage"] == "listing"
    task = _task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "listing"
    assert spy.written == ["listing"]
    assert _snapshot(task_id, "insight") == before
    assert task_manager.get_chat_history(task_id, "insight") == before_chat

    spy.fail_section = None
    spy.written.clear()
    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.json()["from_stage"] == "listing"
    # M28：v2 重试只写 listing/compliance 两段（quality 段已删除）
    assert spy.written == ["listing", "compliance"]
    assert _task(task_id)["status"] == "done"
    assert _snapshot(task_id, "insight") == before
    assert task_manager.get_chat_history(task_id, "insight") == before_chat


def test_retry_after_compliance_failure_keeps_previous_sections(client, monkeypatch):
    # 场景：v2 任务 compliance 失败后重试——前置段快照保留，只重跑 compliance（M28：v2 无 quality 段）
    task_id = _create(client)
    preserved = ("insight", "listing")
    before = {section: _snapshot(task_id, section) for section in preserved}

    spy = TaskManagerSpy(task_manager, fail_section="compliance")
    monkeypatch.setattr(pipeline, "task_manager", spy)
    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "compliance"})

    assert resp.status_code == 200, resp.text
    task = _task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "compliance"
    assert spy.written == ["compliance"]
    for section, snapshot in before.items():
        assert _snapshot(task_id, section) == snapshot

    spy.fail_section = None
    spy.written.clear()
    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.json()["from_stage"] == "compliance"
    assert spy.written == ["compliance"]
    assert _task(task_id)["status"] == "done"
    for section, snapshot in before.items():
        assert _snapshot(task_id, section) == snapshot


def test_retry_after_quality_failure_keeps_previous_sections(client, monkeypatch):
    # 场景：v1 降级任务 quality 失败后重试——旧四段语义保持（M28（C-TEST-ADAPT@1）种子显式降级）
    task_id = _create(client)
    task_manager.update_task(task_id, workflow_version=1)
    preserved = ("insight", "listing", "compliance")
    before = {section: _snapshot(task_id, section) for section in preserved}

    spy = TaskManagerSpy(task_manager, fail_section="quality")
    monkeypatch.setattr(pipeline, "task_manager", spy)
    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "quality"})

    assert resp.status_code == 200, resp.text
    task = _task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "quality"
    assert spy.written == ["quality"]
    for section, snapshot in before.items():
        assert _snapshot(task_id, section) == snapshot

    spy.fail_section = None
    spy.written.clear()
    resp = client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.json()["from_stage"] == "quality"
    assert spy.written == ["quality"]
    assert _task(task_id)["status"] == "done"
    for section, snapshot in before.items():
        assert _snapshot(task_id, section) == snapshot


# ---------- R2：前置缺失 409 / 非法段 400 ----------

def test_retry_missing_prerequisite_returns_409(client):
    # M24a：断言旧四段前置表（missing=insight/listing/compliance），种子任务显式降级 v1
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1)

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "quality"})

    assert resp.status_code == 409
    error = resp.json()["error"]
    assert error["code"] == "MISSING_PREREQUISITE"
    assert "缺少「quality」的前置段落" in error["message"]
    assert error["details"]["stage"] == "quality"
    assert set(error["details"]["missing"]) == {"insight", "listing", "compliance"}
    assert _task(task_id)["status"] == "running"
    assert not any(_task(task_id)["result"].get(section) for section in SECTIONS)
    # 启动前失败必须释放重跑标记，否则该任务再也无法重试
    assert tasks_v1.try_begin_retry(task_id) is True
    tasks_v1.end_retry(task_id)


def test_retry_invalid_from_stage_returns_400(client):
    task_id = _create(client)

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "translate"})

    assert resp.status_code == 400
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["field"] == "from_stage"
    assert "translate" in error["message"]
    assert _task(task_id)["status"] == "done"


# ---------- R4：并发重复点击只启动一次 ----------

def test_retry_guard_is_atomic_single_flight():
    task_id = "guard-task"

    assert tasks_v1.try_begin_retry(task_id) is True
    assert tasks_v1.try_begin_retry(task_id) is False
    tasks_v1.end_retry(task_id)
    assert tasks_v1.try_begin_retry(task_id) is True
    tasks_v1.end_retry(task_id)


def test_retry_rejects_second_request_while_inflight(client):
    # M24a：种子任务显式降级 v1，重试成功分支仍按旧四段语义断言
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1)
    assert tasks_v1.try_begin_retry(task_id) is True

    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "insight"})

    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "RETRY_IN_PROGRESS"
    assert _task(task_id)["status"] == "running"
    assert not _task(task_id)["result"].get("insight")

    tasks_v1.end_retry(task_id)
    resp = client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "insight"})

    assert resp.status_code == 200, resp.text
    assert _task(task_id)["status"] == "done"


# ---------- R5：stream 复用既有事件通道 ----------

def test_stream_reports_restored_section_events(client, monkeypatch):
    task_id = _create(client)
    # M28：v2 无 quality 段，改注入最后一段 compliance 的失败来制造断点
    spy = TaskManagerSpy(task_manager, fail_section="compliance")
    monkeypatch.setattr(pipeline, "task_manager", spy)
    client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "compliance"})
    assert _task(task_id)["result"]["failed_stage"] == "compliance"

    spy.fail_section = None
    resp = client.post(f"/api/v1/tasks/{task_id}/retry")
    assert resp.json()["from_stage"] == "compliance"

    events = _parse_events(client.get(f"/api/v1/tasks/{task_id}/stream").text)
    names = [name for name, _ in events]
    sections = [data for name, data in events if name == "section"]

    assert names[0] == "status"
    assert names[-1] == "done"
    # M28：v2 任务 stream 段序列为四段（product 首段已在首跑落库，重试复用不重写；无 quality）
    assert [item["section"] for item in sections] == [
        "product", "insight", "listing", "compliance",
    ]
    assert all(item["chars"] > 0 for item in sections)
    assert events[-1][1] == {"status": "done", "error": ""}


# ---------- R3：真实模式与演示模式共用同一套恢复规则 ----------

def _stub_pipeline_agents(monkeypatch, state: dict) -> None:
    # M24a：v2 流水线新增 product 段，stub 按契约补 product_analysis 与 product 关键字默认参数
    def product_analysis(info, cfg=None):
        return "产品分析正文"

    def market_insight(info, cfg=None, product: str = ""):
        return state["insight"]

    def localize_listing(info, insight, cfg=None):
        return state["listing"]

    def compliance_check(info, listing, cfg=None, word_result=None):
        if state["fail"] == "compliance":
            raise RuntimeError("compliance 段生成失败")
        return [{"item": "CE 认证", "risk_level": "红", "basis": "b", "action": "a"}], "raw"

    def quality_check(info, insight, listing, rows, cfg=None):
        return state["quality"]

    monkeypatch.setattr(pipeline, "product_analysis", product_analysis)
    monkeypatch.setattr(pipeline, "market_insight", market_insight)
    monkeypatch.setattr(pipeline, "localize_listing", localize_listing)
    monkeypatch.setattr(pipeline, "compliance_check", compliance_check)
    monkeypatch.setattr(pipeline, "quality_check", quality_check)


def test_real_mode_retry_resumes_from_failed_stage(real_client, monkeypatch):
    state = {"insight": "洞察A", "listing": "文案A", "quality": "质检A", "fail": None}
    _stub_pipeline_agents(monkeypatch, state)
    # M28（C-TEST-ADAPT@1）：quality 段生成/重跑是 v1 语义，流水线执行前显式降级 v1
    #（wrapper 幂等：首跑与重试各降级一次，重复 update 无害）
    real_run_pipeline = tasks_v1.run_pipeline

    def run_v1_pipeline(task_id, info, cfg=None, from_stage=None):
        task_manager.update_task(task_id, workflow_version=1)
        return real_run_pipeline(task_id, info, cfg=cfg, from_stage=from_stage)

    monkeypatch.setattr(tasks_v1, "run_pipeline", run_v1_pipeline)

    task_id = _create(real_client)
    task = _task(task_id)
    assert not task["result"].get("demo")
    before_insight = _snapshot(task_id, "insight")
    before_listing = _snapshot(task_id, "listing")

    state["fail"] = "compliance"
    resp = real_client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "compliance"})

    assert resp.status_code == 200, resp.text
    task = _task(task_id)
    assert task["status"] == "failed"
    assert task["result"]["failed_stage"] == "compliance"
    assert task["error"] == "该阶段生成失败，请重试或检查模型配置。"
    assert _snapshot(task_id, "insight") == before_insight
    assert _snapshot(task_id, "listing") == before_listing

    state["fail"] = None
    state["quality"] = "质检B"
    resp = real_client.post(f"/api/v1/tasks/{task_id}/retry")

    assert resp.status_code == 200, resp.text
    assert resp.json()["from_stage"] == "compliance"
    task = _task(task_id)
    assert task["status"] == "done"
    assert _snapshot(task_id, "insight") == before_insight
    assert _snapshot(task_id, "listing") == before_listing
    assert task["result"]["quality"] == "质检B"


def test_real_mode_retry_shares_validation_rules(real_client):
    # M24a：断言旧四段白名单与前置表，种子任务显式降级 v1
    task_id = task_manager.create_task()
    task_manager.update_task(task_id, workflow_version=1)

    missing = real_client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "listing"})
    assert missing.status_code == 409
    assert missing.json()["error"]["code"] == "MISSING_PREREQUISITE"
    assert missing.json()["error"]["details"]["missing"] == ["insight"]

    invalid = real_client.post(f"/api/v1/tasks/{task_id}/retry", json={"from_stage": "unknown"})
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    assert invalid.json()["error"]["details"]["field"] == "from_stage"
