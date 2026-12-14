"""The preview is advisory only. Verify it against the existing save and release routes."""
import pytest

from app.api.v1 import sections_v1
from app.domain import pipeline
from app.domain.revision_impact import revision_impact
from app.storage.repository import get_repository

INFO = {"product": "SC-500 316 不锈钢保温杯", "params": "容量 500 mL，重量 280 g", "market": "美国",
        "platform": "Amazon", "selling_points": "保冷 12 小时"}
SOURCES = ("product", "insight", "listing")


@pytest.fixture
def report(client, monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    created = client.post("/api/v1/tasks", json=INFO)
    assert created.status_code == 200
    url = "/api/v1/tasks/" + created.json()["task"]["id"]
    detail = client.get(url).json()["task"]
    assert detail["status"] == "done" and detail["demo"] is True
    return url, detail


def compare(original, draft, info=INFO):
    task = {"result": {s: original for s in SOURCES}, "compliance_review": {"state": "current"}, "info": info}
    return revision_impact(task, "listing", 1, draft)


@pytest.mark.parametrize(("original", "draft", "kind"), [
    ("容量 500 mL", "容量 500 mL", "unchanged"),
    ("容量 500 mL", "容量 500mL", "formatting"),
    ("重量 280g\n便携", "重量 280g\r\n便携", "formatting"),
    ("容量 0.5 L", "容量 05 L", "facts_changed"),
    ("容量 0.5 L", "容量 500 mL", "uncertain"),
    ("不保证防水", "保证防水", "uncertain"),
    ("FDA-approved", "FDA approved", "uncertain"),
    ("可使用。不要加热。", "可使用，不要加热。", "uncertain"),
    ("12 hours", "1 2 hours", "uncertain"),
    ("- 标题\n- 说明", "- 标题\n\n- 说明", "uncertain"),
    ("500 mL", "500 mL  ", "uncertain"),
])
def test_only_exact_identity_can_leave_a_current_review_unchanged(original, draft, kind):
    preview = compare(original, draft)
    assert preview["kind"] == kind
    assert preview["requires_recheck"] == (kind != "unchanged")
    assert ("compliance" in preview["needs_review"]) == (kind != "unchanged")


def test_values_are_normalized_and_only_one_submitted_value_can_conflict():
    preview = compare(
        "目标市场：美国\n316 不锈钢，容量 0.5 L，重量 0.28 kg；保冷 720 分钟",
        "目标市场：加拿大\n304 不锈钢，容量 750 毫升，重量 300 克；保冷 18 小时",
    )
    fields = {item["field"]: item for item in preview["changes"]}
    assert set(fields) == {"capacity", "weight", "market", "material", "cold"}
    assert all(item["conflict"] for item in fields.values())
    assert fields["capacity"] == {"field": "capacity", "label": "容量", "before": "500 mL", "after": "750 mL",
                                   "submitted": "500 mL", "conflict": True}
    assert fields["weight"]["before"] == "280 g"
    assert fields["cold"]["before"] == "12 小时"
    multiple = compare("500 mL", "900 mL", {"params": "500 mL / 750 mL"})
    assert multiple["changes"][0]["conflict"] is False


@pytest.mark.parametrize(("section", "reused", "review"), [
    ("product", [], ["insight", "listing", "compliance"]),
    ("insight", ["product"], ["listing", "compliance"]),
    ("listing", ["product", "insight"], ["compliance"]),
])
def test_preview_does_not_save_and_actual_edit_still_blocks_export(client, report, monkeypatch, section, reused, review):
    url, task = report
    path = url + "/sections/" + section
    repo = get_repository()
    task_id = task["id"]
    original = task["sections"][section]
    draft = original + "\n容量 750 mL。私人草稿片段"

    def state():
        return (repo.get_task(task_id), repo.list_compliance_snapshots(task_id),
                repo.get_compliance_rows(task_id), repo.list_llm_calls(task_id))

    before = state()
    with monkeypatch.context() as mp:
        def unavailable(*_args, **_kwargs):
            raise AssertionError("Preview should not resolve model settings or write a section")

        mp.setattr(sections_v1.llm_config, "resolve_llm_config", unavailable)
        mp.setattr(sections_v1, "_write_section", unavailable)
        response = client.post(path + "/impact", json={"original": original, "content": draft})
    assert response.status_code == 200 and response.headers["cache-control"] == "private, no-store"
    assert "私人草稿片段" not in response.text
    result = response.json()
    assert result["current_version"] == 1 and result["kind"] == "facts_changed"
    assert result["reused"] == reused and result["needs_review"] == review
    assert result["requires_recheck"] is True and result["changes"][0]["conflict"] is True
    assert state() == before
    assert client.post(url + "/export", json={"format": "md"}).json()["error"]["code"] == "COMPLIANCE_PENDING"
    saved = client.patch(path, json={"content": draft})
    assert saved.status_code == 200 and saved.json()["revision"] == 2
    assert client.get(url).json()["task"]["needs_review"] == review
    assert client.post(url + "/export", json={"format": "md"}).json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"
    same = client.post(path + "/impact", json={"content": draft}).json()
    assert same["kind"] == "unchanged" and same["requires_recheck"] is True
    assert same["needs_review"] == review
    assert client.post(path + "/impact", json={"original": original, "content": draft}).status_code == 409


def test_typography_does_not_reuse_a_prior_release_decision(client, report):
    url, task = report
    for row in task["compliance_rows"]:
        if row["risk_level"] in ("红", "黄"):
            assert client.patch(url + "/compliance/" + row["row_key"], json={"status": "已确认"}).status_code == 200
    path = url + "/sections/listing"
    revised = task["sections"]["listing"].replace("500 mL", "500mL")
    preview = client.post(path + "/impact", json={"content": revised}).json()
    assert preview["kind"] == "formatting" and preview["requires_recheck"] is True
    assert client.post(url + "/export", json={"format": "md"}).status_code == 200
    assert client.patch(path, json={"content": revised}).status_code == 200
    result = client.post(url + "/export", json={"format": "md"})
    assert result.status_code == 422 and result.json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"


def test_impact_cannot_clear_earlier_pending_flags(client, report):
    url, task = report
    assert client.patch(url + "/sections/product", json={"content": "容量 750 mL"}).status_code == 200
    preview = client.post(url + "/sections/listing/impact", json={"content": "容量 750 mL"}).json()
    assert preview["reused"] == ["product"]
    assert preview["needs_review"] == ["insight", "listing", "compliance"]


def test_preview_rejects_other_workflows_incomplete_runs_and_non_text_fields(client, report):
    url, task = report
    path = url + "/sections/listing/impact"
    repo = get_repository()
    for body, expected in [({"content": "  "}, 400), ({"content": "a" * 100_001}, 422),
                           ({"content": "abc", "instruction": "改写"}, 422)]:
        assert client.post(path, json=body).status_code == expected
    for section in ("compliance", "quality"):
        assert client.post(f"{url}/sections/{section}/impact", json={"content": "abc"}).status_code == 422
    repo.update_task(task["id"], status="running")
    assert client.post(path, json={"content": "abc"}).status_code == 409
    repo.update_task(task["id"], workflow_version=1, status="done")
    assert client.post(path, json={"content": "abc"}).status_code == 400


def test_anonymous_viewer_cannot_preview_an_account_report(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-only")
    task_id = get_repository().create_task(owner_id="other")
    response = client.post(f"/api/v1/tasks/{task_id}/sections/listing/impact", json={"content": "abc"})
    assert response.status_code == 404
