"""M4a: /api/v1 七端点 + needs_review 流转契约测试（全部走演示模式）。

M28（C-TEST-ADAPT@1）：本文件为 M4a 旧四段语义契约测试（needs_review 含 quality、
quality/recheck 可用），种子任务显式降级 v1 并补 quality 段内容，行为断言不放松。
"""
from __future__ import annotations

from app.storage import memory as task_manager
from app.storage.repository import MAX_REVISIONS, get_repository

TASK_JSON = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时、316 不锈钢内胆",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}


def _create_task(client, product: str = "316 不锈钢保温杯") -> str:
    """创建演示任务：TestClient 同步跑完流水线，详情接口即可拿到 done；
    创建后显式降级 v1 并补 quality 段（含当前版本 1），恢复 M4a 旧四段语义种子。"""
    resp = client.post("/api/v1/tasks", json=dict(TASK_JSON, product=product))
    assert resp.status_code == 200, resp.text
    task_id = resp.json()["task"]["id"]
    task_manager.update_task(task_id, workflow_version=1)
    task_manager.append_result(task_id, quality="质检正文")
    task_manager.set_current_version(task_id, "quality", 1)
    return task_id


def _detail(client, task_id: str) -> dict:
    resp = client.get(f"/api/v1/tasks/{task_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]


# ---------- PATCH /api/v1/tasks/{id}/sections/{section} ----------

def test_patch_instruction_marks_downstream(client):
    tid = _create_task(client)
    assert _detail(client, tid)["needs_review"] == []

    resp = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "更突出保温性能"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["section"] == "insight"
    assert body["revision"] == 2
    assert body["previous"] == 1
    assert body["demo"] is True
    assert "演示改写" in body["content"]
    assert body["quality"]
    assert "ok" not in body

    after = _detail(client, tid)
    assert after["sections"]["insight"] == body["content"]
    assert after["needs_review"] == ["listing", "compliance", "quality"]


def test_patch_content_direct_replace(client):
    tid = _create_task(client)
    resp = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"content": "# 手写洞察\n\n新的市场洞察内容"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["content"] == "# 手写洞察\n\n新的市场洞察内容"
    assert body["quality"]
    assert body["revision"] == 2


def test_patch_rejects_compliance_and_empty(client):
    tid = _create_task(client)
    bad = client.patch(f"/api/v1/tasks/{tid}/sections/compliance", json={"instruction": "改一下"})
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "合规表" in bad.json()["error"]["message"]

    empty = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "   "})
    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    missing = client.patch("/api/v1/tasks/no-such-task/sections/insight", json={"instruction": "改一下"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


def test_patch_revision_limit(client):
    tid = _create_task(client)
    for index in range(1, MAX_REVISIONS):
        resp = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": f"第 {index} 次改写"})
        assert resp.status_code == 200, resp.text

    limited = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "再来一次"})
    assert limited.status_code == 409
    assert limited.json()["error"]["code"] == "REVISION_LIMIT"


# ---------- revisions 列表 / 回退 / 删除 ----------

def test_revisions_restore_and_delete(client):
    tid = _create_task(client)
    original = _detail(client, tid)["sections"]["insight"]
    patched = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "第一版改写"})
    assert patched.status_code == 200, patched.text

    listed = client.get(f"/api/v1/tasks/{tid}/sections/insight/revisions")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["limit"] == MAX_REVISIONS
    assert body["current_version"] == 2
    assert body["current"] == patched.json()["content"]
    assert body["current_time"]
    assert [item["version"] for item in body["history"]] == [1, 2]
    assert body["history"][0]["content"] == original

    restored = client.post(f"/api/v1/tasks/{tid}/sections/insight/revisions/1/restore")
    assert restored.status_code == 200, restored.text
    assert restored.json() == {"section": "insight", "content": original}
    assert client.get(f"/api/v1/tasks/{tid}/sections/insight/revisions").json()["current_version"] == 3

    missing = client.post(f"/api/v1/tasks/{tid}/sections/insight/revisions/99/restore")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    deleted = client.request(
        "DELETE", f"/api/v1/tasks/{tid}/sections/insight/revisions", json={"versions": [1]},
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["removed"] == 1
    assert [item["version"] for item in deleted.json()["history"]] == [2]

    empty = client.request(
        "DELETE", f"/api/v1/tasks/{tid}/sections/insight/revisions", json={"versions": []},
    )
    assert empty.status_code == 400
    assert empty.json()["error"]["code"] == "VALIDATION_ERROR"

    missing_task = client.get("/api/v1/tasks/no-such-task/sections/insight/revisions")
    assert missing_task.status_code == 404
    assert missing_task.json()["error"]["code"] == "NOT_FOUND"


# ---------- POST /api/v1/tasks/{id}/quality/recheck ----------

def test_quality_recheck_clears_needs_review(client):
    tid = _create_task(client)
    client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "改一下"})
    assert "quality" in _detail(client, tid)["needs_review"]

    resp = client.post(f"/api/v1/tasks/{tid}/quality/recheck")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["quality"]
    assert body["revision"] >= 1
    assert body["demo"] is True
    assert "ok" not in body
    assert "quality" not in _detail(client, tid)["needs_review"]

    empty_id = get_repository().create_task()
    # M28：本断言测「前两段未生成」的 v1 语义 400；空任务默认 v2 会被 quality 段拒绝语义取代，故显式降级
    task_manager.update_task(empty_id, workflow_version=1)
    early = client.post(f"/api/v1/tasks/{empty_id}/quality/recheck")
    assert early.status_code == 400
    assert early.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------- POST /api/v1/tasks/{id}/chat ----------

def test_chat_demo_answer_persists(client):
    tid = _create_task(client)
    resp = client.post(f"/api/v1/tasks/{tid}/chat", json={"question": "这个标题还能更短吗？"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert body["answer"]

    history = get_repository().get_chat_history(tid, "insight")
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert history[0]["content"] == "这个标题还能更短吗？"
    assert history[1]["content"] == body["answer"]

    listing = client.post(f"/api/v1/tasks/{tid}/chat", json={"section": "listing", "question": "五点还能怎么改"})
    assert listing.status_code == 200, listing.text
    assert get_repository().get_chat_history(tid, "listing")

    unknown = client.post(f"/api/v1/tasks/{tid}/chat", json={"section": "translate", "question": "x"})
    assert unknown.status_code == 400
    assert unknown.json()["error"]["code"] == "VALIDATION_ERROR"

    blank = client.post(f"/api/v1/tasks/{tid}/chat", json={"question": "   "})
    assert blank.status_code == 400

    missing = client.post("/api/v1/tasks/no-such-task/chat", json={"question": "x"})
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"


# ---------- POST /api/v1/tasks/{id}/compliance/recheck ----------

def test_compliance_recheck_preserves_rows(client):
    tid = _create_task(client)
    client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "改一下"})
    assert "compliance" in _detail(client, tid)["needs_review"]

    target = _detail(client, tid)["compliance_rows"][0]["row_key"]
    marked = client.patch(f"/api/v1/tasks/{tid}/compliance/{target}", json={"status": "已确认"})
    assert marked.status_code == 200, marked.text

    resp = client.post(f"/api/v1/tasks/{tid}/compliance/recheck")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["preserved"] == [target]
    assert any(row["row_key"] == target and row["action_status"] == "已确认" for row in body["rows"])
    assert "compliance" not in _detail(client, tid)["needs_review"]

    empty_id = get_repository().create_task()
    early = client.post(f"/api/v1/tasks/{empty_id}/compliance/recheck")
    assert early.status_code == 400
    assert early.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------- v1 与旧 /api 形状差异 ----------

def test_v1_and_legacy_shapes(client):
    tid = _create_task(client)
    legacy = client.post("/api/revise", json={"task_id": tid, "section": "insight", "instruction": "旧接口改写"})
    assert legacy.status_code == 200, legacy.text
    assert legacy.json()["ok"] is True

    v1 = client.patch(f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "新接口改写"})
    assert v1.status_code == 200, v1.text
    assert "ok" not in v1.json()

    legacy_missing = client.post(
        "/api/revise", json={"task_id": "no-such-task", "section": "insight", "instruction": "x"},
    )
    assert legacy_missing.status_code == 404
    assert legacy_missing.json()["ok"] is False
    assert "error" in legacy_missing.json()

    v1_missing = client.patch("/api/v1/tasks/no-such-task/sections/insight", json={"instruction": "x"})
    assert v1_missing.status_code == 404
    assert v1_missing.json()["error"]["code"] == "NOT_FOUND"