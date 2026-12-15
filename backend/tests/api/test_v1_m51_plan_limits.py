"""M51：会员三级额度（基础版 / 专业版 / 团队版）与后端硬校验。"""
from __future__ import annotations

import time

from app import auth
from app.domain import plan_limits
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository, set_repository

ORIGIN = "http://testserver"
ADMIN_PASSWORD = "m51-admin-password"
USER_PASSWORD = "m51-pass"


def _login(client, username, password):
    client.headers["Origin"] = ORIGIN
    resp = client.post("/api/v1/auth/session", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text


def _alice(client, monkeypatch):
    """启用账号体系 → 建一个普通账号并登录，返回 user id。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", ADMIN_PASSWORD)
    user = auth.create_user("m51-alice", USER_PASSWORD, role="user")
    _login(client, "m51-alice", USER_PASSWORD)
    return user["id"]


def _post_task(client, product="第 N 个商品"):
    return client.post("/api/v1/tasks", json={"product": product}, headers={"Origin": ORIGIN})


def test_basic_tier_quota_snapshot(client, monkeypatch):
    _alice(client, monkeypatch)
    body = client.get("/api/v1/plans").json()
    assert body["current_plan_id"] == "basic"
    quota = body["quota"]
    assert quota["tier"] == "basic"
    assert quota["name"] == "基础版"
    assert quota["limits"] == plan_limits.PLAN_LIMITS["basic"]
    assert quota["usage"] == {"projects": 0, "analyses_this_month": 0, "images_this_month": 0}
    assert quota["remaining"]["projects"] == quota["limits"]["projects"]
    assert quota["expires_at"] is None
    # 三级套餐：基础版 / 专业版 / 团队版；仅更高的付费档可申请
    by_id = {plan["id"]: plan for plan in body["plans"]}
    assert set(by_id) == {"basic", "pro", "team"}
    assert by_id["basic"]["can_request"] is False
    assert by_id["pro"]["can_request"] is True
    assert by_id["team"]["can_request"] is True


def test_basic_project_limit_blocks_creation_then_upgrade_unlocks(client, monkeypatch):
    uid = _alice(client, monkeypatch)
    repo = get_repository()
    limit = plan_limits.PLAN_LIMITS["basic"]["projects"]
    for _ in range(limit):
        task_id = repo.create_task(owner_id=uid)
        repo.update_task(task_id, info={"product": "旧项目"}, status="done")

    blocked = _post_task(client)
    assert blocked.status_code == 403, blocked.text
    err = blocked.json()["error"]
    assert err["code"] == "PLAN_LIMIT_REACHED"
    assert err["details"]["metric"] == "projects"
    assert err["details"]["tier"] == "basic"
    assert err["details"]["used"] == limit and err["details"]["limit"] == limit

    quota = client.get("/api/v1/plans").json()["quota"]
    assert quota["usage"]["projects"] == limit
    assert quota["remaining"]["projects"] == 0

    # 升级专业版（有效期 30 天）后同一请求放行
    now = time.time()
    repo.upsert_plan_membership(uid, "pro", "active", now, now + 30 * 86400)
    ok = _post_task(client)
    assert ok.status_code == 200, ok.text
    after = client.get("/api/v1/plans").json()
    assert after["current_plan_id"] == "pro"
    assert after["quota"]["tier"] == "pro"
    assert after["quota"]["usage"]["projects"] == limit + 1
    assert after["quota"]["limits"]["projects"] == plan_limits.PLAN_LIMITS["pro"]["projects"]
    assert after["quota"]["remaining"]["projects"] == plan_limits.PLAN_LIMITS["pro"]["projects"] - limit - 1


def test_idempotent_replay_is_not_blocked_by_quota(client, monkeypatch):
    """同 Idempotency-Key 重放先于额度校验：已达上限时重试仍返回同一任务，不误报 403。"""
    uid = _alice(client, monkeypatch)
    repo = get_repository()
    limit = plan_limits.PLAN_LIMITS["basic"]["projects"]
    for _ in range(limit - 1):
        task_id = repo.create_task(owner_id=uid)
        repo.update_task(task_id, info={"product": "旧项目"}, status="done")
    key = "6f1c7a52-8b1e-4c4d-9d2f-1a2b3c4d5e6f"
    headers = {"Origin": ORIGIN, "Idempotency-Key": key}
    first = client.post("/api/v1/tasks", json={"product": "幂等项目"}, headers=headers)
    assert first.status_code == 200, first.text
    second = client.post("/api/v1/tasks", json={"product": "幂等项目"}, headers=headers)
    assert second.status_code == 200, second.text
    assert second.json()["task"]["id"] == first.json()["task"]["id"]
    # 新的（非幂等）请求此时已到项目上限 → 403
    blocked = _post_task(client)
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "PLAN_LIMIT_REACHED"


def test_monthly_analysis_limit(client, monkeypatch):
    uid = _alice(client, monkeypatch)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "analyses_per_month", 2)
    repo = get_repository()
    for _ in range(2):
        task_id = repo.create_task(owner_id=uid)
        repo.update_task(task_id, info={"product": "本月项目"}, status="done")
    blocked = _post_task(client)
    assert blocked.status_code == 403, blocked.text
    err = blocked.json()["error"]
    assert err["code"] == "PLAN_LIMIT_REACHED"
    assert err["details"]["metric"] == "analyses_per_month"
    assert err["details"]["used"] == 2 and err["details"]["limit"] == 2
    quota = client.get("/api/v1/plans").json()["quota"]
    assert quota["usage"]["analyses_this_month"] == 2
    assert quota["remaining"]["analyses_this_month"] == 0


def test_monthly_image_quota(client, monkeypatch):
    _alice(client, monkeypatch)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "images_per_month", 2)
    body = {"product": "316 不锈钢保温杯", "scene": "outdoor", "image_kind": "main", "count": 1}

    too_many = client.post("/api/v1/images/generate", json={**body, "count": 3}, headers={"Origin": ORIGIN})
    assert too_many.status_code == 403, too_many.text
    err = too_many.json()["error"]
    assert err["code"] == "PLAN_LIMIT_REACHED"
    assert err["details"]["metric"] == "images_per_month"
    assert err["details"]["requested"] == 3 and err["details"]["limit"] == 2

    ok = client.post("/api/v1/images/generate", json={**body, "count": 2}, headers={"Origin": ORIGIN})
    assert ok.status_code == 200, ok.text
    quota = client.get("/api/v1/plans").json()["quota"]
    assert quota["usage"]["images_this_month"] == 2
    assert quota["remaining"]["images_this_month"] == 0

    again = client.post("/api/v1/images/generate", json=body, headers={"Origin": ORIGIN})
    assert again.status_code == 403 and again.json()["error"]["details"]["metric"] == "images_per_month"


def test_team_tier_and_expiry_falls_back_to_basic(client, monkeypatch):
    uid = _alice(client, monkeypatch)
    repo = get_repository()
    now = time.time()
    repo.upsert_plan_membership(uid, "team", "active", now, now + 30 * 86400)
    body = client.get("/api/v1/plans").json()
    assert body["current_plan_id"] == "team"
    assert body["quota"]["tier"] == "team"
    assert body["quota"]["limits"] == plan_limits.PLAN_LIMITS["team"]
    assert body["quota"]["expires_at"] is not None
    # 团队版可申请列表里没有比自己更高的付费档
    assert all(plan["can_request"] is False for plan in body["plans"])

    repo.upsert_plan_membership(uid, "team", "active", now - 100, now - 1)
    assert client.get("/api/v1/plans").json()["quota"]["tier"] == "basic"


def test_admin_is_exempt_from_quota(client, monkeypatch):
    uid = _alice(client, monkeypatch)
    repo = get_repository()
    # 让基础版与团队版额度都为 0：普通账号被拒，管理员不受限
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "projects", 0)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["team"], "projects", 0)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["team"], "analyses_per_month", 0)
    blocked = _post_task(client)
    assert blocked.status_code == 403

    auth.ensure_admin_seeded()
    _login(client, "admin", ADMIN_PASSWORD)
    admin_plans = client.get("/api/v1/plans").json()
    assert admin_plans["current_plan_id"] == "team"
    assert admin_plans["quota"]["tier"] == "team"
    ok = _post_task(client, "管理员不受额度限制")
    assert ok.status_code == 200, ok.text
    assert uid  # 仅用于确保普通账号存在


def test_admin_can_grant_team_plan(client, monkeypatch):
    uid = _alice(client, monkeypatch)
    auth.ensure_admin_seeded()
    _login(client, "admin", ADMIN_PASSWORD)
    headers = {"Origin": ORIGIN}

    bad = client.post(f"/api/v1/admin/memberships/{uid}/actions",
                      json={"action": "grant", "duration_days": 30, "reason": "非法套餐", "expected_version": 0,
                            "plan": "gold"}, headers=headers)
    assert bad.status_code == 400

    resp = client.post(f"/api/v1/admin/memberships/{uid}/actions",
                       json={"action": "grant", "duration_days": 30, "reason": "团队版试用", "expected_version": 0,
                             "plan": "team"}, headers=headers)
    assert resp.status_code == 200, resp.text
    membership = resp.json()["membership"]
    assert membership["status"] == "active"
    assert membership["plan"] == "team"
    assert plan_limits.current_tier(uid) == "team"
    # 未显式指定 plan 时保持旧行为：发专业版
    other = auth.create_user("m51-bob", USER_PASSWORD, role="user")["id"]
    default_grant = client.post(f"/api/v1/admin/memberships/{other}/actions",
                                json={"action": "grant", "duration_days": 30, "reason": "默认专业版",
                                      "expected_version": 0}, headers=headers)
    assert default_grant.status_code == 200, default_grant.text
    assert default_grant.json()["membership"]["plan"] == "pro"


def test_sql_quota_usage_matches_memory_semantics(client, monkeypatch, tmp_path):
    set_repository(SqlRepository(build_engine(f"sqlite:///{tmp_path / 'm51.db'}")))
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", ADMIN_PASSWORD)
    user = auth.create_user("m51-sql", USER_PASSWORD, role="user")
    _login(client, "m51-sql", USER_PASSWORD)
    repo = get_repository()
    uid = user["id"]
    done = repo.create_task(owner_id=uid)
    repo.update_task(done, info={"product": "a"}, status="done")
    deleted = repo.create_task(owner_id=uid)
    repo.update_task(deleted, info={"product": "b"}, status="done")
    repo.delete_task(deleted, uid)
    repo.add_image("main", "home", "/api/v1/images/1/content/original.png", False, owner_id=uid)
    repo.add_image("source", "home", "/api/v1/images/2/content/original.png", False, owner_id=uid)

    quota = client.get("/api/v1/plans").json()["quota"]
    assert quota["usage"]["projects"] == 1
    assert quota["usage"]["analyses_this_month"] == 1
    assert quota["usage"]["images_this_month"] == 1


def test_legacy_and_v1_share_quota_and_replay(client, monkeypatch):
    from uuid import uuid4
    from app.domain import pipeline

    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "projects", 1)
    _alice(client, monkeypatch)
    headers = {"Idempotency-Key": str(uuid4())}
    data = {"product": "cup"}
    legacy = client.post("/api/generate", json=data, headers=headers)
    assert legacy.status_code == 200
    repeat = client.post("/api/v1/tasks", json=data, headers=headers)
    assert repeat.json()["task"]["id"] == legacy.json()["task_id"]
    denied = client.post("/api/generate", json=data)
    assert denied.status_code == 403 and isinstance(denied.json()["error"], str)
    assert client.post("/api/generate", json={"product": "other"}, headers=headers).status_code == 409


def test_legacy_images_share_monthly_budget(client, monkeypatch):
    _alice(client, monkeypatch)
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "images_per_month", 1)
    data = {"product": "cup", "scene": "home", "image_kind": "main", "count": 1}
    response = client.post("/api/generate-image", json=data)
    assert response.status_code == 200 and len(response.json()["images"]) == 1
    assert client.post("/api/v1/images/generate", json=data).status_code == 403
    denied = client.post("/api/generate-image", json=data)
    assert denied.status_code == 403 and isinstance(denied.json()["error"], str)
