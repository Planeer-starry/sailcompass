"""llm_call 记录单测：mock LLM 触发落库、异常也记录、演示流程不记录、流水线上下文逐段生效。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.agents import client as client_module
from app.domain import pipeline as pipeline_module
from app.storage import memory as task_manager
from app.storage.llm_trace import clear_llm_context, get_llm_context, set_llm_context
from app.storage.repository import get_repository

CFG = {
    "base_url": "https://llm.example.com/v1",
    "api_key": "sk-test-secret-0001",
    "text_model": "mock-model",
}

MESSAGES = [{"role": "user", "content": "测试"}]


class _FakeCompletions:
    def __init__(self, content="模型结果", usage=None, error=None):
        self._content = content
        self._usage = usage
        self._error = error

    def create(self, **kwargs):
        if self._error is not None:
            raise self._error
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._content))],
            usage=self._usage,
        )


def _patch_llm(monkeypatch, content="模型结果", usage=None, error=None):
    fake_client = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions(content, usage, error)))
    monkeypatch.setattr(client_module, "_get_client", lambda cfg=None: fake_client)


@pytest.fixture(autouse=True)
def _clean_context():
    clear_llm_context()
    yield
    clear_llm_context()


def _calls() -> list:
    return get_repository().llm_calls


def test_success_writes_llm_call(monkeypatch) -> None:
    _patch_llm(monkeypatch, content="洞察正文", usage=SimpleNamespace(prompt_tokens=12, completion_tokens=34))
    set_llm_context("task-1", "insight")

    assert client_module.call_llm_messages(MESSAGES, cfg=CFG) == "洞察正文"

    assert len(_calls()) == 1
    row = _calls()[0]
    assert row["task_id"] == "task-1"
    assert row["section"] == "insight"
    assert row["capability"] == "text"
    assert row["provider"] == "llm.example.com"
    assert row["model"] == "mock-model"
    assert row["prompt_version"] == "m1b-v1"
    assert row["status"] == "success"
    assert row["error"] == ""
    assert row["latency_ms"] >= 0
    assert row["tokens_in"] == 12
    assert row["tokens_out"] == 34
    assert CFG["api_key"] not in str(row)


def test_error_writes_llm_call_and_reraises(monkeypatch) -> None:
    _patch_llm(monkeypatch, error=RuntimeError(f"上游拒绝 key={CFG['api_key']}"))
    set_llm_context("task-2", "listing")

    with pytest.raises(RuntimeError):
        client_module.call_llm_messages(MESSAGES, cfg=CFG)

    assert len(_calls()) == 1
    row = _calls()[0]
    assert row["task_id"] == "task-2"
    assert row["section"] == "listing"
    assert row["status"] == "error"
    assert row["error"]
    assert CFG["api_key"] not in row["error"]
    assert row["tokens_in"] == 0 and row["tokens_out"] == 0


def test_empty_content_recorded_as_error(monkeypatch) -> None:
    _patch_llm(monkeypatch, content="   ")
    set_llm_context("task-3", "quality")

    with pytest.raises(RuntimeError):
        client_module.call_llm_messages(MESSAGES, cfg=CFG)

    assert [row["status"] for row in _calls()] == ["error"]


def test_missing_usage_records_zero_tokens(monkeypatch) -> None:
    _patch_llm(monkeypatch, usage=None)
    set_llm_context("task-4", "compliance")

    client_module.call_llm_messages(MESSAGES, cfg=CFG)

    row = _calls()[0]
    assert row["tokens_in"] == 0 and row["tokens_out"] == 0
    assert row["status"] == "success"


def test_run_pipeline_sets_context_per_section(monkeypatch) -> None:
    seen: list = []
    quality_contexts: list = []

    def fake_agent(*args, **kwargs):
        seen.append(get_llm_context())
        return "stub"

    def fake_quality(*args, **kwargs):
        quality_contexts.append(get_llm_context())
        return "stub"

    def fake_compliance(*args, **kwargs):
        seen.append(get_llm_context())
        # M27：v2 初次生成以三元组签名调用（review_context 非 None），返回值随签名演进
        if kwargs.get("review_context") is not None:
            return [], "raw", {}
        return [], "raw"

    # M24a：v2 流水线新增 product 段，逐段上下文断言随之演进（product 首段）
    monkeypatch.setattr(pipeline_module, "product_analysis", fake_agent)
    monkeypatch.setattr(pipeline_module, "market_insight", fake_agent)
    monkeypatch.setattr(pipeline_module, "localize_listing", fake_agent)
    monkeypatch.setattr(pipeline_module, "compliance_check", fake_compliance)
    monkeypatch.setattr(pipeline_module, "quality_check", fake_quality)

    task_id = task_manager.create_task()
    pipeline_module.run_pipeline(task_id, {"platform": ""})

    # M28（C-TEST-ADAPT@1）：v2 段上下文序列为四段（product/insight/listing/compliance）
    assert seen == [
        (task_id, "product"),
        (task_id, "insight"),
        (task_id, "listing"),
        (task_id, "compliance"),
    ]
    # M28：v2 流水线不再执行 quality 段，quality_check stub 不会被调用
    assert quality_contexts == []
    assert get_llm_context() == (None, None)
    assert _calls() == []


def test_demo_pipeline_writes_no_llm_call(monkeypatch) -> None:
    monkeypatch.setattr(pipeline_module, "DEMO_STEP_SECONDS", 0)
    task_id = task_manager.create_task()

    pipeline_module.run_demo_pipeline(task_id)

    assert _calls() == []
    task = task_manager.get_task(task_id) or {}
    assert task.get("status") == "done"