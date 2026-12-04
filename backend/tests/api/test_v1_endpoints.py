"""M3a: /api/v1 八端点契约测试（demo 全流程 + 旧 /api 回归）。"""
from __future__ import annotations

from app.storage import memory as task_manager

RISKY = {"红", "黄"}


def _create_task(client, product: str = "316 不锈钢保温杯") -> str:
    """创建演示任务：TestClient 会同步跑完后台流水线，详情接口即可拿到 done。"""
    resp = client.post(
        "/api/v1/tasks",
        json={
            "product": product,
            "selling_points": "保温 12 小时、316 不锈钢内胆",
            "params": "500ml",
            "category": "家居生活",
            "platform": "Amazon",
            "market": "美国",
            "languages": ["English"],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["task"]["id"]


# ---------- POST /api/v1/tasks ----------

def test_v1_create_returns_running_task(client):
    resp = client.post("/api/v1/tasks", json={"product": "保温杯"})
    assert resp.status_code == 200
    task = resp.json()["task"]
    assert task["id"]
    assert task["status"] == "running"
    assert task["progress"] == 0


def test_v1_create_requires_product(client):
    resp = client.post("/api/v1/tasks", json={"product": "  "})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------- GET /api/v1/tasks ----------

def test_v1_list_tasks(client):
    tid = _create_task(client)
    resp = client.get("/api/v1/tasks?limit=5")
    assert resp.status_code == 200
    tasks = resp.json()["tasks"]
    assert any(item["id"] == tid for item in tasks)
    assert len(tasks) <= 5


# ---------- GET /api/v1/tasks/{id} + 合规落库 + export gate 全流程 ----------

def test_v1_detail_and_compliance_export_flow(client):
    tid = _create_task(client)
    # M28（C-TEST-ADAPT@1）：本用例断言含 quality 段的旧语义，种子显式降级 v1 并补 quality 段内容
    task_manager.update_task(tid, workflow_version=1)
    task_manager.append_result(tid, quality="质检正文")

    detail = client.get(f"/api/v1/tasks/{tid}")
    assert detail.status_code == 200
    task = detail.json()["task"]
    assert task["status"] == "done"
    for key in ("insight", "listing", "compliance", "quality"):
        assert task["sections"][key]

    rows = task["compliance_rows"]
    assert rows
    for row in rows:
        assert set(row) >= {
            "item", "risk_level", "basis", "action", "need_verify", "action_status", "row_key",
        }

    # 未处理完成前导出应被 gate 拦住
    blocked = client.post(f"/api/v1/tasks/{tid}/export", json={"format": "md"})
    assert blocked.status_code == 422
    err = blocked.json()["error"]
    assert err["code"] == "COMPLIANCE_PENDING"
    assert err["details"]["pending"] > 0

    # 逐条处理红黄风险，pending 单调递减
    pending = err["details"]["pending"]
    for row in rows:
        if row["risk_level"] in RISKY and row["action_status"] == "待处理":
            patched = client.patch(
                f"/api/v1/tasks/{tid}/compliance/{row['row_key']}",
                json={"status": "已确认"},
            )
            assert patched.status_code == 200
            body = patched.json()
            assert body["row"]["row_key"] == row["row_key"]
            assert body["row"]["action_status"] == "已确认"
            assert body["pending_count"] == pending - 1
            pending = body["pending_count"]
    assert pending == 0

    # 归零后导出成功（markdown / docx）
    exported = client.post(f"/api/v1/tasks/{tid}/export", json={"format": "md"})
    assert exported.status_code == 200
    assert "text/markdown" in exported.headers["content-type"]
    assert "出海罗盘" in exported.content.decode("utf-8")

    docx_resp = client.post(f"/api/v1/tasks/{tid}/export", json={"format": "docx"})
    assert docx_resp.status_code == 200
    assert "wordprocessingml" in docx_resp.headers["content-type"]


def test_v1_task_not_found(client):
    resp = client.get("/api/v1/tasks/no-such-task")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


# ---------- PATCH 合规校验 ----------

def test_v1_compliance_validation_and_missing_row(client):
    tid = _create_task(client)
    rows = client.get(f"/api/v1/tasks/{tid}").json()["task"]["compliance_rows"]

    bad = client.patch(
        f"/api/v1/tasks/{tid}/compliance/{rows[0]['row_key']}",
        json={"status": "乱写的状态"},
    )
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"

    missing = client.patch(
        f"/api/v1/tasks/{tid}/compliance/deadbeef", json={"status": "已整改"}
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    no_task = client.patch(
        "/api/v1/tasks/no-such-task/compliance/deadbeef", json={"status": "已整改"}
    )
    assert no_task.status_code == 404
    assert no_task.json()["error"]["code"] == "NOT_FOUND"


# ---------- POST retry ----------

def test_v1_retry(client):
    tid = _create_task(client)
    resp = client.post(f"/api/v1/tasks/{tid}/retry", json={"from_stage": "insight"})
    assert resp.status_code == 200
    assert resp.json()["task"]["id"] == tid
    assert client.get(f"/api/v1/tasks/{tid}").status_code == 200


# ---------- POST /api/v1/intent/parse ----------

def test_v1_intent_parse_demo(client):
    resp = client.post(
        "/api/v1/intent/parse", json={"text": "帮我把一款保温杯卖到美国亚马逊"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["product"] == "保温杯"
    assert body["demo"] is True


def test_v1_intent_empty_uses_error_model(client):
    resp = client.post("/api/v1/intent/parse", json={"text": ""})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------- POST /api/v1/images/analyze ----------

def test_v1_images_analyze_demo(client):
    files = {"file": ("x.png", b"\x89PNG\r\n\x1a\n", "image/png")}
    resp = client.post("/api/v1/images/analyze", files=files)
    assert resp.status_code == 200
    body = resp.json()
    assert body["demo"] is True
    assert body["product"]


def test_v1_images_reject_bad_type(client):
    files = {"file": ("x.txt", b"hello", "text/plain")}
    resp = client.post("/api/v1/images/analyze", files=files)
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


# ---------- 旧 /api/* 回归 ----------

def test_legacy_generate_and_task_shape(client):
    resp = client.post("/api/generate", json={"product": "保温杯"})
    assert resp.status_code == 200
    tid = resp.json()["task_id"]

    status = client.get(f"/api/task/{tid}")
    assert status.status_code == 200
    body = status.json()
    assert set(body) == {"status", "stage", "progress", "result", "error"}
    assert body["status"] == "done"
    assert body["result"]["insight"]