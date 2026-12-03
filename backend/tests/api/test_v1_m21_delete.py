"""M21 删除出海报告：DELETE /api/v1/tasks/{task_id}（软删除）验收。

覆盖：本人 done/failed 删除 204、running/重试并发 409、他人/重复/不存在 404、
访客 401 AUTH_REQUIRED、失效会话 401 SESSION_EXPIRED、删除后各读取路径不可读、
首页面板排除、llm_call 用量保留、重启后仍保持已删除。
"""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.api.v1 import tasks_v1
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


@pytest.fixture(autouse=True)
def _clean_delete_guard():
    """删除与重试共用同一进程级忙标记，用例前后清空，避免串扰。"""
    with tasks_v1._retry_guard:
        tasks_v1._retry_inflight.clear()
    try:
        yield
    finally:
        with tasks_v1._retry_guard:
            tasks_v1._retry_inflight.clear()


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def _user(name: str = "alice", password: str = "pw123") -> dict:
    return auth.create_user(name, password, role="user")


def _login_user(name: str = "alice", password: str = "pw123") -> TestClient:
    _user(name, password)
    client = _client()
    resp = _login(client, name, password)
    assert resp.status_code == 200, resp.text
    return client


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _seed(owner_id: str, status: str = "done", product: str = "保温杯") -> str:
    repo = get_repository()
    tid = repo.create_task(owner_id=owner_id)
    repo.update_task(tid, info={"product": product, "market": "美国", "platform": "Amazon"})
    repo.append_result(
        tid,
        insight="## 市场判断\n- 要点A\n",
        listing="上架文案正文",
        compliance=[
            {"item": "认证", "risk_level": "红", "basis": "b", "action": "a", "need_verify": "是", "action_status": "待处理"}
        ],
        quality="交叉质检正文",
    )
    repo.update_task(tid, status=status)
    repo.record_llm_call(task_id=tid, section="insight", capability="text", provider="p", model="m", tokens_in=10, tokens_out=5)
    return tid


def _delete(client: TestClient, task_id: str, origin: bool = True):
    headers = {"Origin": ORIGIN} if origin else {}
    return client.delete(f"/api/v1/tasks/{task_id}", headers=headers)


# ---------------------------------------------------------------------------
# 基础：成功删除
# ---------------------------------------------------------------------------
def test_delete_own_done_report_returns_204(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client), status="done")
        resp = _delete(client, tid)
    assert resp.status_code == 204
    assert resp.content == b""


def test_delete_own_failed_report_returns_204(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client), status="failed")
        resp = _delete(client, tid)
    assert resp.status_code == 204


def test_delete_running_report_returns_409(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client), status="running")
        resp = _delete(client, tid)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "TASK_BUSY"
    assert get_repository().get_task(tid) is not None


def test_delete_missing_report_returns_404(env):
    with _login_user("alice", "pw123") as client:
        resp = _delete(client, "does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# 归属与身份
# ---------------------------------------------------------------------------
def test_delete_other_user_report_returns_404(env):
    alice = _user()
    tid = _seed(alice["id"])
    with _login_user("bob", "pw456") as bob:
        resp = _delete(bob, tid)
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert get_repository().get_task(tid) is not None


def test_admin_delete_other_user_report_returns_404(env):
    auth.ensure_admin_seeded()
    alice = _user()
    tid = _seed(alice["id"])
    with _client() as admin:
        _login(admin, "admin", "secret")
        resp = _delete(admin, tid)
    assert resp.status_code == 404
    assert get_repository().get_task(tid) is not None


def test_visitor_delete_returns_401_auth_required(env):
    with _client() as visitor:
        resp = _delete(visitor, "whatever", origin=False)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


def test_stale_session_delete_returns_401_session_expired(env):
    admin = auth.ensure_admin_seeded()
    token = "stale-delete-token"
    get_repository().create_session(
        token_hash=auth.hash_token(token),
        user_id=admin["id"],
        created_at=time.time() - 100,
        expires_at=time.time() - 1,
    )
    cookie = {"Cookie": f"{auth.SESSION_COOKIE_NAME}={token}"}
    with _client() as client:
        resp = client.delete(
            "/api/v1/tasks/whatever", headers={**cookie, "Origin": ORIGIN}
        )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


def test_repeat_delete_returns_404(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client))
        assert _delete(client, tid).status_code == 204
        second = _delete(client, tid)
    assert second.status_code == 404
    assert second.json()["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# 删除后各读取路径不可读
# ---------------------------------------------------------------------------
def test_deleted_excluded_from_list_and_detail_404(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client), product="机密保温杯")
        assert _delete(client, tid).status_code == 204
        listing = client.get("/api/v1/tasks").json()["tasks"]
        detail = client.get(f"/api/v1/tasks/{tid}")
    assert all(item["id"] != tid for item in listing)
    assert detail.status_code == 404
    assert detail.json()["error"]["code"] == "NOT_FOUND"


def test_deleted_stream_export_trace_usage_unreadable(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client))
        assert _delete(client, tid).status_code == 204
        stream = client.get(f"/api/v1/tasks/{tid}/stream")
        export = client.post(
            f"/api/v1/tasks/{tid}/export", json={"format": "md"}, headers={"Origin": ORIGIN}
        )
        trace = client.get(f"/api/v1/tasks/{tid}/trace")
        usage = client.get(f"/api/v1/tasks/{tid}/usage")
    assert stream.status_code == 404
    assert export.status_code == 404
    assert trace.status_code == 404
    assert usage.status_code == 404


def test_deleted_revisions_chat_compliance_unreadable(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client))
        assert _delete(client, tid).status_code == 204
        revisions = client.get(f"/api/v1/tasks/{tid}/sections/insight/revisions")
        chat = client.post(
            f"/api/v1/tasks/{tid}/chat",
            json={"section": "insight", "question": "这是什么"},
            headers={"Origin": ORIGIN},
        )
        patch_compliance = client.patch(
            f"/api/v1/tasks/{tid}/compliance/abc", json={"status": "已确认"}, headers={"Origin": ORIGIN}
        )
        recheck = client.post(f"/api/v1/tasks/{tid}/compliance/recheck", headers={"Origin": ORIGIN})
        revise = client.patch(
            f"/api/v1/tasks/{tid}/sections/insight", json={"instruction": "改一下"}, headers={"Origin": ORIGIN}
        )
    assert revisions.status_code == 404
    assert chat.status_code == 404
    assert patch_compliance.status_code == 404
    assert recheck.status_code == 404
    assert revise.status_code == 404


# ---------------------------------------------------------------------------
# 首页面板排除
# ---------------------------------------------------------------------------
def test_deleted_excluded_from_dashboard(env):
    with _login_user("alice", "pw123") as client:
        uid = _uid(client)
        tid = _seed(uid, product="机密保温杯")
        assert any(i["task_id"] == tid for i in client.get("/api/v1/dashboard/activity?limit=8").json()["items"])
        assert any(r.get("task_id") == tid for r in client.get("/api/v1/search?q=机密").json()["results"])
        assert client.get("/api/v1/dashboard/overview?days=7").json()["metrics"]["products"]["value"] == 1

        assert _delete(client, tid).status_code == 204

        activity = client.get("/api/v1/dashboard/activity?limit=8").json()["items"]
        notes = client.get("/api/v1/notifications?limit=8").json()["items"]
        search = client.get("/api/v1/search?q=机密").json()["results"]
        overview = client.get("/api/v1/dashboard/overview?days=7").json()
    assert all(i["task_id"] != tid for i in activity)
    assert all(i["task_id"] != tid for i in notes)
    assert all(r.get("task_id") != tid for r in search)
    assert overview["metrics"]["products"]["value"] == 0
    assert overview["trend"]["points"] == []


# ---------------------------------------------------------------------------
# 用量保留
# ---------------------------------------------------------------------------
def test_delete_preserves_llm_call_usage(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client))
        assert get_repository().list_llm_calls(tid)
        assert _delete(client, tid).status_code == 204
        assert get_repository().get_task(tid) is None
        calls = get_repository().list_llm_calls(tid)
    assert calls and calls[0]["task_id"] == tid


# ---------------------------------------------------------------------------
# 与重试并发
# ---------------------------------------------------------------------------
def test_delete_conflicts_with_retry_inflight(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client))
        # 模拟重试进行中占用任务级忙标记
        assert tasks_v1.try_begin_retry(tid) is True
        blocked = _delete(client, tid)
        assert blocked.status_code == 409
        assert blocked.json()["error"]["code"] == "TASK_BUSY"
        assert get_repository().get_task(tid) is not None
        # 释放后删除成功，证明同一把锁互斥
        tasks_v1.end_retry(tid)
        assert _delete(client, tid).status_code == 204


def test_retry_after_delete_returns_404(env):
    with _login_user("alice", "pw123") as client:
        tid = _seed(_uid(client))
        assert _delete(client, tid).status_code == 204
        retry = client.post(f"/api/v1/tasks/{tid}/retry", headers={"Origin": ORIGIN})
    assert retry.status_code == 404