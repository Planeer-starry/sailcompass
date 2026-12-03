"""M23 全局用量统计（/api/v1/admin/usage）测试。

覆盖：权限四态（admin 200 / 未登录 401 / 失效会话 401 / 非管理员 403，机器身份不越权）、
totals token 缺值传播为 null、by_day 业务时区聚合与缺测日跳过、by_user JOIN owner
（unknown / 已删除用户）、by_capability 四桶归类、成本定价 / 无定价 / 混合多币种、
days 与 from/to 范围解析、演示模式空结构、响应字段白名单（无敏感字段泄露）。
"""
import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
USAGE = "/api/v1/admin/usage"
BUSINESS_TZ = timezone(timedelta(hours=8))


@pytest.fixture
def env(monkeypatch):
    """启用账号系统并清空机器 App-Key / 限流，避免干扰。"""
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


def _admin_client() -> TestClient:
    client = _client()
    resp = _login(client, "admin", "secret")
    assert resp.status_code == 200, resp.text
    return client


def _user_client(username: str = "alice", password: str = "pw123") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    resp = _login(client, username, password)
    assert resp.status_code == 200, resp.text
    return client


def _biz_ts(day: str, hour: int = 12, minute: int = 0) -> float:
    """业务时区（+08:00）某天某时刻的 unix 时间戳。"""
    base = datetime.strptime(day, "%Y-%m-%d").replace(hour=hour, minute=minute, tzinfo=BUSINESS_TZ)
    return base.timestamp()


def _today() -> str:
    return datetime.now(tz=BUSINESS_TZ).strftime("%Y-%m-%d")


def _yesterday() -> str:
    return (datetime.now(tz=BUSINESS_TZ).date() - timedelta(days=1)).strftime("%Y-%m-%d")


def _call(
    repo,
    task_id: str = "",
    capability: str = "text",
    tokens_in: int = 100,
    tokens_out: int = 50,
    created_at: float | None = None,
    usage_details: dict | None = None,
    status: str = "success",
    section: str = "insight",
) -> None:
    """造一条 llm_call 记录（与 record_llm_call 同构；usage_details=None 视为无计费快照）。"""
    repo.llm_calls.append({
        "task_id": task_id,
        "section": section,
        "capability": capability,
        "provider": "llm.example.com",
        "model": "m1",
        "prompt_version": "m1b-v1",
        "latency_ms": 100,
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "usage_details": usage_details,
        "status": status,
        "error": "",
        "created_at": created_at if created_at is not None else time.time(),
    })


def _priced(tokens_in: int, tokens_out: int, currency: str = "USD", amount: int = 700) -> dict:
    return {"input_tokens": tokens_in, "output_tokens": tokens_out, "currency": currency, "amount_micros": amount}


# ---------------------------------------------------------------------------
# 权限
# ---------------------------------------------------------------------------
def test_admin_returns_200_with_totals(env):
    repo = get_repository()
    user = repo.create_user("alice", "h", role="user")
    task = repo.create_task(owner_id=user["id"])
    _call(repo, task_id=task, tokens_in=200, tokens_out=100, usage_details=_priced(200, 100))
    _call(repo, task_id=task, tokens_in=100, tokens_out=50, usage_details=_priced(100, 50, amount=300))
    with _admin_client() as client:
        resp = client.get(USAGE)
    body = resp.json()
    assert resp.status_code == 200
    assert body["demo"] is False
    assert body["range"]["days"] == 7
    assert body["range"]["to"] == _today()
    assert body["totals"] == {
        "calls": 2, "input_tokens": 300, "output_tokens": 150,
        "unpriced_calls": 0, "costs": [{"currency": "USD", "amount_micros": 1000}],
    }
    assert body["by_user"] == [{
        "user_id": user["id"], "username": "alice", "calls": 2,
        "input_tokens": 300, "output_tokens": 150,
        "costs": [{"currency": "USD", "amount_micros": 1000}],
    }]


def test_visitor_returns_401_auth_required(env):
    with _client() as client:
        resp = client.get(USAGE)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


def test_stale_cookie_returns_401_session_expired(env):
    """携带失效（不存在于会话表）的会话 Cookie → 401 SESSION_EXPIRED。"""
    with _client() as client:
        resp = client.get(USAGE, headers={"Cookie": f"{auth.SESSION_COOKIE_NAME}={'deadbeef' * 8}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


def test_user_role_returns_403(env):
    with _user_client() as client:
        resp = client.get(USAGE)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_machine_app_key_returns_403(monkeypatch):
    """机器身份（X-App-Key）不算管理员，一律 403，不能借道读取全局统计。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("SECURITY_APP_KEY", "machine-key")
    with _client() as client:
        resp = client.get(USAGE, headers={"X-App-Key": "machine-key"})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


# ---------------------------------------------------------------------------
# totals：token 缺值传播
# ---------------------------------------------------------------------------
def test_totals_missing_tokens_propagate_null(env):
    repo = get_repository()
    task = repo.create_task()
    _call(repo, task_id=task, tokens_in=0, tokens_out=20, usage_details={"input_tokens": None, "output_tokens": 20})
    _call(repo, task_id=task, tokens_in=0, tokens_out=0, usage_details=None)
    with _admin_client() as client:
        body = client.get(USAGE).json()
    assert body["demo"] is False
    # 任一调用 tokens=0（未上报）→ 该侧合计为 null，绝不按 0 累计（与 M15 同原则）。
    assert body["totals"]["calls"] == 2
    assert body["totals"]["input_tokens"] is None
    assert body["totals"]["output_tokens"] is None
    assert body["by_day"][0]["input_tokens"] is None and body["by_day"][0]["output_tokens"] is None


# ---------------------------------------------------------------------------
# by_day：业务时区聚合 + 缺测日跳过
# ---------------------------------------------------------------------------
def test_by_day_business_timezone_and_missing_days_skipped(env):
    repo = get_repository()
    task = repo.create_task()
    yesterday = _yesterday()
    # 昨天 23:30（北京）与 +1h=今天 00:30（北京；UTC 仍是昨天 16:30）：验证按 +08:00 而非 UTC 分桶。
    ts_yesterday = _biz_ts(yesterday, 23, 30)
    _call(repo, task_id=task, tokens_in=10, tokens_out=5, created_at=ts_yesterday)
    _call(repo, task_id=task, tokens_in=7, tokens_out=2, created_at=ts_yesterday + 3600)
    with _admin_client() as client:
        body = client.get(USAGE).json()
    dates = [row["date"] for row in body["by_day"]]
    # 缺测日（前 5 天）直接跳过，不补 0；仅含昨/今两个自然日且按日期升序。
    assert dates == [yesterday, _today()]
    assert body["by_day"][0]["calls"] == 1 and body["by_day"][1]["calls"] == 1
    assert body["by_day"][0]["input_tokens"] == 10 and body["by_day"][1]["input_tokens"] == 7


# ---------------------------------------------------------------------------
# by_user：JOIN owner_id + unknown / 已删除用户 + 排序截断
# ---------------------------------------------------------------------------
def test_by_user_join_owner_unknown_and_deleted_user(env):
    repo = get_repository()
    user = repo.create_user("alice", "h", role="user")
    owned = repo.create_task(owner_id=user["id"])
    orphan = repo.create_task(owner_id="")            # 历史数据 owner_id 为空
    ghost = repo.create_task(owner_id="ghost")        # user 表已无此账号
    _call(repo, task_id=owned, tokens_in=10, tokens_out=5, usage_details=_priced(10, 5))
    _call(repo, task_id=owned, tokens_in=10, tokens_out=5, usage_details=_priced(10, 5))
    _call(repo, task_id=orphan, tokens_in=7, tokens_out=3)
    _call(repo, task_id=ghost, tokens_in=1, tokens_out=1)
    with _admin_client() as client:
        body = client.get(USAGE).json()
    rows = body["by_user"]
    # 并列 calls=1 时按内部 bucket（owner_id 空串在前）稳定排序：unknown 在 ghost 之前。
    assert [row["user_id"] for row in rows] == [user["id"], "unknown", "ghost"]
    assert rows[0]["username"] == "alice"
    assert rows[1]["username"] == "未归属"       # owner_id 为空 → unknown / 未归属
    assert rows[2]["username"] is None          # owner 有值但账号不存在：username 为 null
    assert [row["calls"] for row in rows] == [2, 1, 1]
    assert rows[0]["input_tokens"] == 20 and rows[2]["input_tokens"] == 1


def test_by_user_sorted_desc_limit_20(env):
    repo = get_repository()
    for index in range(26):
        task = repo.create_task(owner_id=f"u-{index:02d}")
        for _ in range(index % 4 + 1):
            _call(repo, task_id=task)
    with _admin_client() as client:
        body = client.get(USAGE).json()
    rows = body["by_user"]
    assert len(rows) == 20
    calls = [row["calls"] for row in rows]
    assert calls == sorted(calls, reverse=True)
    assert calls[0] == 4
    assert all(set(row) == {"user_id", "username", "calls", "input_tokens", "output_tokens", "costs"} for row in rows)


# ---------------------------------------------------------------------------
# by_capability：三分类 + other
# ---------------------------------------------------------------------------
def test_by_capability_buckets_with_other(env):
    repo = get_repository()
    task = repo.create_task()
    for capability, tokens in (("text", (10, 5)), ("vision", (20, 8)), ("image", (1, 1)), ("audio", (3, 3)), ("", (4, 4))):
        _call(repo, task_id=task, capability=capability, tokens_in=tokens[0], tokens_out=tokens[1])
    with _admin_client() as client:
        body = client.get(USAGE).json()
    rows = body["by_capability"]
    assert [row["capability"] for row in rows] == ["text", "vision", "image", "other"]
    assert [row["calls"] for row in rows] == [1, 1, 1, 2]
    assert rows[0]["input_tokens"] == 10 and rows[3]["input_tokens"] == 7
    assert all(set(row) == {"capability", "calls", "input_tokens", "output_tokens"} for row in rows)


# ---------------------------------------------------------------------------
# 成本：定价 / 无定价 / 混合 / 多币种
# ---------------------------------------------------------------------------
def test_costs_mixed_currencies_sorted(env):
    repo = get_repository()
    task = repo.create_task()
    _call(repo, task_id=task, usage_details=_priced(200, 100, amount=700))
    _call(repo, task_id=task, usage_details=_priced(100, 50, amount=300))
    _call(repo, task_id=task, usage_details=_priced(5, 5, currency="EUR", amount=500))
    with _admin_client() as client:
        body = client.get(USAGE).json()
    assert body["totals"]["costs"] == [
        {"currency": "EUR", "amount_micros": 500},
        {"currency": "USD", "amount_micros": 1000},
    ]
    assert body["totals"]["unpriced_calls"] == 0


def test_costs_mixed_priced_and_unpriced(env):
    repo = get_repository()
    task = repo.create_task()
    _call(repo, task_id=task, tokens_in=200, tokens_out=100, usage_details=_priced(200, 100))
    _call(repo, task_id=task, tokens_in=100, tokens_out=50, usage_details=None)  # 无计费快照（无定价配置时期的调用）
    with _admin_client() as client:
        body = client.get(USAGE).json()
    assert body["totals"]["calls"] == 2
    assert body["totals"]["unpriced_calls"] == 1
    assert body["totals"]["costs"] == [{"currency": "USD", "amount_micros": 700}]


def test_costs_empty_when_all_unpriced(env):
    repo = get_repository()
    task = repo.create_task()
    _call(repo, task_id=task)
    _call(repo, task_id=task)
    with _admin_client() as client:
        body = client.get(USAGE).json()
    assert body["totals"]["unpriced_calls"] == 2
    assert body["totals"]["costs"] == []


# ---------------------------------------------------------------------------
# 范围参数：days 校验 + from/to 优先
# ---------------------------------------------------------------------------
def test_days_validation_and_large_windows(env):
    repo = get_repository()
    _call(repo, task_id=repo.create_task())
    with _admin_client() as client:
        bad = client.get(USAGE, params={"days": 8})
        assert bad.status_code == 400
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
        assert bad.json()["error"]["details"]["field"] == "days"
        month = client.get(USAGE, params={"days": 30})
        quarter = client.get(USAGE, params={"days": 90})
    assert month.status_code == 200 and month.json()["range"]["days"] == 30
    assert quarter.status_code == 200 and quarter.json()["range"]["days"] == 90


def test_from_to_explicit_range_overrides_days(env):
    repo = get_repository()
    _call(repo, task_id=repo.create_task())
    with _admin_client() as client:
        body = client.get(USAGE, params={"days": 7, "from": "2026-01-01", "to": "2026-01-10"}).json()
    # from/to 完整给出时优先于 days：窗口为 10 个自然日，范围内无数据 → 演示空结构。
    assert body["demo"] is True
    assert body["range"] == {"from": "2026-01-01", "to": "2026-01-10", "days": 10}


def test_range_invalid_dates_rejected(env):
    with _admin_client() as client:
        bad_from = client.get(USAGE, params={"from": "01/02/2026", "to": "2026-01-10"})
        bad_to = client.get(USAGE, params={"from": "2026-01-01", "to": "not-a-date"})
        inverted = client.get(USAGE, params={"from": "2026-12-31", "to": "2026-01-01"})
    assert bad_from.status_code == 400 and bad_from.json()["error"]["details"]["field"] == "from"
    assert bad_to.status_code == 400 and bad_to.json()["error"]["details"]["field"] == "to"
    assert inverted.status_code == 400 and inverted.json()["error"]["details"]["field"] == "from"


def test_single_sided_range_uses_days_for_missing_side(env):
    """仅给 to 时 from 取 days 窗口起点；仅给 from 时 to 默认今天。"""
    with _admin_client() as client:
        to_only = client.get(USAGE, params={"days": 7, "to": _yesterday()}).json()
        from_only = client.get(USAGE, params={"days": 30, "from": _yesterday()}).json()
    assert to_only["range"] == {"from": (datetime.now(tz=BUSINESS_TZ).date() - timedelta(days=7)).strftime("%Y-%m-%d"), "to": _yesterday(), "days": 7}
    assert from_only["range"] == {"from": _yesterday(), "to": _today(), "days": 2}


# ---------------------------------------------------------------------------
# 演示模式
# ---------------------------------------------------------------------------
def test_demo_empty_structure_when_no_data(env):
    with _admin_client() as client:
        body = client.get(USAGE).json()
    assert body["demo"] is True
    assert body["range"]["days"] == 7 and body["range"]["to"] == _today()
    assert body["totals"] == {"calls": 0, "input_tokens": 0, "output_tokens": 0, "unpriced_calls": 0, "costs": []}
    assert body["by_day"] == [] and body["by_user"] == [] and body["by_capability"] == []


def test_force_demo_header_returns_empty_structure(env):
    repo = get_repository()
    _call(repo, task_id=repo.create_task(), usage_details=_priced(200, 100))
    with _admin_client() as client:
        body = client.get(USAGE, headers={"X-Force-Mode": "demo"}).json()
    assert body["demo"] is True
    assert body["totals"]["calls"] == 0
    assert body["by_day"] == [] and body["by_user"] == [] and body["by_capability"] == []


# ---------------------------------------------------------------------------
# 响应字段白名单：无敏感字段泄露
# ---------------------------------------------------------------------------
def test_response_contains_no_sensitive_fields(env):
    repo = get_repository()
    user = repo.create_user("alice", "argon2id$v=19$m=65536$t=3$supersecrethashvalue", role="user")
    task = repo.create_task(owner_id=user["id"])
    _call(repo, task_id=task, usage_details=_priced(200, 100))
    with _admin_client() as client:
        resp = client.get(USAGE)
    text = resp.text
    assert resp.status_code == 200
    assert "supersecrethashvalue" not in text
    assert "password_hash" not in text
    assert "api_key" not in text
    body = resp.json()
    assert set(body["totals"]) == {"calls", "input_tokens", "output_tokens", "unpriced_calls", "costs"}
    assert set(body["by_user"][0]) == {"user_id", "username", "calls", "input_tokens", "output_tokens", "costs"}
    assert set(body["by_day"][0]) == {"date", "calls", "input_tokens", "output_tokens", "costs"}
    assert set(body["by_capability"][0]) == {"capability", "calls", "input_tokens", "output_tokens"}