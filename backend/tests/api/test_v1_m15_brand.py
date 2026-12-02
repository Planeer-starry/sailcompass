"""M15 第2轮：品牌运营 Agent（JSON / SSE）测试。

覆盖：空资料与字段校验、三档周期、七个小节、演示标记、续改、SSE 分片拼接一致、
一次提交只执行一次模型请求、取消后关闭上游。
"""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from app.api.v1 import brand_operations_v1 as brand_mod
from app.main import app

PATH = "/api/v1/agents/brand-operations/plan"
ORIGIN = "http://testserver"
HEADINGS = (
    "## 品牌定位",
    "## 目标受众",
    "## 可验证的差异化主张",
    "## 渠道内容栏目",
    "## 按周期行动清单",
    "## 衡量指标",
    "## 待补资料",
)


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _brief(**overrides) -> dict:
    data = {
        "product": "500mL通勤保温杯",
        "brand": "北岸日用",
        "market": "英国",
        "channel": "TikTok Shop",
        "goal": "launch",
        "days": 30,
        "notes": "每周可拍摄两条短视频",
    }
    data.update(overrides)
    return data


def _events(text: str) -> list[tuple[str, dict]]:
    """解析 SSE 文本为 (event, data) 列表，忽略注释心跳。"""
    result = []
    for block in (text or "").split("\n\n"):
        event = None
        data = None
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[len("event: "):]
            elif line.startswith("data: "):
                data = line[len("data: "):]
        if event and data:
            result.append((event, json.loads(data)))
    return result


def test_empty_product_returns_400():
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(product="   ")})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_product_too_long_returns_400():
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(product="x" * 121)})
    assert resp.status_code == 400


def test_invalid_goal_returns_400():
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(goal="grow")})
    assert resp.status_code == 400


def test_invalid_days_returns_400():
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(days=14)})
    assert resp.status_code == 400


@pytest.mark.parametrize("days", [7, 30, 90])
def test_demo_plan_all_cycles_contain_sections(days):
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(days=days)})
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is True
    for heading in HEADINGS:
        assert heading in body["plan_markdown"]
    assert len(body["plan_markdown"]) <= 16000


def test_demo_marks_missing_facts_as_pending():
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(brand="", notes="")})
    markdown = resp.json()["plan_markdown"]
    assert "待确认" in markdown
    assert "品牌名" in markdown


def test_revision_returns_full_adjusted_plan():
    body = {
        "brief": _brief(),
        "revision": {"instruction": "更强调礼品场景", "previous_plan": "## 品牌定位\n旧版内容"},
    }
    with _client() as client:
        resp = client.post(PATH, json=body)
    markdown = resp.json()["plan_markdown"]
    assert resp.status_code == 200
    assert "更强调礼品场景" in markdown
    for heading in HEADINGS:
        assert heading in markdown


def test_revision_instruction_too_long_returns_400():
    body = {
        "brief": _brief(),
        "revision": {"instruction": "x" * 301, "previous_plan": "旧版"},
    }
    with _client() as client:
        resp = client.post(PATH, json=body)
    assert resp.status_code == 400


def test_revision_previous_plan_too_long_returns_400():
    body = {
        "brief": _brief(),
        "revision": {"instruction": "调整", "previous_plan": "x" * 16001},
    }
    with _client() as client:
        resp = client.post(PATH, json=body)
    assert resp.status_code == 400


def test_demo_sse_chunks_match_done():
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief(days=7)}, headers={
            "Accept": "text/event-stream, application/json",
        })
    assert resp.headers["content-type"].startswith("text/event-stream")
    events = _events(resp.text)
    deltas = "".join(data["text"] for event, data in events if event == "plan_delta")
    done = [data for event, data in events if event == "done"]
    assert done and done[0]["demo"] is True
    assert deltas == done[0]["plan_markdown"]


def test_real_sse_makes_single_model_request(monkeypatch):
    monkeypatch.setenv("API_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("API_KEY", "sk-test")
    monkeypatch.setenv("MODEL", "text-model")
    calls = {"count": 0}

    async def fake_stream(messages, temperature=0.3, cfg=None):
        calls["count"] += 1
        for chunk in ("## 品牌定位\n", "- 第一段\n", "## 待补资料\n- 待确认"):
            yield chunk

    monkeypatch.setattr(brand_mod, "stream_llm_messages", fake_stream)
    with _client() as client:
        resp = client.post(PATH, json={"brief": _brief()}, headers={
            "Accept": "text/event-stream, application/json",
        })
    events = _events(resp.text)
    deltas = "".join(data["text"] for event, data in events if event == "plan_delta")
    done = [data for event, data in events if event == "done"][0]
    assert calls["count"] == 1
    assert done["demo"] is False
    assert deltas == done["plan_markdown"]


def test_cancel_closes_upstream(monkeypatch):
    closed = {"value": False}

    async def fake_stream(messages, temperature=0.3, cfg=None):
        try:
            yield "a"
            yield "b"
        finally:
            closed["value"] = True

    monkeypatch.setattr(brand_mod, "stream_llm_messages", fake_stream)
    brief = _brief()

    async def run():
        generator = brand_mod._stream_plan([], False, {"from_header": False}, brief, None)
        await anext(generator)
        await generator.aclose()

    asyncio.run(run())
    assert closed["value"] is True