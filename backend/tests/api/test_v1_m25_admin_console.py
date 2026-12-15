"""M25 管理后台（/api/v1/admin/*）测试。

覆盖：权限四态与机器身份不越权、overview 四指标口径、users 列表排序/搜索/分页/游标绑定、
PATCH 停用与启用（版本递增、会话撤销、登录拒绝、重登有效、数据保留）、memberships
左连接与 grant/extend/revoke 状态机（extend 从原到期追加、停用账号拒绝 grant/extend、
乐观锁防重放）、models 只读不探活、audit 白名单与 rejected 事件、审计失败业务回滚、
X-Request-ID 校验、缓存头、合规规则写路由权限收紧与审计。
"""
import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.api.v1 import admin_v1
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
H = {"Origin": ORIGIN}
UTC = timezone(timedelta(hours=0))


@pytest.fixture
def env(monkeypatch):
    """启用账号系统并清空机器 App-Key / 限流 / 只读开关。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "admin-pass-123")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    monkeypatch.delenv("COMPLIANCE_RULES_READONLY", raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client, username, password):
    return client.post("/api/v1/auth/session", json={"username": username, "password": password}, headers=H)


def _admin_client() -> TestClient:
    client = _client()
    resp = _login(client, "admin", "admin-pass-123")
    assert resp.status_code == 200, resp.text
    return client


def _user_client(username="alice", password="pw123456") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    resp = _login(client, username, password)
    assert resp.status_code == 200, resp.text
    return client


def _uid(client) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _create_users(repo, count, prefix="user"):
    ids = []
    for index in range(count):
        ids.append(repo.create_user(f"{prefix}{index:02d}", "h", role="user")["id"])
    return ids


# ---------------------------------------------------------------------------
# 权限
# ---------------------------------------------------------------------------
def test_visitor_returns_401_auth_required(env):
    with _client() as client:
        for path in ("/api/v1/admin/overview", "/api/v1/admin/users", "/api/v1/admin/memberships",
                     "/api/v1/admin/models", "/api/v1/admin/audit", "/api/v1/admin/usage"):
            resp = client.get(path)
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


def test_stale_cookie_returns_401_session_expired(env):
    with _client() as client:
        resp = client.get("/api/v1/admin/overview", headers={"Cookie": "sailcompass_session=deadbeef" * 4})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


def test_user_role_returns_403(env):
    with _user_client() as client:
        assert client.get("/api/v1/admin/overview").status_code == 403
        assert client.get("/api/v1/admin/users").status_code == 403
        assert client.get("/api/v1/admin/memberships").status_code == 403
        assert client.get("/api/v1/admin/audit").status_code == 403
        resp = client.get("/api/v1/admin/overview")
        assert resp.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize("path", ["task-activity", "plans", "usage-breakdown", "account-directory", "audit-records"])
def test_console_additions_require_active_admin_and_disable_cache(env, path):
    url = f"/api/v1/admin/{path}"
    with _client() as visitor, _user_client() as user, _admin_client() as admin:
        assert visitor.get(url).status_code == 401
        assert user.get(url).status_code == 403
        response = admin.get(url)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "private, no-store"


def test_task_activity_excludes_demos_and_buckets_by_beijing_date(env):
    repo = get_repository()
    beijing = timezone(timedelta(hours=8))
    midnight = datetime.now(beijing).replace(hour=0, minute=0, second=0, microsecond=0)
    repo._tasks.update({
        "today": {"demo": False, "created": midnight.timestamp()},
        "yesterday": {"demo": False, "created": midnight.timestamp() - 1},
        "sample": {"demo": True, "created": midnight.timestamp()},
        "older": {"demo": False, "created": (midnight - timedelta(days=15)).timestamp()},
    })
    with _admin_client() as admin:
        for days, total in ((7, 2), (30, 3), (90, 3)):
            points = admin.get(f"/api/v1/admin/task-activity?days={days}").json()["points"]
            assert len(points) == days
            assert sum(item["count"] for item in points) == total
            assert points[-1] == {"date": midnight.date().isoformat(), "count": 1}
            assert points[-2]["count"] == 1
        assert admin.get("/api/v1/admin/task-activity?days=8").status_code == 400


def test_admin_catalog_uses_existing_published_plans(env):
    with _admin_client() as admin:
        plans = admin.get("/api/v1/admin/plans").json()["plans"]
    # M51：新增团队版套餐（基础版 / 专业版 / 团队版）
    assert {plan["id"] for plan in plans} == {"basic", "pro", "team"}
    assert all(set(plan) == {"id", "name", "description", "price_label", "features"} for plan in plans)


def test_account_directory_filters_and_binds_cursor(env):
    repo = get_repository()
    [first, _] = _create_users(repo, 2)
    with _admin_client() as admin:
        url = "/api/v1/admin/account-directory"
        listed = admin.get(url, params={"plan": "basic", "limit": 1}).json()
        assert listed["items"][0]["plan"] == "basic"
        assert admin.get(url, params={"plan": "pro", "cursor": listed["next_cursor"]}).status_code == 400
        repo._users[first]["status"] = "disabled"
        selected = admin.get(url, params={"status": "disabled", "plan": "basic"}).json()["items"]
        assert [item["id"] for item in selected] == [first]
        assert "password_hash" not in selected[0]


def test_audit_filters_before_pagination_with_beijing_date(env):
    repo = get_repository()
    for index, occurred_at in enumerate(("2026-12-01T16:00:00Z", "2026-12-02T03:00:00Z", "2026-12-02T16:00:00Z")):
        repo.admin_write_audit_event({
            "id": str(index), "occurred_at": occurred_at, "actor_username": "operator",
            "action": "user.disable", "target_id": str(index), "outcome": "success", "request_id": str(index),
            "reason": "protected",
        })
    filters = {"actor": "Operator", "action": "user.disable", "from": "2026-12-02", "to": "2026-12-02", "limit": 1}
    with _admin_client() as admin:
        url = "/api/v1/admin/audit-records"
        page = admin.get(url, params=filters).json()
        assert [item["target_id"] for item in page["items"]] == ["1"]
        assert "reason" not in page["items"][0]
        second = admin.get(url, params={**filters, "cursor": page["next_cursor"]}).json()
        assert [item["target_id"] for item in second["items"]] == ["0"]
        assert second["next_cursor"] is None
        assert admin.get(url, params={**filters, "actor": "someone", "cursor": page["next_cursor"]}).status_code == 400


def test_usage_breakdown_filters_real_calls_without_exposing_raw_trace(env):
    repo = get_repository()
    repo.record_llm_call(model="text-model", provider="provider", section="market", tokens_in=5, tokens_out=4,
                         usage_details={"currency": "USD", "amount_micros": 110000})
    repo.record_llm_call(model="image-model", provider="provider", section="images", capability="image",
                         usage_details={"currency": "CNY", "amount_micros": 220000})
    with _admin_client() as admin:
        url = "/api/v1/admin/usage-breakdown"
        aggregate = admin.get(url).json()
        assert aggregate["totals"]["calls"] == 2
        assert {row["key"] for row in aggregate["by_model"]} == {"text-model", "image-model"}
        filtered = admin.get(url, params={"model": "text-model", "tool": "market"}).json()
        assert filtered["totals"]["costs"] == [{"currency": "USD", "amount_micros": 110000}]
        assert filtered["by_tool"][0]["key"] == "market"
        assert admin.get(url, params={"model": "text-model", "tool": "images"}).json()["demo"]
        assert "by_model" not in admin.get("/api/v1/admin/usage").json()


def test_machine_app_key_returns_403(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "admin-pass-123")
    monkeypatch.setenv("SECURITY_APP_KEY", "machine-key")
    with _client() as client:
        resp = client.get("/api/v1/admin/overview", headers={"X-App-Key": "machine-key"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_admin_response_headers(env):
    with _admin_client() as client:
        resp = client.get("/api/v1/admin/overview")
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "private, no-store"
    assert re.fullmatch(r"[A-Za-z0-9._-]{1,128}", resp.headers.get("x-request-id", ""))
    # 无效 X-Request-ID → 服务端生成新值；合法值原样回传
    resp = client.get("/api/v1/admin/overview", headers={"X-Request-ID": "bad id!"})
    assert re.fullmatch(r"[a-f0-9]{32}", resp.headers.get("x-request-id", ""))
    resp = client.get("/api/v1/admin/overview", headers={"X-Request-ID": "req-abc-123"})
    assert resp.headers.get("x-request-id") == "req-abc-123"


# ---------------------------------------------------------------------------
# overview
# ---------------------------------------------------------------------------
def test_overview_metrics(env):
    repo = get_repository()
    # admin 由 ensure_admin_seeded 创建：计入 accounts、不计 active_pro（平台权限）
    alice = repo.create_user("alice", "h", role="user")["id"]
    bob = repo.create_user("bob", "h", role="user")["id"]
    repo.create_user("carol", "h", role="user")
    # bob：先在启用中开通权益，再停用（停用账号 grant 会被拒绝）
    repo.admin_membership_action(bob, "grant", 30, 0, {"id": "a", "username": "admin"}, "r3", "停用前开通", _now())
    repo.admin_membership_action(alice, "grant", 30, 0, {"id": "a", "username": "admin"}, "r2", "测试开通", _now())
    repo.admin_update_user_status(bob, "disabled", 1, {"id": "a", "username": "admin"}, "r1", "测试停用", _now())
    # 任务：1 done（24h 内）、1 failed（24h 内）、1 demo failed、1 超窗 failed、1 软删除 failed
    for tid, status, demo, created, deleted in (
        ("t1", "done", False, _now() - 3600, 0),
        ("t2", "failed", False, _now() - 7200, 0),
        ("t3", "failed", True, _now() - 3600, 0),
        ("t4", "failed", False, _now() - 90000, 0),
        ("t5", "failed", False, _now() - 500, 1.0),
    ):

        repo._tasks[tid] = {"status": status, "demo": demo, "created": created,
                            "deleted_at": deleted, "owner_id": "", "result": {}}
    with _admin_client() as client:
        body = client.get("/api/v1/admin/overview").json()
    assert body["accounts"] == 4  # 含 admin 与 disabled
    assert body["active_pro"] == 1  # 仅 alice（bob 停用、carol 无权益、admin 不计）
    assert body["tasks_24h"] == 3  # t1/t2/t5（demo 排除、软删除计入、超窗排除）
    assert body["failed_tasks_24h"] == 2  # t2/t5
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", body["updated_at"])
    assert all(isinstance(body[k], int) and body[k] >= 0 for k in ("accounts", "active_pro", "tasks_24h", "failed_tasks_24h"))


def _now() -> float:
    import time
    return time.time()


# ---------------------------------------------------------------------------
# users 列表
# ---------------------------------------------------------------------------
def test_users_list_sorted_and_filtered(env):
    repo = get_repository()
    _create_users(repo, 3)
    with _admin_client() as client:
        body = client.get("/api/v1/admin/users").json()
    assert body["next_cursor"] is None
    items = body["items"]
    assert len(items) == 4  # seeded admin（登录时创建，晚于测试内数据）+ 3 个普通账号
    assert {item["username"] for item in items} >= {"admin", "user00", "user01", "user02"}
    assert any(item["role"] == "admin" for item in items)
    # 稳定排序断言：created_at 降序（同秒内顺序由仓储的 float 时间戳决定，响应不观测）
    created_desc = [item["created_at"] for item in items]
    assert created_desc == sorted(created_desc, reverse=True)
    assert all(set(item) == {"id", "username", "role", "status", "created_at", "version"} for item in items)
    assert all(item["status"] == "active" and item["version"] == 1 for item in items)
    # q 大小写不敏感 + id 精确
    assert client.get("/api/v1/admin/users?q=USER01").json()["items"][0]["username"] == "user01"
    target = items[-1]["id"]
    assert [i["id"] for i in client.get(f"/api/v1/admin/users?q={target}").json()["items"]] == [target]
    assert client.get("/api/v1/admin/users?q=不存在的名字").json()["items"] == []


def test_users_pagination_cursor_bound_to_filter(env):
    repo = get_repository()
    _create_users(repo, 5)
    with _admin_client() as client:
        page1 = client.get("/api/v1/admin/users?limit=2").json()
        assert len(page1["items"]) == 2 and page1["next_cursor"]
        page2 = client.get(f"/api/v1/admin/users?limit=2&cursor={page1['next_cursor']}").json()
        ids2 = {item["id"] for item in page2["items"]}
        assert ids2.isdisjoint({item["id"] for item in page1["items"]})
        # 游标绑定筛选条件：换 q 后使用原游标 → 参数错误
        resp = client.get(f"/api/v1/admin/users?q=user01&cursor={page1['next_cursor']}")
        assert resp.status_code == 400 and resp.json()["error"]["details"]["field"] == "cursor"
        # 非法游标 → 参数错误
        assert client.get("/api/v1/admin/users?cursor=!!!bad").status_code == 400
        # limit 范围校验
        assert client.get("/api/v1/admin/users?limit=0").status_code == 400
        assert client.get("/api/v1/admin/users?limit=51").status_code == 400


# ---------------------------------------------------------------------------
# PATCH 停用 / 启用
# ---------------------------------------------------------------------------
def test_disable_user_revokes_sessions_and_audits(env):
    repo = get_repository()
    victim = repo.create_user("alice", "h", role="user")["id"]
    token = "victim-token"
    repo.create_session(token, victim, 0.0, 9999999999.0)
    admin = _admin_client()
    resp = admin.patch(f"/api/v1/admin/users/{victim}",
                       json={"status": "disabled", "reason": "账号持有人申请暂停使用", "expected_version": 1}, headers=H)
    assert resp.status_code == 200
    user = resp.json()["user"]
    assert user["status"] == "disabled" and user["version"] == 2 and user["username"] == "alice"
    assert repo.get_session_by_token_hash(token) is None  # 会话同流程撤销
    events = admin.get("/api/v1/admin/audit?q=" + victim).json()["items"]
    assert events and events[0]["action"] == "user.disable" and events[0]["outcome"] == "success"
    assert events[0]["actor"] == "admin"


def test_disabled_user_cannot_login_or_reuse_session(env):
    repo = get_repository()
    victim = repo.create_user("alice", auth.hash_password("pw123456"), role="user")["id"]
    victim_client = _client()
    assert _login(victim_client, "alice", "pw123456").status_code == 200
    assert _uid(victim_client) == victim
    admin = _admin_client()
    assert admin.patch(f"/api/v1/admin/users/{victim}",
                       json={"status": "disabled", "reason": "测试停用流程", "expected_version": 1},
                       headers=H).status_code == 200
    # 现有会话失效 → SESSION_EXPIRED；重新登录拒绝（与凭据错误同响应）
    assert victim_client.get("/api/v1/admin/overview").status_code == 401
    assert victim_client.get("/api/v1/tasks").status_code == 401
    resp = _login(victim_client, "alice", "pw123456")
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "INVALID_CREDENTIALS"
    # 启用后重新登录有效，业务数据保留
    assert admin.patch(f"/api/v1/admin/users/{victim}",
                       json={"status": "active", "reason": "恢复使用账号", "expected_version": 2},
                       headers=H).status_code == 200
    fresh = _client()
    assert _login(fresh, "alice", "pw123456").status_code == 200
    assert repo.get_user_by_id(victim)["username"] == "alice"  # 数据保留


def test_patch_rejects_admin_and_version_conflict(env):
    repo = get_repository()
    admin = _admin_client()
    admin_id = _uid(admin)
    other = repo.create_user("bob", "h", role="user")["id"]
    # 拒绝修改管理员（含本人）
    resp = admin.patch(f"/api/v1/admin/users/{admin_id}",
                       json={"status": "disabled", "reason": "尝试停用管理员", "expected_version": 1}, headers=H)
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "FORBIDDEN"
    # 版本冲突
    resp = admin.patch(f"/api/v1/admin/users/{other}",
                       json={"status": "disabled", "reason": "旧版本提交", "expected_version": 99}, headers=H)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "VERSION_CONFLICT"
    # 404
    assert admin.patch("/api/v1/admin/users/no-such-user",
                       json={"status": "disabled", "reason": "不存在的账号", "expected_version": 1},
                       headers=H).status_code == 404


def test_patch_validation(env):
    admin = _admin_client()
    repo = get_repository()
    target = repo.create_user("alice", "h", role="user")["id"]
    # reason 长度（<5 / >300）
    assert admin.patch(f"/api/v1/admin/users/{target}", json={"status": "disabled", "reason": "abc", "expected_version": 1}, headers=H).status_code == 400
    assert admin.patch(f"/api/v1/admin/users/{target}", json={"status": "disabled", "reason": "字" * 301, "expected_version": 1}, headers=H).status_code == 400
    # status 枚举
    resp = admin.patch(f"/api/v1/admin/users/{target}", json={"status": "banned", "reason": "测试枚举校验", "expected_version": 1}, headers=H)
    assert resp.status_code == 400 and resp.json()["error"]["details"]["field"] == "status"
    # expected_version 负数
    assert admin.patch(f"/api/v1/admin/users/{target}", json={"status": "disabled", "reason": "测试版本校验", "expected_version": -1}, headers=H).status_code == 400


# ---------------------------------------------------------------------------
# memberships
# ---------------------------------------------------------------------------
def test_memberships_list_left_join_and_search(env):
    repo = get_repository()

    alice = repo.create_user("alice", "h", role="user")["id"]
    bob = repo.create_user("bob", "h", role="user")["id"]
    repo.admin_membership_action(bob, "grant", 30, 0, {"id": "a", "username": "admin"}, "r1", "测试开通", _now())
    with _admin_client() as client:
        items = client.get("/api/v1/admin/memberships").json()["items"]
    assert len(items) == 2  # admin 不出现
    alice_row = next(row for row in items if row["username"] == "alice")
    bob_row = next(row for row in items if row["username"] == "bob")
    assert alice_row == {"user_id": alice, "username": "alice", "account_status": "active",
                         "status": "none", "plan": "", "expires_at": None, "version": 0}
    assert bob_row["status"] == "active" and bob_row["version"] == 1 and bob_row["expires_at"]
    assert bob_row["plan"] == "pro"  # M51：会员列表带套餐（默认开通为专业版）
    # 搜索
    assert client.get("/api/v1/admin/memberships?q=BOB").json()["items"][0]["user_id"] == bob
    assert client.get(f"/api/v1/admin/memberships?q={alice}").json()["items"][0]["user_id"] == alice


def test_membership_grant_extend_revoke_state_machine(env):
    repo = get_repository()
    admin = _admin_client()
    uid = repo.create_user("alice", "h", role="user")["id"]
    # 仅固定本路由的业务时钟，避免请求前后跨秒；不修改全局时间、认证或会话时钟。
    base = datetime(2026, 12, 1, tzinfo=UTC).timestamp()
    now = base
    env.setattr(admin_v1, "time", SimpleNamespace(time=lambda: now))
    # grant 30 天
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "grant", "duration_days": 30, "reason": "答辩", "expected_version": 0}, headers=H)
    assert resp.status_code == 200
    m = resp.json()["membership"]
    assert m["status"] == "active" and m["version"] == 1
    assert m["expires_at"] == admin_console_utc(base + 30 * 86400)
    # 一天后续期：仍应从原到期日追加 90 天，而不是从此次请求开始算。
    now += 86400
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "extend", "duration_days": 90, "reason": "续期一个季度", "expected_version": 1}, headers=H)
    m = resp.json()["membership"]
    assert m["version"] == 2 and m["expires_at"] == admin_console_utc(base + 30 * 86400 + 90 * 86400)
    # revoke：立即撤销并保留到期时间
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "revoke", "reason": "合作方违规使用", "expected_version": 2}, headers=H)
    m = resp.json()["membership"]
    assert m["status"] == "revoked" and m["version"] == 3
    assert m["expires_at"] == admin_console_utc(base + 30 * 86400 + 90 * 86400)
    # revoked 后可重新 grant
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "grant", "duration_days": 90, "reason": "重新开通权益", "expected_version": 3}, headers=H)
    assert resp.status_code == 200 and resp.json()["membership"]["status"] == "active"
    # active 时再 grant → 409（重放不能叠加期限）
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "grant", "duration_days": 30, "reason": "重复开通测试", "expected_version": 4}, headers=H)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "STATE_CONFLICT"
    # 旧版本重放 → 409 VERSION_CONFLICT（不重复加时）
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "extend", "duration_days": 90, "reason": "旧版本重放", "expected_version": 1}, headers=H)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "VERSION_CONFLICT"
    audit_actions = [e["action"] for e in admin.get("/api/v1/admin/audit").json()["items"] if e["outcome"] == "success"]
    assert audit_actions.count("membership.grant") == 2 and audit_actions.count("membership.extend") == 1
    rejected = [e["action"] for e in admin.get("/api/v1/admin/audit").json()["items"] if e["outcome"] == "rejected"]
    assert "membership.grant" in rejected and "membership.extend" in rejected



def admin_console_utc(ts: float) -> str:
    from app.domain.admin_audit import utc_iso
    return utc_iso(ts)


def test_membership_actions_validation(env):
    repo = get_repository()
    admin = _admin_client()
    uid = repo.create_user("alice", "h", role="user")["id"]
    headers = H
    # duration_days 枚举
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "grant", "duration_days": 60, "reason": "测试天数校验", "expected_version": 0}, headers=headers)
    assert resp.status_code == 400 and resp.json()["error"]["details"]["field"] == "duration_days"
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "grant", "duration_days": 30, "reason": "答", "expected_version": 0}, headers=headers)
    assert resp.status_code == 400 and resp.json()["error"]["details"]["field"] == "reason"
    # action 枚举
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "pause", "reason": "测试动作校验", "expected_version": 0}, headers=headers)
    assert resp.status_code == 400
    # none 状态不能 extend/revoke（状态冲突优先于 duration 校验）
    assert admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "extend", "duration_days": 30, "reason": "未开通续期", "expected_version": 0}, headers=headers).status_code == 409
    assert admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "revoke", "reason": "未开通撤销", "expected_version": 0}, headers=headers).status_code == 409
    # active 权益下 revoke 携带 duration_days → 400
    repo.admin_membership_action(uid, "grant", 30, 0, {"id": "a", "username": "admin"}, "r-pre", "预置权益", _now())
    resp = admin.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "revoke", "duration_days": 30, "reason": "撤销不该带天数", "expected_version": 1}, headers=headers)
    assert resp.status_code == 400 and resp.json()["error"]["details"]["field"] == "duration_days"


def test_membership_rejected_for_disabled_admin_target(env):
    repo = get_repository()
    admin = _admin_client()
    admin_id = _uid(admin)
    alice = repo.create_user("alice", "h", role="user")["id"]
    # admin 目标 → 403
    resp = admin.post(f"/api/v1/admin/memberships/{admin_id}/actions",
                      json={"action": "grant", "duration_days": 30, "reason": "管理员不参与权益", "expected_version": 0}, headers=H)
    assert resp.status_code == 403
    # 停用账号 grant/extend 拒绝（STATE_CONFLICT），revoke 允许
    repo.admin_membership_action(alice, "grant", 30, 0, {"id": "a", "username": "admin"}, "r1", "测试开通", _now())
    admin.patch(f"/api/v1/admin/users/{alice}", json={"status": "disabled", "reason": "测试停用账号", "expected_version": 1}, headers=H)
    resp = admin.post(f"/api/v1/admin/memberships/{alice}/actions",
                      json={"action": "grant", "duration_days": 90, "reason": "停用后开通", "expected_version": 1}, headers=H)
    assert resp.status_code == 409 and resp.json()["error"]["code"] == "STATE_CONFLICT"
    resp = admin.post(f"/api/v1/admin/memberships/{alice}/actions",
                      json={"action": "extend", "duration_days": 90, "reason": "停用后续期", "expected_version": 1}, headers=H)
    assert resp.status_code == 409
    resp = admin.post(f"/api/v1/admin/memberships/{alice}/actions",
                      json={"action": "revoke", "reason": "停用账号撤销权益", "expected_version": 1}, headers=H)
    assert resp.status_code == 200 and resp.json()["membership"]["status"] == "revoked"


# ---------------------------------------------------------------------------
# models 只读
# ---------------------------------------------------------------------------
def test_models_readonly_no_provider_probe(env, monkeypatch):
    from app.agents import llm_config
    import app.domain.admin_console as console

    def explode(*args, **kwargs):
        raise AssertionError("models 接口不得调用供应商探活")

    monkeypatch.setattr(llm_config, "test_llm_config", explode)
    monkeypatch.setenv("API_BASE_URL", "https://llm.example.com/v1")
    monkeypatch.setenv("API_KEY", "sk-secret-value")
    monkeypatch.setenv("MODEL", "demo-text-model")
    with _admin_client() as client:
        resp = client.get("/api/v1/admin/models")
    body = resp.json()
    assert resp.status_code == 200 and body["next_cursor"] is None
    text_items = [item for item in body["items"] if item["capability"] == "text"]
    assert text_items == [{"id": "platform:text:demo-text-model", "label": "demo-text-model",
                           "provider_label": "已配置服务商", "capability": "text", "status": "available"}]
    text_blob = repr(body)
    assert "sk-secret-value" not in text_blob and "llm.example.com" not in text_blob


def test_models_unconfigured_returns_empty(env, monkeypatch):
    for key in ("API_BASE_URL", "API_KEY", "MODEL", "VISION_BASE_URL", "VISION_API_KEY",
                "VISION_MODEL", "IMAGE_BASE_URL", "IMAGE_API_KEY", "IMAGE_MODEL"):
        monkeypatch.delenv(key, raising=False)
    with _admin_client() as client:
        body = client.get("/api/v1/admin/models").json()
    assert body == {"items": [], "next_cursor": None}


# ---------------------------------------------------------------------------
# audit
# ---------------------------------------------------------------------------
def test_audit_query_matches_actor_action_and_target(env):
    repo = get_repository()
    admin = _admin_client()
    uid = repo.create_user("alice", "h", role="user")["id"]
    admin.patch(f"/api/v1/admin/users/{uid}", json={"status": "disabled", "reason": "审计查询样本", "expected_version": 1}, headers=H)
    admin.post(f"/api/v1/admin/memberships/{uid}/actions",
               json={"action": "grant", "duration_days": 30, "reason": "审计查询开通", "expected_version": 0}, headers=H)
    # actor / action 代码 / action 中文名 / target_id 四种命中
    assert len(admin.get("/api/v1/admin/audit?q=admin").json()["items"]) == 2
    assert len(admin.get("/api/v1/admin/audit?q=user.disable").json()["items"]) == 1
    assert len(admin.get("/api/v1/admin/audit?q=停用").json()["items"]) == 1
    # target_id 命中：停用与开通的 target 都是同一账号
    assert sorted(e["action"] for e in admin.get(f"/api/v1/admin/audit?q={uid}").json()["items"]) == ["membership.grant", "user.disable"]
    # 列表白名单：不含 reason / old_value / new_value
    sample = admin.get("/api/v1/admin/audit").json()["items"][0]
    assert set(sample) == {"id", "occurred_at", "actor", "action", "target_id", "outcome", "request_id"}
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", sample["occurred_at"])


def test_audit_failure_rolls_back_business(env, monkeypatch):
    repo = get_repository()
    import app.storage.repository as repo_mod
    victim = repo.create_user("alice", "h", role="user")["id"]
    token = "victim-token-audit"
    repo.create_session(token, victim, 0.0, 9999999999.0)

    def boom(*args, **kwargs):
        raise RuntimeError("audit storage down")

    saved = repo_mod.record_audit
    repo_mod.record_audit = boom
    try:
        with TestClient(app, base_url=ORIGIN, raise_server_exceptions=False) as admin:
            assert _login(admin, "admin", "admin-pass-123").status_code == 200
            resp = admin.patch(f"/api/v1/admin/users/{victim}",
                               json={"status": "disabled", "reason": "审计宕机演练", "expected_version": 1}, headers=H)
            assert resp.status_code >= 500, resp.text
    finally:
        repo_mod.record_audit = saved
    # 业务写入与会话撤销一同回滚
    assert repo.get_user_by_id(victim)["status"] == "active"
    assert repo.get_user_by_id(victim)["version"] == 1
    assert repo.get_session_by_token_hash(token) is not None
    assert repo.admin_list_audit("", None, 50, None)["rows"] == []


# ---------------------------------------------------------------------------
# 合规规则写路由权限收紧（M25）
# ---------------------------------------------------------------------------
def test_compliance_rules_write_requires_admin(env):
    payload = {"kind": "banned_word", "value": "测试禁词", "platform": "Amazon"}
    with _user_client() as user:
        resp = user.post("/api/v1/compliance/rules", json=payload, headers=H)
        assert resp.status_code == 403 and resp.json()["error"]["code"] == "FORBIDDEN"
        assert user.get("/api/v1/compliance/rules").json()["can_edit"] is False
    admin = _admin_client()
    resp = admin.post("/api/v1/compliance/rules", json=payload, headers=H)
    assert resp.status_code == 201
    rule_id = resp.json()["rule"]["id"]
    assert admin.get("/api/v1/compliance/rules").json()["can_edit"] is True
    # 同事务成功审计（target_id 补齐规则 ID）
    events = admin.get("/api/v1/admin/audit").json()["items"]
    created = [e for e in events if e["action"] == "compliance_rule.create"]
    assert created and created[0]["target_id"] == rule_id and created[0]["outcome"] == "success"
    # 拒绝事件（重复）→ rejected 审计
    assert admin.post("/api/v1/compliance/rules", json=payload, headers=H).status_code == 409
    rejected = [e for e in admin.get("/api/v1/admin/audit").json()["items"] if e["outcome"] == "rejected"]
    assert rejected and rejected[0]["action"] == "compliance_rule.create"


# ---------------------------------------------------------------------------
# 旧领取入口行为变更（M25）：申请不再自动激活权益
# ---------------------------------------------------------------------------
def test_upgrade_request_no_longer_activates(env):
    from app.domain.entitlements import has_pro_entitlement
    with _user_client() as client:
        resp = client.post("/api/v1/plans/upgrade-requests", json={"plan_id": "pro"}, headers=H)
        assert resp.status_code == 200 and resp.json()["status"] == "pending"
        # 幂等：同账号同套餐返回同一 request_id
        resp2 = client.post("/api/v1/plans/upgrade-requests", json={"plan_id": "pro"}, headers=H)
        assert resp2.json()["request_id"] == resp.json()["request_id"]
        # 不再自动激活：等待管理员 grant
        assert has_pro_entitlement(_uid(client)) is False
