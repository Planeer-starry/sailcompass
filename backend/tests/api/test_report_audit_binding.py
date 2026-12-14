"""Exercise the non-demo HTTP path with deterministic SDK responses, never a model provider."""
import json
from types import SimpleNamespace

import pytest

from app.agents import client as llm
from app.domain import pipeline
from app.storage.db import build_engine, init_db
from app.storage.llm_trace import get_llm_context
from app.storage.repository import SqlRepository, get_repository, set_repository

INFO = {"product": "SC-500 316 不锈钢保温杯", "params": "容量 500 mL，重量 280 g", "market": "美国", "platform": "Amazon"}
BODIES = {"product": "容量 500 mL", "insight": "目标市场：美国", "listing": "容量 500 mL"}
CHECKS = {section: {"status": "pass", "summary": "已比对提交资料"} for section in BODIES}
FINDING = {"source": "listing", "field": "规格呈现", "category": "LOGIC", "severity": "HIGH",
           "original_content": BODIES["listing"], "problem": "需要核验可用容量", "recommended_fix": "比对检测记录"}
SECTIONS = [*BODIES, "compliance"]
OLD_VERSIONS = dict.fromkeys(SECTIONS, 1)


def review(flagged):
    return json.dumps({"checks": CHECKS, "rows": [], "findings": [FINDING] if flagged else []})


@pytest.fixture
def sdk(client, monkeypatch):
    # Keep routing, prompts, streaming, metering, parser, persistence and release logic intact.
    monkeypatch.setitem(client.headers, "X-Force-Mode", "real")
    for key, value in {"API_BASE_URL": "https://fixture.invalid", "API_KEY": "fixture",
                       "MODEL": "offline-test", "LLM_CACHE_ENABLED": "0"}.items():
        monkeypatch.setenv(key, value)
    state = SimpleNamespace(answers=[], contexts=[])
    usage = SimpleNamespace(prompt_tokens=2, completion_tokens=3, billing={"currency": "USD", "amount_micros": 7})

    def next_answer():
        state.contexts.append(get_llm_context())
        answer = state.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def stream(**kwargs):
        async def chunks():
            delta = SimpleNamespace(content=next_answer())
            yield SimpleNamespace(choices=[SimpleNamespace(delta=delta)], usage=usage)

        return chunks()

    async def close():
        pass

    def sync(**kwargs):
        message = SimpleNamespace(content=next_answer())
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)

    def stub(create):
        return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)), close=close)

    monkeypatch.setattr(llm, "_new_stream_client", lambda cfg: stub(stream))
    monkeypatch.setattr(llm, "_get_client", lambda cfg: stub(sync))
    return state


def create(client, sdk, *, flagged=False, score='{"score":4}'):
    sdk.answers.extend([*BODIES.values(), review(flagged), score])
    result = client.post("/api/v1/tasks", json=INFO)
    assert result.status_code == 200
    task_id = result.json()["task"]["id"]
    root = "/api/v1/tasks/" + task_id
    task = client.get(root).json()["task"]
    assert task["status"] == "done" and task["demo"] is False
    assert not sdk.answers
    return task_id, root


@pytest.mark.parametrize("failed", [False, True])
def test_score_call_belongs_to_report_even_if_scoring_fails(client, sdk, failed):
    task_id, root = create(client, sdk, score=TimeoutError() if failed else '{"score":4}')
    expected = [*SECTIONS, "opportunity_score"]
    assert sdk.contexts == [(task_id, section) for section in expected]
    assert get_repository().list_llm_calls("") == []
    task = client.get(root).json()["task"]
    assert task["opportunity_score"] == (None if failed else 4)
    execution = client.get(root + "/execution").json()
    assert [r["section"] for r in execution["runs"]] == SECTIONS
    for data in (execution, client.get(root + "/trace").json()):
        assert [row["section"] for row in data["calls"]] == expected
        assert data["calls"][-1]["status"] == ("error" if failed else "success")
    usage = client.get(root + "/usage").json()
    assert [row["section"] for row in usage["breakdown"]] == expected
    assert usage["totals"] == {
        "calls": 5, "input_tokens": None if failed else 10, "output_tokens": None if failed else 15,
        "unpriced_calls": int(failed), "costs": [{"currency": "USD", "amount_micros": 28 if failed else 35}],
    }


@pytest.mark.parametrize("sqlite", [False, True], ids=["memory", "sqlite"])
@pytest.mark.parametrize("first_flagged", [True, False], ids=["needs-review-first", "clean-first"])
def test_same_source_checks_do_not_share_model_findings(client, sdk, tmp_path, sqlite, first_flagged):
    engine = None
    if sqlite:
        engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/snapshots.db")
        init_db(engine)
        set_repository(SqlRepository(engine))
    try:
        task_id, root = create(client, sdk, flagged=first_flagged)
        expected = (422, 200) if first_flagged else (200, 422)
        old = {"format": "md", "versions": OLD_VERSIONS}
        assert client.post(root + "/export", json=old).status_code == expected[0]
        sdk.answers.append(review(not first_flagged))
        assert client.post(root + "/retry", json={"from_stage": "compliance"}).status_code == 200
        assert client.post(root + "/export", json={"format": "md"}).status_code == expected[1]
        assert client.post(root + "/export", json=old).status_code == expected[0]
        trace = client.get(root + "/execution").json()
        first, second = trace["audits"]
        assert first["source_versions"] == second["source_versions"]
        assert first["audit_id"] != second["audit_id"] == trace["review"]["audit_id"]
        repo = get_repository()
        current = {**OLD_VERSIONS, "compliance": 2}
        before = repo.get_compliance_snapshot(task_id, OLD_VERSIONS)
        after = repo.get_compliance_snapshot(task_id, current)
        assert before["checks"] == after["checks"] == client.get(root).json()["task"]["compliance_review"]["checks"]
        assert before["audit_id"] == first["audit_id"] and after["audit_id"] == second["audit_id"]
        # A manual recheck writes a fresh snapshot even when all four versions stay the same.
        sdk.answers.append(review(first_flagged))
        assert client.post(root + "/compliance/recheck").status_code == 200
        trace = client.get(root + "/execution").json()
        latest = repo.get_compliance_snapshot(task_id, current)
        assert latest["audit_id"] == trace["review"]["audit_id"] != second["audit_id"]
        assert latest["id"] != after["id"] and latest["checks"] == after["checks"]
        assert client.post(root + "/export", json={"format": "md"}).status_code == expected[0]
        assert client.post(root + "/export", json=old).status_code == expected[0]
        assert [name for _, name in sdk.contexts].count("opportunity_score") == 1
    finally:
        if engine is not None:
            engine.dispose()


@pytest.mark.parametrize("legacy", [True, False])
def test_missing_bound_audit_blocks_without_invalidating_pre_audit_reports(client, sdk, monkeypatch, legacy):
    if legacy:
        monkeypatch.setattr(pipeline, "audited_snapshot_checks", lambda checks, _audit_id: checks)
    task_id, root = create(client, sdk)
    get_repository().append_result(task_id, agent_audits=[])
    gate = client.get(root + "/execution").json()["review"]
    assert gate["overall_status"] == ("PASS" if legacy else "NEEDS_REVIEW")
    assert client.post(root + "/export", json={"format": "md"}).status_code == (200 if legacy else 422)


def test_unbound_legacy_audits_use_completed_compliance_run_or_require_review(client, sdk, monkeypatch):
    monkeypatch.setattr(pipeline, "audited_snapshot_checks", lambda checks, _audit_id: checks)
    task_id, root = create(client, sdk, flagged=True)
    sdk.answers.append(review(False))
    assert client.post(root + "/retry", json={"from_stage": "compliance"}).status_code == 200
    assert client.post(root + "/export", json={"format": "md", "versions": OLD_VERSIONS}).status_code == 422
    assert client.post(root + "/export", json={"format": "md"}).status_code == 200
    get_repository().append_result(task_id, agent_runs=[])
    response = client.post(root + "/export", json={"format": "md"})
    assert response.status_code == 422 and response.json()["error"]["code"] == "COMPLIANCE_RELEASE_NEEDS_REVIEW"
