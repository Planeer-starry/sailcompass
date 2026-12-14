"""Offline SC-500 release rehearsal, through the same v1 routes used by the UI.

Only generated sample data and a temporary SQLite file are used. Risk confirmations
below stand in for a reviewer in an isolated test, never in the application.
"""
from io import BytesIO

import fitz
import pytest
from docx import Document

from app.api.v1 import sections_v1
from app.domain import compliance, pipeline, revision
from app.storage.db import build_engine, init_db
from app.storage.repository import SqlRepository, get_repository, set_repository

SC_500 = {
    "product": "SC-500 316 不锈钢保温杯",
    "selling_points": "316 不锈钢内胆、便于携带",
    "params": "容量 500 mL，重量 280 g",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}
SOURCES = ("product", "insight", "listing")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)

    def no_provider(*_args, **_kwargs):
        raise AssertionError("An offline sample must not call a provider")

    for name in ("product_analysis", "market_insight", "localize_listing", "compliance_check", "opportunity_score"):
        monkeypatch.setattr(pipeline, name, no_provider)
    monkeypatch.setattr(compliance, "compliance_check", no_provider)
    monkeypatch.setattr(revision, "revise_section", no_provider)


def create(client):
    response = client.post("/api/v1/tasks", json=SC_500)
    assert response.status_code == 200, response.text
    url = "/api/v1/tasks/" + response.json()["task"]["id"]
    detail = client.get(url).json()["task"]
    assert detail["demo"] and detail["status"] == "done" and detail["workflow_version"] == 2
    return url, detail


def pending(rows):
    return [r for r in rows if r["risk_level"] in ("红", "黄") and r["action_status"] == "待处理"]


def change(client, url, row, status="已确认"):
    res = client.patch(f"{url}/compliance/{row['row_key']}", json={"status": status})
    assert res.status_code == 200, res.text
    return res.json()["pending_count"]


def assert_blocked(response, count):
    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "COMPLIANCE_PENDING"
    assert body["details"]["pending"] == count


@pytest.mark.parametrize("retry", [False, True], ids=["recheck", "resume-compliance"])
def test_review_uses_saved_listing_instead_of_rebuilding_one(client, retry):
    url, before = create(client)
    task_id = before["id"]
    repo = get_repository()
    revised = "SC-500 316 stainless steel, 500 mL. Waterproof."
    edit = client.patch(url + "/sections/listing", json={"content": revised})
    assert edit.status_code == 200 and edit.json()["revision"] == 2
    old = client.post(url + "/export", json={"format": "md"})
    assert old.status_code == 422 and old.json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"
    saved = {s: repo.get_revisions(task_id, s) for s in SOURCES}
    if retry:
        review = client.post(url + "/retry", json={"from_stage": "compliance"})
    else:
        review = client.post(url + "/compliance/recheck")
    assert review.status_code == 200, review.text
    task = client.get(url).json()["task"]
    assert task["status"] == "done"
    assert task["sections"]["listing"] == revised
    assert saved == {s: repo.get_revisions(task_id, s) for s in SOURCES}
    assert task["compliance_review"]["checks"]["listing"]["version"] == 2
    assert "compliance" not in task["needs_review"]
    row = next(r for r in task["compliance_rows"] if r["item"] == "文案违禁词检查")
    assert row["risk_level"] == "红" and "waterproof" in row["basis"].lower()
    trace = client.get(url + "/execution").json()
    assert "waterproof" in trace["word_check"]["banned_hits"]
    assert trace["review"]["versions"] == {"product": 1, "insight": 1, "listing": 2}
    assert_blocked(client.post(url + "/export", json={"format": "pdf"}), len(pending(task["compliance_rows"])))
    edit = client.patch(url + "/sections/listing", json={"content": "SC-500, 316 stainless steel, 500 mL."})
    assert edit.status_code == 200
    assert client.post(url + "/compliance/recheck").status_code == 200
    assert not client.get(url + "/execution").json()["word_check"]["banned_hits"]


def test_demo_review_does_not_claim_edited_specs_are_original(client):
    url, _ = create(client)
    edit = client.patch(url + "/sections/product", json={"content": "SC-500，内胆表面处理方式待确认"})
    assert edit.status_code == 200
    assert client.post(url + "/compliance/recheck").status_code == 200
    check = client.get(url).json()["task"]["compliance_review"]["checks"]["product"]
    assert check["version"] == 2
    assert check["status"] == "manual_review"
    assert "未发现不一致" not in check["summary"]


@pytest.mark.parametrize("field,value", [
    ("risk_level", "红"), ("action", "补充新的检测报告"), ("need_verify", "否"),
])
def test_changed_review_obligation_needs_a_new_decision(client, monkeypatch, field, value):
    url, task = create(client)
    rows = pending(task["compliance_rows"])
    target = next(r for r in rows if r["risk_level"] == "黄" and r["need_verify"] == "是")
    same = next(r for r in rows if r["item"] != target["item"])
    change(client, url, target)
    change(client, url, same)
    original = compliance.build_demo_result

    def changed(*args, **kwargs):
        data = original(*args, **kwargs)
        next(r for r in data["compliance"] if r["item"] == target["item"])[field] = value
        return data

    monkeypatch.setattr(compliance, "build_demo_result", changed)
    recheck = client.post(url + "/compliance/recheck")
    assert recheck.status_code == 200, recheck.text
    payload = recheck.json()
    assert same["row_key"] in payload["preserved"]
    assert target["row_key"] not in payload["preserved"]
    updated = next(r for r in payload["rows"] if r["row_key"] == target["row_key"])
    assert updated["action_status"] == "待处理"


def test_saved_demo_remains_offline_after_settings_change(client, monkeypatch):
    url, _ = create(client)
    monkeypatch.setattr(sections_v1, "force_demo", lambda _request: False)
    monkeypatch.setattr(sections_v1.llm_config, "text_ready", lambda _cfg: True)
    result = client.patch(url + "/sections/listing", json={"instruction": "突出 500 mL 容量"})
    assert result.status_code == 200 and result.json()["demo"] is True


def test_sc500_restart_export_and_reopen(client, tmp_path):
    """Exercise real serializers and reopen the database between decisions."""
    db = f"sqlite:///{tmp_path.as_posix()}/review.db"
    engine = build_engine(db)
    try:
        init_db(engine)
        set_repository(SqlRepository(engine=engine))
        url, task = create(client)
        rows = pending(task["compliance_rows"])
        assert len(rows) >= 2
        assert_blocked(client.post(url + "/export", json={"format": "pdf"}), len(rows))
        assert change(client, url, rows[0]) == len(rows) - 1
        engine.dispose()
        engine = build_engine(db)
        init_db(engine)
        set_repository(SqlRepository(engine=engine))
        after = client.get(url).json()["task"]
        assert len(pending(after["compliance_rows"])) == len(rows) - 1
        assert_blocked(client.post(url + "/export", json={"format": "docx"}), len(rows) - 1)
        for index, row in enumerate(rows[1:], 2):
            assert change(client, url, row) == len(rows) - index
        # Save an additional clean snapshot, without altering the initial one.
        assert client.post(url + "/compliance/recheck").status_code == 200
        first, second = get_repository().list_compliance_snapshots(task["id"])
        assert len(pending(first["rows"])) == len(rows) and not pending(second["rows"])
        # M24a: unselected sections keep the old API default. The v2 dialog explicitly sends all four.
        compatible = client.post(url + "/export", json={"format": "md"})
        assert compatible.status_code == 200
        assert "## 产品分析" not in compatible.text and "## 一、市场洞察" in compatible.text
        for fmt in ("md", "pdf", "docx"):
            exported = client.post(url + "/export", json={"format": fmt, "sections": [*SOURCES, "compliance"]})
            assert exported.status_code == 200, exported.status_code
            if fmt == "pdf":
                with fitz.open(stream=exported.content, filetype="pdf") as pdf:
                    text = "".join(page.get_text() for page in pdf)
            elif fmt == "docx":
                text = "".join(p.text for p in Document(BytesIO(exported.content)).paragraphs)
            else:
                text = exported.text
            text = "".join(text.split())
            assert "SC-500" in text and "316" in text and "500mL" in text
            assert "演示资料" in text
            headings = ("产品分析", "一、市场洞察", "二、上架文案", "三、合规体检")
            positions = [text.index(title) for title in headings]
            assert positions == sorted(positions)
            if fmt in ("md", "docx"):
                assert "信风队Tradewind" in text.split("仅供参考")[-1]
        assert change(client, url, rows[0], "待处理") == 1
        for versions in ({}, {"listing": 1}):
            assert_blocked(client.post(url + "/export", json={"format": "md", "versions": versions}), 1)
    finally:
        engine.dispose()


@pytest.mark.parametrize("section,text,expected", [
    ("product", "SC-500，容量 750 mL", "500 mL"),
    ("listing", "SC-500, 750 mL", "500 mL"),
    ("insight", "目标市场：加拿大", "美国"),
])
def test_correcting_an_offline_source_conflict_removes_only_that_finding(client, section, text, expected):
    url, original = create(client)
    before = {r["row_key"] for r in original["compliance_rows"]}
    assert client.patch(url + "/sections/" + section, json={"content": text}).status_code == 200
    review = client.post(url + "/compliance/recheck")
    assert review.status_code == 200, review.text
    conflicts = [r for r in review.json()["rows"] if r["row_key"] not in before and expected in r["basis"]]
    assert len(conflicts) == 1 and conflicts[0] in pending(conflicts)
    assert text in conflicts[0]["basis"]
    assert client.get(url).json()["task"]["compliance_review"]["checks"][section]["status"] == "risk"
    corrected = "目标市场：美国" if section == "insight" else "SC-500，容量 0.5 L"
    assert client.patch(url + "/sections/" + section, json={"content": corrected}).status_code == 200
    after = client.post(url + "/compliance/recheck").json()
    assert conflicts[0]["row_key"] not in {r["row_key"] for r in after["rows"]}
    assert client.get(url).json()["task"]["compliance_review"]["checks"][section]["status"] == "manual_review"


@pytest.mark.parametrize("sqlite", [False, True], ids=["memory", "sqlite"])
def test_recheck_cannot_overwrite_a_later_human_decision(client, tmp_path, monkeypatch, sqlite):
    engine = None
    try:
        if sqlite:
            engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/decisions.db")
            init_db(engine)
            set_repository(SqlRepository(engine=engine))
        url, task = create(client)
        row = pending(task["compliance_rows"])[0]
        change(client, url, row)
        repo = get_repository()
        original = compliance.build_demo_result
        snapshots = repo.list_compliance_snapshots(task["id"])

        def concurrent_change(*args, **kwargs):
            # Controlled interleaving: the reviewer reopens an item after the old rows were loaded.
            repo.set_compliance_status(task["id"], row["row_key"], "待处理")
            return original(*args, **kwargs)

        monkeypatch.setattr(compliance, "build_demo_result", concurrent_change)
        response = client.post(url + "/compliance/recheck")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "COMPLIANCE_RECHECK_CONFLICT"
        assert repo.list_compliance_snapshots(task["id"]) == snapshots
        current = client.get(url).json()["task"]
        assert current["status"] == "done" and current["compliance_review"]["state"] == "stale"
        assert row["row_key"] in {r["row_key"] for r in pending(current["compliance_rows"])}
        monkeypatch.setattr(compliance, "build_demo_result", original)
        assert client.post(url + "/compliance/recheck").status_code == 200
        assert_blocked(client.post(url + "/export", json={"format": "pdf"}), len(pending(task["compliance_rows"])))
    finally:
        if engine is not None:
            engine.dispose()


def test_sc500_retry_after_sqlite_restart_reuses_completed_stages(client, tmp_path, monkeypatch):
    db = f"sqlite:///{tmp_path.as_posix()}/retry.db"
    engine = build_engine(db)
    try:
        init_db(engine)
        set_repository(SqlRepository(engine=engine))
        save = pipeline._save_stage_version

        def interrupt(task_id, stage, *args, **kwargs):
            if stage == "listing":
                raise ValueError("演示检查点写入中断")
            return save(task_id, stage, *args, **kwargs)

        monkeypatch.setattr(pipeline, "_save_stage_version", interrupt)
        created = client.post("/api/v1/tasks", json=SC_500)
        assert created.status_code == 200
        task_id = created.json()["task"]["id"]
        url = "/api/v1/tasks/" + task_id
        assert client.get(url).json()["task"]["status"] == "failed"
        saved = {name: get_repository().get_revisions(task_id, name) for name in ("product", "insight")}
        engine.dispose()
        engine = build_engine(db)
        init_db(engine)
        set_repository(SqlRepository(engine=engine))
        monkeypatch.setattr(pipeline, "_save_stage_version", save)
        response = client.post(url + "/retry", json={})
        assert response.status_code == 200 and response.json()["from_stage"] == "listing"
        assert saved == {name: get_repository().get_revisions(task_id, name) for name in saved}
        trace = client.get(url + "/execution").json()
        assert trace["status"] == "done" and trace["calls"] == []
        assert [(r["section"], r["state"]) for r in trace["runs"]] == [
            ("product", "completed"), ("insight", "completed"), ("listing", "failed"),
            ("listing", "completed"), ("compliance", "completed"),
        ]
        assert trace["review"]["versions"] == dict.fromkeys(SOURCES, 1)
    finally:
        engine.dispose()
