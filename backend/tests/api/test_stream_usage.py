"""Backend contracts for partial text, request negotiation and model costs."""
import asyncio
import json
from contextlib import aclosing
from types import SimpleNamespace

from app.agents import client as llm_client
from app.api.v1 import competitors, stream
from app.domain.report_stream import PREVIEW_KEY, ReportPreview
from app.domain.usage import call_usage
from app.storage.db import build_engine, init_db
from app.storage.llm_trace import llm_scope
from app.storage.repository import SqlRepository, get_repository, record_llm_call


def _frame(raw):
    event, data = raw.strip().split("\n", 1)
    return event.removeprefix("event: "), json.loads(data.removeprefix("data: "))


def test_report_stream_resumes_prefix_and_uses_utf16_offsets(monkeypatch):
    async def exercise():
        repo = get_repository()
        task_id = repo.create_task()
        repo.update_task(task_id, stage="insight")
        preview = ReportPreview(repo, task_id, "fixture-run", "insight")
        preview.append("市场🌏")
        async with aclosing(stream._event_stream(task_id)) as first:
            assert _frame(await anext(first))[0] == "status"
            assert _frame(await anext(first)) == ("section_delta", {"section": "insight", "text": "市场🌏", "offset": 0})
            preview.append("增长")
            preview.flush()
            assert _frame(await anext(first)) == ("section_delta", {"section": "insight", "text": "增长", "offset": 4})
            async with aclosing(stream._event_stream(task_id)) as late:
                assert _frame(await anext(late))[0] == "status"
                assert _frame(await anext(late))[1] == {"section": "insight", "text": "市场🌏增长", "offset": 0}
            repo.append_result(task_id, insight="已保存的完整正文")
            repo.set_section_time(task_id, "insight")
            repo.update_task(task_id, status="done", stage="", **{PREVIEW_KEY: None})
            assert _frame(await anext(first))[0] == "status"
            assert _frame(await anext(first))[0] == "section"
            assert _frame(await anext(first))[0] == "done"

    monkeypatch.setattr(stream, "POLL_INTERVAL_SECONDS", 0)
    asyncio.run(exercise())


def test_compliance_stream_previews_only_complete_rows():
    repo = get_repository()
    task_id = repo.create_task()
    preview = ReportPreview(repo, task_id, "fixture-run", "compliance")
    preview.append('[{"item":"标识","risk_level":"红",')
    assert PREVIEW_KEY not in repo.get_task(task_id)["result"]
    preview.append('"action":"补标"}')
    preview.flush()
    text = repo.get_task(task_id)["result"][PREVIEW_KEY]["text"]
    assert "| 标识 | 红 |" in text
    assert "| 补标 |" in text


def test_competitor_stream_uses_one_completion_and_structured_final(client, monkeypatch):
    calls = []

    async def fake_stream(messages, **kwargs):
        calls.append(messages)
        yield '{"summary":"对比\\uD83C'
        yield '\\uDF0F，结果'
        yield '已就绪","strengths":[],"opportunities":[],"caveats":[]}'

    monkeypatch.setattr(competitors.llm_config, "text_ready", lambda _: True)
    monkeypatch.setattr(competitors, "stream_llm_messages", fake_stream)
    task_id = get_repository().create_task()
    get_repository().append_result(task_id, insight="保存版报告")
    request = {"own_product": {"name": "自家"}, "competitors": [{"name": "竞品"}]}
    headers = {"Accept": "text/event-stream, application/json", "X-Force-Mode": "real"}
    missing = client.post("/api/v1/competitors/compare", headers=headers, json={
        **request, "report_context": {"task_id": "absent"},
    })
    assert missing.status_code == 404
    response = client.post("/api/v1/competitors/compare", headers=headers, json={
        **request, "report_context": {"task_id": task_id},
    })
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = [_frame(part) for part in response.text.strip().split("\n\n")]
    assert [kind for kind, _ in frames] == ["summary_delta", "summary_delta", "summary_delta", "done"]
    assert "".join(data["text"] for _, data in frames[:-1]) == "对比🌏，结果已就绪"
    assert frames[-1][1]["analysis"]["summary"] == "对比🌏，结果已就绪"
    assert len(calls) == 1
    assert "保存版报告" in calls[0][-1]["content"]


def test_usage_aggregates_billing_snapshots_and_legacy_usage(client, monkeypatch):
    repo = get_repository()
    task_id = repo.create_task()
    other_id = repo.create_task()
    monkeypatch.setenv("LLM_TEXT_PRICING_JSON", json.dumps({
        "test.example/model": {"currency": "USD", "input_per_million": "0.17", "output_per_million": "1.20"},
    }))
    priced = call_usage({"prompt_tokens": 3, "completion_tokens": 4}, "test.example", "model")
    zero = call_usage({"prompt_tokens": 0, "completion_tokens": 0, "billing": {
        "currency": "EUR", "amount_micros": 0,
    }}, "test.example", "model")
    record_llm_call(task_id, "insight", usage_details=priced)
    record_llm_call(task_id, "insight", usage_details=zero)
    record_llm_call(task_id, "", status="error", tokens_in=8)
    record_llm_call(other_id, "insight", usage_details=priced)
    monkeypatch.setenv("LLM_TEXT_PRICING_JSON", "{}")

    response = client.get(f"/api/v1/tasks/{task_id}/usage").json()
    assert response["totals"] == {
        "calls": 3, "input_tokens": 11, "output_tokens": None, "unpriced_calls": 1,
        "costs": [{"currency": "EUR", "amount_micros": 0}, {"currency": "USD", "amount_micros": 5}],
    }
    assert [row["section"] for row in response["breakdown"]] == ["insight", None]
    assert response["breakdown"][0]["output_tokens"] == 4
    assert client.get("/api/v1/tasks/absent/usage").status_code == 404


def test_cancelled_upstream_closes_and_records_call(monkeypatch):
    class Source:
        closed = False

        def __aiter__(self):
            return self

        async def __anext__(self):
            delta = SimpleNamespace(content="正文")
            usage = SimpleNamespace(prompt_tokens=7, completion_tokens=0)
            return SimpleNamespace(choices=[SimpleNamespace(delta=delta)], usage=usage)

        async def close(self):
            self.closed = True

    source = Source()

    async def create(**kwargs):
        assert kwargs["stream"] is True
        return source

    async def close():
        pass

    monkeypatch.setattr(llm_client, "_new_stream_client", lambda cfg: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)), close=close,
    ))
    task_id = get_repository().create_task()

    async def exercise():
        with llm_scope(task_id, "insight"):
            output = llm_client.stream_llm_messages([], cfg={"text_model": "test"})
            assert await anext(output) == "正文"
            await output.aclose()

    asyncio.run(exercise())
    assert source.closed
    row, = get_repository().list_llm_calls(task_id)
    assert row["status"] == "cancelled"
    assert row["usage_details"] == {"input_tokens": 7, "output_tokens": 0}


def test_sqlite_cost_column_migrates_existing_rows(tmp_path):
    engine = build_engine(f"sqlite:///{tmp_path / 'usage.db'}")
    try:
        init_db(engine)
        repo = SqlRepository(engine)
        task_id = repo.create_task()
        repo.record_llm_call(task_id=task_id, section="insight", tokens_in=15)
        with engine.begin() as connection:
            connection.exec_driver_sql("ALTER TABLE llm_call DROP COLUMN usage_details")
        init_db(engine)
        init_db(engine)
        row, = repo.list_llm_calls(task_id)
        assert row["tokens_in"] == 15 and row["usage_details"] is None
    finally:
        engine.dispose()
