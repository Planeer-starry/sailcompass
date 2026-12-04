import json
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.api.v1 import warehouse_v1
from app.domain import sales_forecast as sales
from app.domain import warehouse_risk as domain
from app.main import app
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, set_repository

ORIGIN = "http://testserver"
TODAY = date(2026, 12, 4)
ITEMS = "/api/v1/warehouse/items"
FORECAST = "/api/v1/sales-forecasts/warehouse/"
AGENT = "/api/v1/agents/warehouse-risk/"
DEMO = "/api/v1/warehouse/demo"


def _login(username):
    auth.create_user(username, "test-password", role="user")
    client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    response = client.post("/api/v1/auth/session", json={"username": username, "password": "test-password"})
    assert response.status_code == 200, response.text
    return client


def _stock():
    return {
        "warehouse": "洛杉矶仓", "sku": "CUP-500", "product": "保温杯", "market": "美国", "platform": "Amazon",
        "stock_as_of": TODAY.isoformat(), "on_hand": 35, "reserved": 5, "lead_days": 10, "safety_stock": 3,
        "tax": {"status": "pending", "due_on": "2026-12-02", "amount": "12.50", "currency": "USD",
                "reference": "FIN-01"},
    }


def _sales():
    return [{"day": (TODAY - timedelta(days=index)).isoformat(), "units": 5} for index in range(14, 0, -1)]


def test_public_warehouse_demo_uses_isolated_live_rules(client, monkeypatch):
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)

    def no_private_dependency(*args, **kwargs):
        pytest.fail("A public demo must run without warehouse storage or model calls")

    monkeypatch.setattr(warehouse_v1, "get_repository", no_private_dependency)
    monkeypatch.setattr(warehouse_v1.warehouse_agent, "explain", no_private_dependency)
    response = client.get(DEMO)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["demo"] is True
    items = data["items"]
    assert len(items) == 3
    expected = {"demo-shortage": "stockout", "demo-overstock": "overstock", "demo-tax-due": "tax_due"}
    for row in items:
        response = client.get(f"{DEMO}/{row['id']}/analyze")
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["demo"] is True
        assert result["ai_status"] == "not_requested"
        assert result["available"] == row["overview"]["available"]
        assert result["findings"][0]["code"] == expected[row["id"]]
    assert items[0]["forecast"]["units_high"] == 150
    assert items[2]["stock"]["tax"]["due_on"] == "2026-12-07"
    assert client.get(f"{DEMO}/unknown/analyze").status_code == 404
    assert client.get(ITEMS).status_code == 401


@pytest.mark.parametrize("sql", [False, True])
def test_warehouse_forecast_to_risk_is_scoped_and_versioned(monkeypatch, tmp_path, sql):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    if sql:
        engine = build_engine("sqlite:///" + (tmp_path / "warehouse.db").as_posix())
        set_repository(SqlRepository(engine))

    with _login("warehouse-alice") as alice, _login("warehouse-bob") as bob, TestClient(app) as visitor:
        assert visitor.get(ITEMS).status_code == 401
        stock = _stock()
        response = alice.post(ITEMS, json=stock)
        assert response.status_code == 201, response.text
        item = response.json()
        assert item["forecast"] is None
        assert item["overview"] == {"level": "high", "available": 30, "first_finding": "台账税费已超过截止日"}
        assert "scope_key" not in item
        path = ITEMS + "/" + item["id"]
        forecast_path = FORECAST + item["id"]
        risk_path = AGENT + item["id"] + "/analyze"
        assert alice.post(ITEMS, json=stock).status_code == 409
        assert bob.get(ITEMS).json() == []
        assert bob.post(ITEMS, json=stock).status_code == 201
        assert bob.post(risk_path, json={"revision": 1}).status_code == 404
        assert bob.post(forecast_path, json={"revision": 1, "sales": _sales()}).status_code == 404
        assert bob.patch(path, json={**stock, "revision": 1}).status_code == 404

        before = alice.post(risk_path, json={"revision": 1}).json()
        assert before["coverage_days"] is None
        assert {item["code"] for item in before["findings"]} == {"tax_overdue", "missing_forecast"}

        invalid = _sales()
        invalid[2]["day"] = invalid[1]["day"]
        assert alice.post(forecast_path, json={"revision": 1, "sales": invalid}).status_code == 400
        response = alice.post(forecast_path, json={"revision": 1, "sales": _sales()})
        assert response.status_code == 200, response.text
        saved = response.json()
        assert saved["revision"] == 2
        assert saved["overview"]["first_finding"] == "补货到仓前可能缺货"
        assert saved["forecast"]["units_low"] == saved["forecast"]["units_high"] == 150
        assert alice.get(ITEMS).json() == [saved]
        assert alice.patch(path, json={**stock, "revision": 1}).status_code == 409

        result = alice.post(risk_path, json={"revision": 2}).json()
        assert result["level"] == "high"
        assert result["available"] == 30
        assert result["coverage_days"] == 6
        assert result["suggested_replenishment"] == 58
        assert {item["code"] for item in result["findings"]} == {"stockout", "tax_overdue"}

        monkeypatch.setattr(warehouse_v1.llm_config, "capability_ready", lambda *_: True)

        def explain(assessment, _cfg):
            assert "FIN-01" not in str(assessment)
            assert "CUP-500" not in str(assessment)
            return "先与财务核对逾期记录，再确认仓内可发数量。"

        monkeypatch.setattr(warehouse_v1.warehouse_agent, "explain", explain)
        ai = alice.post(risk_path, json={"revision": 2, "use_ai": True}).json()
        assert ai["ai_status"] == "available"
        assert ai["findings"] == result["findings"]

        def unavailable(*_args):
            raise RuntimeError("model unavailable")

        monkeypatch.setattr(warehouse_v1.warehouse_agent, "explain", unavailable)
        ai = alice.post(risk_path, json={"revision": 2, "use_ai": True}).json()
        assert ai["ai_status"] == "unavailable"
        assert ai["findings"] == result["findings"]

        monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY + timedelta(days=8))
        stale = alice.post(risk_path, json={"revision": 2}).json()
        assert stale["coverage_days"] is None
        assert {"stock_stale", "forecast_stale"} <= {item["code"] for item in stale["findings"]}
        paid = {**stock["tax"], "status": "paid"}
        edit = alice.patch(path, json={**stock, "tax": paid, "revision": 2}).json()
        assert edit["forecast"] == saved["forecast"]
        moved = alice.patch(path, json={**stock, "warehouse": "纽约仓", "revision": 3}).json()
        assert moved["forecast"] is None
        assert alice.post(risk_path, json={"revision": 3}).status_code == 409

    if sql:
        engine.dispose()

# ---------------------------------------------------------------------------
# M29 补充用例：A 基础 CRUD 与权限 / B 计算口径 / C 风险判断 / D 税费与金额 /
# E 预测与范围 / F AI 分析。AI 与外部依赖全部 mock，不联网。
# ---------------------------------------------------------------------------


def _series(days, units=5):
    """连续 days 天、每日 units 件的合法销量序列，截止到 TODAY 前一天。"""
    return [{"day": (TODAY - timedelta(days=index)).isoformat(), "units": units} for index in range(days, 0, -1)]


def _stair_sales():
    """前 14 天每日 1 件、后 7 天每日 5 件：7 日滚动窗口和从 7 升到 35。"""
    units_seq = [1] * 14 + [5] * 7
    return [
        {"day": (TODAY - timedelta(days=21 - index)).isoformat(), "units": units}
        for index, units in enumerate(units_seq)
    ]


def _fresh_forecast(units=5, horizon=30):
    """恒定日销量的合法 forecast 快照（observed_to=TODAY-1，不触发过期告警）。"""
    return sales.build_warehouse_forecast(_series(14, units), horizon, TODAY)


def _no_tax():
    """不触发税费告警的台账状态：已处理且凭证齐备。"""
    return {"status": "paid", "reference": "FIN-01"}


def test_warehouse_endpoints_require_login():
    visitor = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    response = visitor.get(ITEMS)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
    assert visitor.post(ITEMS, json=_stock()).status_code == 401
    assert visitor.patch(ITEMS + "/x", json={**_stock(), "revision": 1}).status_code == 401
    assert visitor.post(FORECAST + "x", json={"revision": 1, "sales": _series(14)}).status_code == 401
    assert visitor.post(AGENT + "x/analyze", json={"revision": 1}).status_code == 401


@pytest.mark.parametrize("sql", [False, True])
def test_other_owner_records_return_404(monkeypatch, tmp_path, sql):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    if sql:
        engine = build_engine("sqlite:///" + (tmp_path / "wh404.db").as_posix())
        set_repository(SqlRepository(engine))
    with _login("wh404-alice") as alice, _login("wh404-bob") as bob:
        item = alice.post(ITEMS, json=_stock()).json()
        path = ITEMS + "/" + item["id"]
        assert bob.get(ITEMS).json() == []
        patched = bob.patch(path, json={**_stock(), "revision": 1})
        assert patched.status_code == 404
        assert patched.json()["error"]["code"] == "NOT_FOUND"
        assert bob.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(14)}).status_code == 404
        assert bob.post(AGENT + item["id"] + "/analyze", json={"revision": 1}).status_code == 404
        assert alice.get(ITEMS).json()[0]["revision"] == 1
    if sql:
        engine.dispose()


def test_create_then_patch_bumps_revision(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-crud-alice") as alice:
        response = alice.post(ITEMS, json=_stock())
        assert response.status_code == 201
        item = response.json()
        assert item["id"]
        assert item["revision"] == 1
        assert item["forecast"] is None
        assert item["overview"] == {"level": "high", "available": 30, "first_finding": "台账税费已超过截止日"}
        assert "scope_key" not in item
        edited = alice.patch(ITEMS + "/" + item["id"], json={**_stock(), "on_hand": 40, "revision": 1})
        assert edited.status_code == 200
        body = edited.json()
        assert body["revision"] == 2
        assert body["overview"]["available"] == 35
        assert alice.get(ITEMS).json() == [body]


@pytest.mark.parametrize("sql", [False, True])
def test_duplicate_scope_returns_409_without_new_row(monkeypatch, tmp_path, sql):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    if sql:
        engine = build_engine("sqlite:///" + (tmp_path / "whdup.db").as_posix())
        set_repository(SqlRepository(engine))
    with _login("wh-dup-alice") as alice:
        assert alice.post(ITEMS, json=_stock()).status_code == 201
        response = alice.post(ITEMS, json=_stock())
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "WAREHOUSE_DUPLICATE"
        lowered = alice.post(ITEMS, json={**_stock(), "sku": "cup-500"})
        assert lowered.status_code == 409
        assert len(alice.get(ITEMS).json()) == 1
    if sql:
        engine.dispose()


@pytest.mark.parametrize("sql", [False, True])
def test_patch_conflict_keeps_stored_row(monkeypatch, tmp_path, sql):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    if sql:
        engine = build_engine("sqlite:///" + (tmp_path / "whconflict.db").as_posix())
        set_repository(SqlRepository(engine))
    with _login("wh-conflict-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        path = ITEMS + "/" + item["id"]
        response = alice.patch(path, json={**_stock(), "on_hand": 50, "revision": 99})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "WAREHOUSE_CONFLICT"
        stored = alice.get(ITEMS).json()[0]
        assert stored["revision"] == 1
        assert stored["stock"]["on_hand"] == 35
        assert alice.patch(path, json={**_stock(), "revision": 1}).status_code == 200
        replay = alice.patch(path, json={**_stock(), "on_hand": 50, "revision": 1})
        assert replay.status_code == 409
        assert alice.get(ITEMS).json()[0]["revision"] == 2
    if sql:
        engine.dispose()


def test_available_equals_on_hand_minus_reserved():
    stock = {**_stock(), "tax": _no_tax()}
    result = domain.assess(stock, None, TODAY)
    assert result["available"] == 30
    tight = domain.assess({**stock, "on_hand": 5, "reserved": 5}, None, TODAY)
    assert tight["available"] == 0
    codes = {finding["code"] for finding in tight["findings"]}
    assert {"empty_stock", "missing_forecast"} <= codes
    assert tight["level"] == "high"


def test_forecast_needs_14_days(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-len-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        response = alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(13)})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"
        stored = alice.get(ITEMS).json()[0]
        assert stored["forecast"] is None
        assert stored["revision"] == 1


def test_forecast_caps_at_90_days(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-cap-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        assert alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(91)}).status_code == 422
        assert alice.get(ITEMS).json()[0]["forecast"] is None
        ok = alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(90)})
        assert ok.status_code == 200, ok.text
        assert ok.json()["forecast"]["units_high"] == 150


def test_forecast_requires_contiguous_days(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-gap-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        gap = _series(15)
        del gap[7]
        response = alice.post(FORECAST + item["id"], json={"revision": 1, "sales": gap})
        assert response.status_code == 400
        body = response.json()
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert body["error"]["details"]["sales"]
        stored = alice.get(ITEMS).json()[0]
        assert stored["forecast"] is None
        assert stored["revision"] == 1


def test_explicit_zero_sales_days_accepted(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-zero-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        response = alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(14, units=0)})
        assert response.status_code == 200, response.text
        forecast = response.json()["forecast"]
        assert forecast["units_low"] == 0
        assert forecast["units_high"] == 0
        assert forecast["daily_high"] == "0.0000"
        codes = {finding["code"] for finding in domain.assess(response.json()["stock"], forecast, TODAY)["findings"]}
        assert "no_sales" in codes
        assert "missing_forecast" not in codes


def test_rolling_min_max_envelope(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-window-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        response = alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _stair_sales()})
        assert response.status_code == 200, response.text
        forecast = response.json()["forecast"]
        assert forecast["basis"] == "sales_history"
        assert forecast["horizon_days"] == 30
        assert forecast["observed_from"] == (TODAY - timedelta(days=21)).isoformat()
        assert forecast["observed_to"] == (TODAY - timedelta(days=1)).isoformat()
        assert forecast["generated_on"] == TODAY.isoformat()
        assert forecast["units_low"] == 30
        assert forecast["units_high"] == 150
        assert forecast["daily_high"] == "5.0000"


def test_coverage_days_uses_upper_bound():
    stock = {**_stock(), "tax": _no_tax()}
    whole = domain.assess(stock, _fresh_forecast(5), TODAY)
    assert whole["coverage_days"] == 6.0
    fraction = domain.assess(stock, _fresh_forecast(7), TODAY)
    assert fraction["coverage_days"] == 4.3


def test_replenishment_reference_formula():
    stock = {**_stock(), "tax": _no_tax()}
    result = domain.assess(stock, _fresh_forecast(5), TODAY)
    assert result["suggested_replenishment"] == 58
    lean = domain.assess({**stock, "safety_stock": 0}, _fresh_forecast(5), TODAY)
    assert lean["suggested_replenishment"] == 55
    ample = domain.assess({**stock, "on_hand": 200, "reserved": 0}, _fresh_forecast(5), TODAY)
    assert ample["suggested_replenishment"] == 0
    assert ample["findings"] == []


def test_stale_stock_suspends_replenishment():
    stock = {
        **_stock(),
        "stock_as_of": (TODAY - timedelta(days=8)).isoformat(),
        "tax": _no_tax(),
    }
    result = domain.assess(stock, _fresh_forecast(5), TODAY)
    stale = next(finding for finding in result["findings"] if finding["code"] == "stock_stale")
    assert stale["severity"] == "warning"
    assert "8" in stale["evidence"]
    assert result["coverage_days"] is None
    assert result["suggested_replenishment"] is None
    codes = {finding["code"] for finding in result["findings"]}
    assert not codes & {"stockout", "overstock", "no_sales"}


def test_overstock_flagged_beyond_60_days():
    stock = {**_stock(), "on_hand": 600, "reserved": 0, "tax": _no_tax()}
    result = domain.assess(stock, _fresh_forecast(5), TODAY)
    finding = next(finding for finding in result["findings"] if finding["code"] == "overstock")
    assert finding["severity"] == "warning"
    assert result["coverage_days"] == 120.0
    assert result["suggested_replenishment"] == 0
    assert result["level"] == "warning"


def test_coverage_within_60_days_stays_clear():
    stock = {**_stock(), "on_hand": 200, "reserved": 0, "tax": _no_tax()}
    result = domain.assess(stock, _fresh_forecast(5), TODAY)
    assert result["findings"] == []
    assert result["level"] == "clear"
    assert result["coverage_days"] == 40.0


def test_overdue_tax_is_high_risk():
    stock = {**_stock(), "on_hand": 200, "reserved": 0}
    result = domain.assess(stock, _fresh_forecast(5), TODAY)
    assert result["level"] == "high"
    finding = result["findings"][0]
    assert finding["code"] == "tax_overdue"
    assert finding["severity"] == "high"
    assert finding["evidence"] == "台账截止日为 2026-12-02，当前仍待处理。"


def test_tax_due_warning_and_settled_states_do_not_alarm():
    base = {**_stock(), "on_hand": 200, "reserved": 0}
    due_soon = domain.assess(
        {**base, "tax": {"status": "pending", "due_on": (TODAY + timedelta(days=3)).isoformat(),
                         "amount": "88.00", "currency": "USD", "reference": "FIN-02"}},
        _fresh_forecast(5), TODAY,
    )
    assert [finding["code"] for finding in due_soon["findings"]] == ["tax_due"]
    assert due_soon["findings"][0]["severity"] == "warning"
    outside = domain.assess(
        {**base, "tax": {"status": "pending", "due_on": (TODAY + timedelta(days=8)).isoformat(),
                         "reference": "FIN-02"}},
        _fresh_forecast(5), TODAY,
    )
    assert outside["findings"] == []
    paid = domain.assess({**base, "tax": _no_tax()}, _fresh_forecast(5), TODAY)
    assert paid["findings"] == []
    exempt = domain.assess(
        {**base, "tax": {"status": "not_applicable", "reference": "依据财政部公告"}}, _fresh_forecast(5), TODAY,
    )
    assert exempt["findings"] == []
    missing_reference = domain.assess({**base, "tax": {"status": "paid", "reference": ""}}, _fresh_forecast(5), TODAY)
    assert missing_reference["findings"][0]["code"] == "tax_missing_reference"


def test_amount_persisted_as_decimal_string(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-amount-alice") as alice:
        assert alice.post(ITEMS, json=_stock()).status_code == 201
        plain = alice.post(
            ITEMS,
            json={**_stock(), "sku": "CUP-350",
                  "tax": {"status": "paid", "amount": "100", "currency": "USD", "reference": "FIN-02"}},
        )
        assert plain.status_code == 201
        rows = {row["stock"]["sku"]: row for row in alice.get(ITEMS).json()}
        stored = rows["CUP-500"]["stock"]["tax"]["amount"]
        assert stored == "12.50"
        assert isinstance(stored, str)
        assert rows["CUP-350"]["stock"]["tax"]["amount"] == "100"


def test_amount_and_currency_required_as_pair(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-pair-alice") as alice:
        orphan_amount = alice.post(
            ITEMS, json={**_stock(), "sku": "CUP-A", "tax": {"status": "pending", "amount": "5.00"}})
        assert orphan_amount.status_code == 422
        assert orphan_amount.json()["error"]["code"] == "VALIDATION_ERROR"
        orphan_currency = alice.post(
            ITEMS, json={**_stock(), "sku": "CUP-B", "tax": {"status": "pending", "currency": "USD"}})
        assert orphan_currency.status_code == 422
        assert alice.post(ITEMS, json={**_stock(), "sku": "CUP-C", "tax": {"status": "pending"}}).status_code == 201
        assert len(alice.get(ITEMS).json()) == 1


def test_tax_status_accepts_three_states(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-status-alice") as alice:
        for index, status in enumerate(("paid", "pending", "not_applicable"), start=1):
            response = alice.post(
                ITEMS, json={**_stock(), "sku": f"STATE-{index}",
                             "tax": {"status": status, "reference": "FIN-X"}})
            assert response.status_code == 201, response.text
            assert response.json()["stock"]["tax"]["status"] == status
        default = alice.post(ITEMS, json={**_stock(), "sku": "STATE-0", "tax": {}})
        assert default.status_code == 201
        assert default.json()["stock"]["tax"]["status"] == "unknown"


def test_analyze_does_not_mutate_ledger(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-ledger-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        before = alice.get(ITEMS).json()
        assert before[0]["revision"] == 1
        for _ in range(2):
            assert alice.post(AGENT + item["id"] + "/analyze", json={"revision": 1}).status_code == 200
        assert alice.get(ITEMS).json() == before


def test_forecast_saved_and_kept_on_unrelated_patch(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-save-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        response = alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(14)})
        assert response.status_code == 200
        saved = response.json()
        assert saved["revision"] == 2
        assert saved["forecast"]["units_high"] == 150
        assert alice.get(ITEMS).json() == [saved]
        edited = alice.patch(ITEMS + "/" + item["id"], json={**_stock(), "product": "大容量保温杯", "revision": 2})
        assert edited.status_code == 200
        body = edited.json()
        assert body["revision"] == 3
        assert body["forecast"] == saved["forecast"]


def test_scope_change_clears_saved_forecast(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-scope-alice") as alice:
        first = alice.post(ITEMS, json=_stock()).json()
        assert alice.post(FORECAST + first["id"], json={"revision": 1, "sales": _series(14)}).status_code == 200
        moved = alice.patch(ITEMS + "/" + first["id"], json={**_stock(), "warehouse": "纽约仓", "revision": 2})
        assert moved.status_code == 200
        assert moved.json()["revision"] == 3
        assert moved.json()["forecast"] is None
        second = alice.post(ITEMS, json={**_stock(), "sku": "CUP-350"}).json()
        assert alice.post(FORECAST + second["id"], json={"revision": 1, "sales": _series(14)}).status_code == 200
        channel = alice.patch(
            ITEMS + "/" + second["id"], json={**_stock(), "sku": "CUP-350", "platform": "Temu", "revision": 2})
        assert channel.status_code == 200
        assert channel.json()["forecast"] is None


def test_all_horizons_supported(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-horizon-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        revision = 1
        for horizon, expected in ((30, 150), (60, 300), (90, 450)):
            response = alice.post(
                FORECAST + item["id"],
                json={"revision": revision, "sales": _series(14), "horizon_days": horizon},
            )
            assert response.status_code == 200, response.text
            revision += 1
            assert response.json()["revision"] == revision
            forecast = response.json()["forecast"]
            assert forecast["horizon_days"] == horizon
            assert forecast["units_low"] == expected
            assert forecast["units_high"] == expected


def test_ai_unavailable_falls_back_to_rules(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-ai-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        assert alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(14)}).status_code == 200
        baseline = alice.post(AGENT + item["id"] + "/analyze", json={"revision": 2, "use_ai": False}).json()
        monkeypatch.setattr(warehouse_v1.llm_config, "capability_ready", lambda *_: True)

        def broken(*_args, **_kwargs):
            raise RuntimeError("model unavailable")

        monkeypatch.setattr(warehouse_v1.warehouse_agent, "explain", broken)
        degraded = alice.post(AGENT + item["id"] + "/analyze", json={"revision": 2, "use_ai": True})
        assert degraded.status_code == 200
        body = degraded.json()
        assert body["ai_status"] == "unavailable"
        assert body["ai_summary"] is None
        assert body["findings"] == baseline["findings"]
        assert body["level"] == baseline["level"]
        assert body["coverage_days"] == baseline["coverage_days"]
        assert body["suggested_replenishment"] == baseline["suggested_replenishment"]


def test_ai_payload_excludes_sensitive_fields(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(warehouse_v1, "_today", lambda: TODAY)
    with _login("wh-privacy-alice") as alice:
        item = alice.post(ITEMS, json=_stock()).json()
        assert alice.post(FORECAST + item["id"], json={"revision": 1, "sales": _series(14)}).status_code == 200
        captured = {}

        def explain(assessment, _cfg):
            captured["payload"] = assessment
            return "整理后的行动优先级。"

        monkeypatch.setattr(warehouse_v1.llm_config, "capability_ready", lambda *_: True)
        monkeypatch.setattr(warehouse_v1.warehouse_agent, "explain", explain)
        response = alice.post(AGENT + item["id"] + "/analyze", json={"revision": 2, "use_ai": True})
        assert response.status_code == 200
        assert response.json()["ai_status"] == "available"
        payload = captured["payload"]
        assert set(payload) == {"level", "available", "coverage_days", "suggested_replenishment", "findings"}
        exported = json.dumps(payload, ensure_ascii=False)
        for secret in ("CUP-500", "洛杉矶仓", "FIN-01", "12.50", "Amazon", "美国"):
            assert secret not in exported
