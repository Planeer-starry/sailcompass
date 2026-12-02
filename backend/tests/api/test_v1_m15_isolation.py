"""M15 第3轮：M12b 会话隔离测试。

覆盖：跨账号 404（列表/详情/导出/流式/段落/版本/追问/合规/成本/trace/图集）、
管理员看不到他人报告、访客隔离、失效会话 401 SESSION_EXPIRED、machine 兼容、
legacy 未启用账号时保持旧语义、新建任务写入 owner_id。
"""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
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


def _seed(owner_id: str, product: str = "隔离测试商品") -> str:
    repo = get_repository()
    task_id = repo.create_task(owner_id=owner_id)
    repo.update_task(task_id, info={"product": product})
    repo.update_task(task_id, status="done")
    return task_id


# ---------------------------------------------------------------------------
# 基础归属
# ---------------------------------------------------------------------------
def test_create_writes_owner_and_owner_can_read(env):
    alice = _user()
    with _client() as client:
        _login(client, "alice", "pw123")
        created = client.post("/api/v1/tasks", json={"product": "新品"}, headers={"Origin": ORIGIN})
        assert created.status_code == 200, created.text
        task_id = created.json()["task"]["id"]
        detail = client.get(f"/api/v1/tasks/{task_id}")
    assert get_repository().get_task(task_id)["owner_id"] == alice["id"]
    assert detail.status_code == 200


def test_other_user_detail_returns_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        resp = bob.get(f"/api/v1/tasks/{task_id}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_other_user_list_excludes_task(env):
    alice = _user()
    _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        listing = bob.get("/api/v1/tasks").json()["tasks"]
    assert listing == []


def test_admin_cannot_read_user_task(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as admin:
        _login(admin, "admin", "secret")
        resp = admin.get(f"/api/v1/tasks/{task_id}")
        listing = admin.get("/api/v1/tasks").json()["tasks"]
    assert resp.status_code == 404
    assert listing == []


def test_admin_reads_own_task_only(env):
    with _client() as admin:
        _login(admin, "admin", "secret")
        me = admin.get("/api/v1/auth/session").json()["user"]
        task_id = _seed(me["id"], "管理员任务")
        assert admin.get(f"/api/v1/tasks/{task_id}").status_code == 200
    with _client() as alice:
        _login(alice, "alice", "pw123") if _user("alice") else None
        assert alice.get(f"/api/v1/tasks/{task_id}").status_code == 404


def test_visitor_cannot_read_account_task(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as visitor:
        assert visitor.get(f"/api/v1/tasks/{task_id}").status_code == 404
        assert visitor.get("/api/v1/tasks").json()["tasks"] == []


def test_visitor_task_shared_among_visitors_only(env):
    with _client() as visitor:
        created = visitor.post("/api/v1/tasks", json={"product": "访客任务"})
        task_id = created.json()["task"]["id"]
        assert get_repository().get_task(task_id)["owner_id"] == "visitor"
        assert visitor.get(f"/api/v1/tasks/{task_id}").status_code == 200
    with _client() as alice:
        _login(alice, "alice", "pw123") if _user("alice") else None
        assert alice.get(f"/api/v1/tasks/{task_id}").status_code == 404


# ---------------------------------------------------------------------------
# 各业务接口隔离
# ---------------------------------------------------------------------------
def test_cross_account_export_returns_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        resp = bob.post(
            f"/api/v1/tasks/{task_id}/export", json={"format": "md"}, headers={"Origin": ORIGIN}
        )
    assert resp.status_code == 404


def test_cross_account_trace_and_usage_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        assert bob.get(f"/api/v1/tasks/{task_id}/trace").status_code == 404
        assert bob.get(f"/api/v1/tasks/{task_id}/usage").status_code == 404


def test_cross_account_stream_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        resp = bob.get(f"/api/v1/tasks/{task_id}/stream")
    assert resp.status_code == 404


def test_cross_account_sections_and_revisions_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        patch = bob.patch(
            f"/api/v1/tasks/{task_id}/sections/insight",
            json={"instruction": "改一下"},
            headers={"Origin": ORIGIN},
        )
        revisions = bob.get(f"/api/v1/tasks/{task_id}/sections/insight/revisions")
        legacy = bob.get(f"/api/revisions/{task_id}/insight")
    assert patch.status_code == 404
    assert revisions.status_code == 404
    assert legacy.status_code == 404


def test_cross_account_chat_and_compliance_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        chat = bob.post(
            f"/api/v1/tasks/{task_id}/chat",
            json={"section": "insight", "question": "这是什么"},
            headers={"Origin": ORIGIN},
        )
        recheck = bob.post(f"/api/v1/tasks/{task_id}/compliance/recheck", headers={"Origin": ORIGIN})
        patch = bob.patch(
            f"/api/v1/tasks/{task_id}/compliance/abc",
            json={"status": "已确认"},
            headers={"Origin": ORIGIN},
        )
    assert chat.status_code == 404
    assert recheck.status_code == 404
    assert patch.status_code == 404


def test_cross_account_legacy_routes_404(env):
    alice = _user()
    task_id = _seed(alice["id"])
    with _client() as bob:
        _login(bob, "bob", "pw456") if _user("bob", "pw456") else None
        export = bob.get(f"/api/export-docx/{task_id}")
        chat = bob.post(
            "/api/chat",
            json={"task_id": task_id, "tab": "insight", "question": "x"},
            headers={"Origin": ORIGIN},
        )
        revise = bob.post(
            "/api/revise",
            json={"task_id": task_id, "section": "insight", "instruction": "x"},
            headers={"Origin": ORIGIN},
        )
        status = bob.get(f"/api/task/{task_id}")
    assert export.status_code == 404
    assert chat.status_code == 404
    assert revise.status_code == 404
    assert status.status_code == 404


# ---------------------------------------------------------------------------
# 失效会话 / machine 兼容 / legacy
# ---------------------------------------------------------------------------
def test_stale_session_returns_401_session_expired(env):
    admin = auth.ensure_admin_seeded()
    token = "stale-token"
    get_repository().create_session(
        token_hash=auth.hash_token(token),
        user_id=admin["id"],
        created_at=time.time() - 100,
        expires_at=time.time() - 1,
    )
    cookie = {"Cookie": f"{auth.SESSION_COOKIE_NAME}={token}"}
    with _client() as client:
        listing = client.get("/api/v1/tasks", headers=cookie)
        detail = client.get("/api/v1/tasks/does-not-exist", headers=cookie)
    assert listing.status_code == 401
    assert listing.json()["error"]["code"] == "SESSION_EXPIRED"
    assert detail.status_code == 401


def test_machine_appkey_keeps_legacy_access(env):
    env.setenv("SECURITY_APP_KEY", "machine-key")
    alice = _user()
    task_id = _seed(alice["id"])
    headers = {"X-App-Key": "machine-key"}
    with _client() as machine:
        detail = machine.get(f"/api/v1/tasks/{task_id}", headers=headers)
        listed = machine.get("/api/v1/tasks", headers=headers).json()["tasks"]
    assert detail.status_code == 200
    assert task_id in {item["id"] for item in listed}


def test_legacy_without_auth_has_no_isolation(monkeypatch):
    monkeypatch.delenv("SAILCOMPASS_ADMIN_PASSWORD", raising=False)
    task_id = _seed("", "历史任务")
    with _client() as client:
        assert client.get(f"/api/v1/tasks/{task_id}").status_code == 200


# ---------------------------------------------------------------------------
# 图集隔离
# ---------------------------------------------------------------------------
def _generate_image(client: TestClient, origin: bool):
    headers = {"Origin": ORIGIN} if origin else {}
    return client.post(
        "/api/v1/images/generate",
        json={"product": "保温杯", "scene": "home", "image_kind": "scene", "count": 1},
        headers=headers,
    )


def test_images_isolated_between_users(env):
    with _login_user("alice", "pw123") as alice:
        generated = _generate_image(alice, origin=True)
        assert generated.status_code == 200, generated.text
        assert len(alice.get("/api/v1/images").json()["images"]) >= 1
    with _login_user("bob", "pw456") as bob:
        assert bob.get("/api/v1/images").json()["images"] == []
    with _client() as admin:
        _login(admin, "admin", "secret")
        assert admin.get("/api/v1/images").json()["images"] == []


def test_visitor_images_shared_and_hidden_from_user(env):
    with _client() as visitor:
        _generate_image(visitor, origin=False)
        shared = visitor.get("/api/v1/images").json()["images"]
    assert len(shared) >= 1
    with _login_user("alice", "pw123") as alice:
        alice_images = alice.get("/api/v1/images").json()["images"]
    assert alice_images == []