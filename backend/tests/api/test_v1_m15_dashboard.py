"""M15 第1轮：首页运营面板与全局搜索（12 接口中的 8 个面板接口）测试。

覆盖：演示结构合法、空数据不 500、指标来源（products/opportunities/risks/rating）、
趋势、搜索参数与结果类型、动态分页、通知已读、策略、套餐与升级申请幂等、串号隔离。
"""
import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
INSIGHT = "## 目标市场判断\n- 市场A\n- 市场B\n## 目标人群与使用场景\n- 人群C\n"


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


def _seed(repo, owner_id: str, product: str, red: int = 1, insight: str = INSIGHT) -> str:
    task_id = repo.create_task(owner_id=owner_id)
    repo.update_task(task_id, info={"product": product, "market": "英国", "platform": "Amazon"})
    rows = [
        {"item": f"认证{i}", "risk_level": "红", "basis": "b", "action": "a", "need_verify": "是", "action_status": "待处理"}
        for i in range(red)
    ]
    repo.append_result(task_id, insight=insight, compliance=rows)
    repo.update_task(task_id, status="done")
    return task_id


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


# ---------------------------------------------------------------------------
# 概览
# ---------------------------------------------------------------------------
def test_visitor_overview_is_demo_and_valid_shape(env):
    with _client() as client:
        resp = client.get("/api/v1/dashboard/overview?days=7")
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is True
    assert set(body["metrics"]) == {"products", "opportunities", "risks", "rating"}
    for metric in body["metrics"].values():
        assert "value" in metric and "change" in metric
    assert body["trend"]["points"]
    assert all("date" in point and "value" in point for point in body["trend"]["points"])


def test_overview_invalid_days_returns_400(env):
    with _client() as client:
        resp = client.get("/api/v1/dashboard/overview?days=14")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_overview_empty_user_data(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.get("/api/v1/dashboard/overview?days=30")
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is False
    assert body["metrics"]["products"] == {"value": 0, "change": None}
    assert body["metrics"]["rating"] == {"value": None, "change": None}
    assert body["trend"]["points"] == []


def test_overview_real_metrics_from_source(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        uid = _uid(client)
        repo = get_repository()
        _seed(repo, uid, "保温杯", red=2)
        _seed(repo, uid, "保温杯", red=1)  # 同商品去重
        resp = client.get("/api/v1/dashboard/overview?days=7")
    metrics = resp.json()["metrics"]
    assert metrics["products"]["value"] == 1
    assert metrics["opportunities"]["value"] == 6  # 每份 3 条，共 2 份
    assert metrics["risks"]["value"] == 3
    assert resp.json()["demo"] is False


# ---------------------------------------------------------------------------
# 搜索
# ---------------------------------------------------------------------------
def test_search_empty_query_returns_400(env):
    with _client() as client:
        resp = client.get("/api/v1/search?q=%20%20")
    assert resp.status_code == 400


def test_search_query_too_long_returns_400(env):
    with _client() as client:
        resp = client.get("/api/v1/search?q=" + "x" * 61)
    assert resp.status_code == 400


def test_search_matches_product_and_category(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        _seed(get_repository(), _uid(client), "智能保温杯")
        product = client.get("/api/v1/search?q=保温").json()["results"]
        category = client.get("/api/v1/search?q=家居").json()["results"]
    assert any(item["kind"] == "product" and item["title"] == "智能保温杯" for item in product)
    assert any(item["kind"] == "category" and item["category"] == "家居生活" for item in category)


# ---------------------------------------------------------------------------
# 动态 / 通知
# ---------------------------------------------------------------------------
def test_activity_pagination(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        uid = _uid(client)
        repo = get_repository()
        for i in range(3):
            _seed(repo, uid, f"商品{i}")
        first = client.get("/api/v1/dashboard/activity?limit=2").json()
        assert len(first["items"]) == 2
        assert first["next_cursor"]
        assert first["items"][0]["status"] == "done"
        second = client.get(
            f"/api/v1/dashboard/activity?limit=2&cursor={first['next_cursor']}"
        ).json()
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None


def test_visitor_activity_empty(env):
    with _client() as client:
        resp = client.get("/api/v1/dashboard/activity?limit=4")
    assert resp.json() == {"items": [], "next_cursor": None}


def test_notifications_unread_and_read(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        uid = _uid(client)
        repo = get_repository()
        _seed(repo, uid, "商品A")
        _seed(repo, uid, "商品B")
        listing = client.get("/api/v1/notifications?limit=8").json()
        assert listing["unread_count"] == 2
        assert all(item["read"] is False for item in listing["items"])
        nid = listing["items"][0]["id"]
        first = client.patch(f"/api/v1/notifications/{nid}/read", json={"read": True}, headers={"Origin": ORIGIN})
        second = client.patch(f"/api/v1/notifications/{nid}/read", json={"read": True}, headers={"Origin": ORIGIN})
    assert first.json()["unread_count"] == 1
    assert second.json()["unread_count"] == 1


def test_read_unknown_notification_returns_404(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.patch(
            "/api/v1/notifications/task:does-not-exist/read",
            json={"read": True},
            headers={"Origin": ORIGIN},
        )
    assert resp.status_code == 404


def test_visitor_notifications_empty(env):
    with _client() as client:
        resp = client.get("/api/v1/notifications?limit=8")
    assert resp.json() == {"items": [], "unread_count": 0}


# ---------------------------------------------------------------------------
# 策略 / 套餐 / 升级申请
# ---------------------------------------------------------------------------
def test_strategies_static(env):
    with _client() as client:
        resp = client.get("/api/v1/dashboard/strategies")
    body = resp.json()
    assert body["demo"] is False
    assert len(body["items"]) >= 3
    assert all({"id", "title", "summary", "steps"} <= set(item) for item in body["items"])


def test_plans_shape(env):
    with _client() as client:
        resp = client.get("/api/v1/plans")
    body = resp.json()
    assert body["current_plan_id"] == "basic"
    pro = next(plan for plan in body["plans"] if plan["id"] == "pro")
    basic = next(plan for plan in body["plans"] if plan["id"] == "basic")
    assert pro["can_request"] is True
    assert pro["request_status"] is None
    assert basic["can_request"] is False


def test_upgrade_request_idempotent(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        first = client.post("/api/v1/plans/upgrade-requests", json={"plan_id": "pro"}, headers={"Origin": ORIGIN})
        second = client.post("/api/v1/plans/upgrade-requests", json={"plan_id": "pro"}, headers={"Origin": ORIGIN})
        plans = client.get("/api/v1/plans").json()
    assert first.status_code == 200
    assert first.json()["request_id"] == second.json()["request_id"]
    assert first.json()["status"] == "pending"
    pro = next(plan for plan in plans["plans"] if plan["id"] == "pro")
    assert pro["request_status"] == "pending"


def test_upgrade_unknown_plan_returns_400(env):
    auth.create_user("alice", "pw123", role="user")
    with _client() as client:
        _login(client, "alice", "pw123")
        resp = client.post("/api/v1/plans/upgrade-requests", json={"plan_id": "gold"}, headers={"Origin": ORIGIN})
    assert resp.status_code == 400


def test_upgrade_visitor_returns_401(env):
    with _client() as client:
        resp = client.post("/api/v1/plans/upgrade-requests", json={"plan_id": "pro"})
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# 串号隔离
# ---------------------------------------------------------------------------
def test_dashboard_cross_account_isolation(env):
    auth.create_user("alice", "pw123", role="user")
    auth.create_user("bob", "pw456", role="user")
    with _client() as ca:
        _login(ca, "alice", "pw123")
        _seed(get_repository(), _uid(ca), "机密商品")
    with _client() as cb:
        _login(cb, "bob", "pw456")
        overview = cb.get("/api/v1/dashboard/overview?days=7").json()
        found = cb.get("/api/v1/search?q=机密").json()["results"]
        activity = cb.get("/api/v1/dashboard/activity?limit=4").json()
        notes = cb.get("/api/v1/notifications?limit=8").json()
    assert overview["metrics"]["products"]["value"] == 0
    assert overview["trend"]["points"] == []
    assert all(item["kind"] != "product" for item in found)
    assert activity["items"] == []
    assert notes["items"] == []