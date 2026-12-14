"""M36 仓库补货规划接口测试（docs/design/warehouse-planning-handoff.md）。

覆盖任务书硬性要求：
- 在途：available_on 改早/改晚 → 缺货窗口变化；已收/待收不重复计入
- 多仓：同一池两渠道 → 总量等于物理库存；国内仓来不及调拨 → 不抵消缺口
- 优先级：A/B 排序正确；趋势：涨/平/跌/数据不足；损失：有净贡献 → 金额 / 没有 → null
- 促销：活动窗口 → 备货提前（含跨 SKU 倍率隔离回归）
- demo 三种 scenario；跨账号隔离 / 401 / 404
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.api.v1 import warehouse_planning_v1 as planning_api
from app.api.v1 import warehouse_v1 as warehouse_api
from app.domain import warehouse_planning as domain
from app.main import app
from app.storage.db import build_engine
from app.storage.repository import get_repository, SqlRepository, set_repository

ORIGIN = "http://testserver"
TODAY = date(2026, 12, 5)
PLANNING = "/api/v1/warehouse/planning/preview"
SHIPMENTS = "/api/v1/warehouse/shipments"
POOLS = "/api/v1/warehouse/inventory-pools"
PROMOTIONS = "/api/v1/warehouse/promotion-events"
DEMO_PLANNING = "/api/v1/warehouse/demo/planning"
ITEMS = "/api/v1/warehouse/items"
FORECAST = "/api/v1/sales-forecasts/warehouse/"


@pytest.fixture(autouse=True)
def _frozen_today(monkeypatch):
    """冻结业务「今天」为 2026-12-05（与 handoff 固定样例快照日一致）。"""
    monkeypatch.setattr(planning_api, "_today", lambda: TODAY)
    monkeypatch.setattr(warehouse_api, "_today", lambda: TODAY)


@pytest.fixture(autouse=True)
def _admin_env(monkeypatch):
    """启用账号系统（配置管理员密码），登录会话与跨账号隔离用例依赖此环境。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")


def _login(username, role="user"):
    auth.create_user(username, "test-password", role=role)
    client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    response = client.post("/api/v1/auth/session", json={"username": username, "password": "test-password"})
    assert response.status_code == 200, response.text
    return client


def _owner_id(client):
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _stock(sku="sku-a", market="加拿大", on_hand=30, reserved=0, lead=10, stock_as_of=TODAY):
    return {
        "warehouse": "加拿大仓", "sku": sku, "product": "保温杯", "market": market,
        "platform": "Amazon", "stock_as_of": stock_as_of.isoformat(), "on_hand": on_hand,
        "reserved": reserved, "lead_days": lead, "safety_stock": 0,
        "tax": {"status": "paid", "reference": "FIN-01"},
    }


def _sales(units=5, days=28):
    return [{"day": (TODAY - timedelta(days=i)).isoformat(), "units": units} for i in range(days, 0, -1)]


def _shipment(line_id="ship-a", sku="sku-a", shipped=140, received=0, cancelled=0,
              available_on=date(2026, 12, 14), eta=date(2026, 12, 12), revision=None,
              status="in_transit", to_warehouse="加拿大仓", from_warehouse="国内仓"):
    payload = {
        "sku_id": sku, "from_warehouse": from_warehouse, "to_warehouse": to_warehouse,
        "shipped_qty": shipped, "received_qty": received, "cancelled_qty": cancelled,
        "status": status,
        "eta_on": eta.isoformat() if eta else None,
        "available_on": available_on.isoformat() if available_on else None,
        "source": "erp",
    }
    if revision is not None:
        payload["revision"] = revision
    return payload


def _pool(pool_id="pool-a", sku="sku-a", market="加拿大", actual=100, available=90,
          allocated=None, transfer_days=None, warehouse="海外仓", platform="Amazon"):
    return {
        "pool_id": pool_id, "sku_id": sku, "warehouse": warehouse, "market": market,
        "platform": platform, "actual_qty": actual, "reserved_qty": 0, "frozen_qty": 0,
        "available_qty": available, "allocated_qty": allocated, "transfer_days": transfer_days,
        "updated_at": "2026-12-05T08:00:00+08:00",
    }


def _event(event_id="evt-1", skus=("sku-a",), starts=date(2026, 12, 9),
           ends=date(2026, 12, 11), multiplier="1.6", market="加拿大", revision=None):
    payload = {
        "market": market, "platform": "Amazon", "sku_ids": list(skus),
        "starts_on": starts.isoformat(), "ends_on": ends.isoformat(),
        "lead_time_days": 3, "demand_multiplier": multiplier,
    }
    if revision is not None:
        payload["revision"] = revision
    return payload


def _create_sku_with_forecast(client, sku="sku-a", units=5, on_hand=30, market="加拿大", with_forecast=True):
    """真实流程前置：POST items（建 SKU）→ POST forecast（销量预测，规划需求来源）。"""
    response = client.post(ITEMS, json=_stock(sku=sku, market=market, on_hand=on_hand))
    assert response.status_code == 201, response.text
    item_id = response.json()["id"]
    if not with_forecast:
        return item_id
    forecast = client.post(f"{FORECAST}{item_id}", json={"revision": 1, "sales": _sales(units)})
    assert forecast.status_code == 200, forecast.text
    return item_id


def _preview(client, **overrides):
    body = {
        "sku_ids": ["sku-a"], "market": "加拿大", "platform": "Amazon",
        "horizon_days": 30, "demand_scenario": "baseline",
    }
    body.update(overrides)
    return client.post(PLANNING, json=body)


def _item_by_sku(response, sku_id):
    return next(item for item in response.json()["items"] if item["sku_id"] == sku_id)


# ---------------------------------------------------------------------------
# 权限与隔离
# ---------------------------------------------------------------------------
def test_planning_endpoints_require_login_and_demo_is_public():
    with TestClient(app) as visitor:
        assert visitor.post(PLANNING, json={"sku_ids": ["sku-a"]}).status_code == 401
        assert visitor.get(SHIPMENTS).status_code == 401
        assert visitor.get(POOLS).status_code == 401
        assert visitor.get(PROMOTIONS).status_code == 401
        assert visitor.get(DEMO_PLANNING).status_code == 200


def test_planning_data_isolated_per_owner():
    with _login("m36-alice") as alice, _login("m36-bob") as bob:
        assert alice.post(ITEMS, json=_stock()).status_code == 201
        assert alice.put(SHIPMENTS + "/ship-a", json=_shipment()).status_code == 200
        bob_view = _preview(bob)
        assert bob_view.status_code == 200, bob_view.text
        item = bob_view.json()["items"][0]
        assert item["available_now"] == 0 and item["unmet_units"] == 0 and item["daily"] == []
        assert any("未找到 SKU sku-a" in note for note in item["limitations"])
        assert bob.get(SHIPMENTS).json()["shipments"] == []
        assert bob.get(POOLS).json()["pools"] == []
        assert alice.get(SHIPMENTS).json()["shipments"][0]["shipment_line_id"] == "ship-a"


def test_same_business_key_is_per_owner_not_global():
    """业务标识按账号隔离：B 新建同名货件行不影响 A 的记录；指定版本的 404 按各自账号判定。"""
    with _login("m36-carol") as carol, _login("m36-dave") as dave:
        assert carol.put(SHIPMENTS + "/ship-x", json=_shipment(line_id="ship-x", revision=None)).status_code == 200
        # dave 带版本更新一个自己账号不存在的业务标识 → 404（不可见记录）
        assert dave.put(SHIPMENTS + "/ship-x", json=_shipment(line_id="ship-x", revision=3)).status_code == 404
        # dave 不带版本新建同名行 → 各自独立
        assert dave.put(SHIPMENTS + "/ship-x", json=_shipment(line_id="ship-x", shipped=10, revision=None)).status_code == 200
        carol_row = carol.get(SHIPMENTS).json()["shipments"][0]
        dave_row = dave.get(SHIPMENTS).json()["shipments"][0]
        assert carol_row["shipped_qty"] == 140 and dave_row["shipped_qty"] == 10
        assert carol_row["revision"] == 1


# ---------------------------------------------------------------------------
# 在途货件行 upsert（幂等 / 乐观锁 / 校验 / 过滤）
# ---------------------------------------------------------------------------
def test_shipment_upsert_replay_is_idempotent_without_qty_stack():
    with _login("m36-ship") as client:
        first = client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None))
        assert first.status_code == 200, first.text
        row = first.json()["shipment"]
        assert row["revision"] == 1 and row["pending_qty"] == 140
        # 重放同一批同步消息（相同内容 + 相同 revision）：结果幂等，数量不叠加、版本不递增
        replay = client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=1))
        assert replay.status_code == 200
        assert replay.json()["shipment"]["revision"] == 1
        assert replay.json()["shipment"]["updated_at"] == row["updated_at"]
        assert len(client.get(SHIPMENTS).json()["shipments"]) == 1


def test_shipment_upsert_replace_bumps_revision_and_old_revision_conflicts():
    with _login("m36-ship") as client:
        client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None))
        # ETA 延期重传（内容变化）→ 替换，revision 递增
        changed = client.put(SHIPMENTS + "/ship-a", json=_shipment(available_on=date(2026, 12, 20), revision=1))
        assert changed.status_code == 200
        assert changed.json()["shipment"]["revision"] == 2
        assert changed.json()["shipment"]["available_on"] == "2026-12-20"
        # 旧 revision → 409 WAREHOUSE_CONFLICT
        conflict = client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=1))
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "WAREHOUSE_CONFLICT"
        # 已有行未带版本 → 409（无法判断乐观锁基线）
        assert client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None)).status_code == 409


def test_shipment_rejects_over_received_and_missing_row_404():
    with _login("m36-ship") as client:
        over = client.put(SHIPMENTS + "/ship-bad", json=_shipment(received=100, cancelled=60, revision=None))
        assert over.status_code == 422
        assert over.json()["error"]["code"] == "VALIDATION_ERROR"
        missing = client.put(SHIPMENTS + "/ship-none", json=_shipment(revision=1))
        assert missing.status_code == 404


def test_shipment_list_filters_and_pending_qty_view():
    with _login("m36-ship") as client:
        client.put(SHIPMENTS + "/s1", json=_shipment(line_id="s1", received=20))
        client.put(SHIPMENTS + "/s2", json=_shipment(line_id="s2", sku="sku-b",
                                                     to_warehouse="美国仓", status="completed",
                                                     available_on=date(2026, 12, 20)))
        rows = client.get(SHIPMENTS).json()["shipments"]
        assert [row["shipment_line_id"] for row in rows] == ["s1", "s2"]
        # 已收 / 待收不重复计入：视图 pending_qty = 发出 - 已收 - 取消
        assert rows[0]["pending_qty"] == 120
        assert rows[0]["shipped_qty"] == 140 and rows[0]["received_qty"] == 20
        assert client.get(SHIPMENTS, params={"sku_id": "sku-b"}).json()["shipments"][0]["shipment_line_id"] == "s2"
        assert client.get(SHIPMENTS, params={"to_warehouse": "加拿大仓"}).json()["shipments"][0]["shipment_line_id"] == "s1"
        assert client.get(SHIPMENTS, params={"status": "completed"}).json()["shipments"][0]["shipment_line_id"] == "s2"
        assert client.get(SHIPMENTS, params={"status": "cancelled"}).json()["shipments"] == []


# ---------------------------------------------------------------------------
# 多仓聚合：库存池去重与调拨时效
# ---------------------------------------------------------------------------
def test_pools_dedupe_two_channels_to_physical_total():
    with _login("m36-pool") as client:
        owner = _owner_id(client)
        store = get_repository().planning
        store.save_pool(owner, _pool(market="加拿大", allocated=60))
        store.save_pool(owner, _pool(market="美国", allocated=None))
        view = client.get(POOLS, params={"sku_id": "sku-a"})
        assert view.status_code == 200
        data = view.json()
        # 同一份实物库存被两个渠道引用：总量按池去重，等于物理库存
        assert data["total"] == {"pool_count": 1, "actual_qty": 100, "available_qty": 90}
        pool = data["pools"][0]
        assert len(pool["channels"]) == 2
        canada = next(ch for ch in pool["channels"] if ch["market"] == "加拿大")
        assert canada["allocated_qty"] == 60 and canada["pending_check"] is False
        us = next(ch for ch in pool["channels"] if ch["market"] == "美国")
        # 未明确分配 → 标记待核对，不把全部库存占给任一渠道
        assert us["allocated_qty"] is None and us["pending_check"] is True
        assert pool["unallocated"] is True and data["pending_check"] is True


def test_pools_filter_by_market_platform_and_transferable_days():
    with _login("m36-pool") as client:
        owner = _owner_id(client)

        store = get_repository().planning
        store.save_pool(owner, _pool(pool_id="pool-overseas", transfer_days=4))
        store.save_pool(owner, _pool(pool_id="pool-domestic", warehouse="国内仓", transfer_days=15))
        store.save_pool(owner, _pool(pool_id="pool-us", market="美国", transfer_days=2))
        view = client.get(POOLS, params={"market": "加拿大"})
        assert [pool["pool_id"] for pool in view.json()["pools"]] == ["pool-domestic", "pool-overseas"]
        overseas = next(pool for pool in view.json()["pools"] if pool["pool_id"] == "pool-overseas")
        assert overseas["earliest_transferable_on"] == (TODAY + timedelta(days=4)).isoformat()
        # 调拨时效筛选：国内仓 15 天来不及，7 天窗口内只剩海外仓可发货
        view = client.get(POOLS, params={"market": "加拿大", "transferable_within_days": 7})
        assert [pool["pool_id"] for pool in view.json()["pools"]] == ["pool-overseas"]
        assert client.get(POOLS, params={"platform": "TikTok"}).json()["pools"] == []


# ---------------------------------------------------------------------------
# 促销活动
# ---------------------------------------------------------------------------
def test_promotion_upsert_get_and_window_filter():
    with _login("m36-promo") as client:
        saved = client.put(PROMOTIONS + "/evt-1", json=_event(revision=None))
        assert saved.status_code == 200, saved.text
        row = saved.json()["event"]
        assert row["revision"] == 1 and row["sku_ids"] == ["sku-a"]
        rows = client.get(PROMOTIONS, params={"market": "加拿大"}).json()["events"]
        assert [item["event_id"] for item in rows] == ["evt-1"]
        assert client.get(PROMOTIONS, params={"sku_id": "sku-b"}).json()["events"] == []
        hit = client.get(PROMOTIONS, params={"from": "2026-12-10", "to": "2026-12-12"}).json()["events"]
        assert [item["event_id"] for item in hit] == ["evt-1"]
        miss = client.get(PROMOTIONS, params={"from": "2026-12-12"}).json()["events"]
        assert miss == []


def test_promotion_replay_idempotent_and_revision_conflict():
    with _login("m36-promo") as client:
        client.put(PROMOTIONS + "/evt-1", json=_event(revision=None))
        replay = client.put(PROMOTIONS + "/evt-1", json=_event(revision=1))
        assert replay.status_code == 200 and replay.json()["event"]["revision"] == 1
        changed = client.put(PROMOTIONS + "/evt-1", json=_event(multiplier="1.8", revision=1))
        assert changed.status_code == 200 and changed.json()["event"]["revision"] == 2
        assert client.put(PROMOTIONS + "/evt-1", json=_event(revision=1)).status_code == 409
        assert client.put(PROMOTIONS + "/evt-2", json=_event(revision=1)).status_code == 404


def test_promotion_validation_rejects_bad_period_and_zero_multiplier():
    with _login("m36-promo") as client:
        bad_period = client.put(PROMOTIONS + "/evt-1", json=_event(ends=date(2026, 12, 8), revision=None))
        assert bad_period.status_code == 422
        zero = client.put(PROMOTIONS + "/evt-1", json=_event(multiplier="0", revision=None))
        assert zero.status_code == 422


# ---------------------------------------------------------------------------
# 规划预览：真实流程（SKU + 在途货件 → 缺货窗口 / 损失 / 优先级）
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sql", [False, True])
def test_planning_eta_late_full_flow(sql, monkeypatch, tmp_path):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    if sql:
        engine = build_engine("sqlite:///" + (tmp_path / "m36.db").as_posix())
        set_repository(SqlRepository(engine))
    with _login(f"m36-flow-{'sql' if sql else 'mem'}") as client:
        _create_sku_with_forecast(client)
        assert client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None)).status_code == 200
        response = _preview(client, unit_contribution={"sku-a": {"amount": "8.00", "currency": "CAD"}})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["demo"] is False
        assert data["window"] == {"from": "2026-12-06", "to": "2027-01-04"}
        assert data["input_refs"]["sales"] == "2026-12-04"
        item = data["items"][0]
        assert item["priority"] == 1
        assert item["available_now"] == 30
        assert item["trend"]["direction"] == "flat"
        # available_on=12/14：12/12-13 缺口 10 件，损失 = 10 × 8 = 80 CAD
        assert item["first_stockout_on"] == "2026-12-12"
        assert item["stockout_days"] == 2
        assert item["unmet_units"] == 10
        assert item["loss"] == {"basis": "contribution_margin", "amount": "80.00", "currency": "CAD"}
        assert item["next_available_on"] == "2026-12-14"
        assert item["latest_order_by"] == "2026-12-02"
        assert item["action"]["kind"] == "review_transfer"
        assert item["suggested_qty"] == 0
        day_12 = next(day for day in item["daily"] if day["day"] == "2026-12-12")
        assert day_12 == {"day": "2026-12-12", "starting_available": 0, "incoming_available": 0,
                          "demand": 5, "ending_available": 0, "unmet_units": 5}
        assert next(day for day in item["daily"] if day["day"] == "2026-12-14")["incoming_available"] == 140


def test_planning_eta_early_removes_stockout_window():
    with _login("m36-early") as client:
        _create_sku_with_forecast(client)
        client.put(SHIPMENTS + "/ship-a", json=_shipment(available_on=date(2026, 12, 10), revision=None))
        item = _item_by_sku(_preview(client), "sku-a")
        # available_on 提前到 12/10：缺口消失，仅观察
        assert item["first_stockout_on"] is None and item["unmet_units"] == 0
        assert item["action"]["kind"] == "watch"
        assert item["next_available_on"] == "2026-12-10"
        assert any(day["incoming_available"] == 140 and day["day"] == "2026-12-10" for day in item["daily"])


def test_planning_priority_a_before_b():
    with _login("m36-prio") as client:
        _create_sku_with_forecast(client, sku="sku-a", units=5, on_hand=30)
        _create_sku_with_forecast(client, sku="sku-b", units=4, on_hand=80)
        client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None))
        response = _preview(client, sku_ids=["sku-a", "sku-b"])
        items = response.json()["items"]
        # A 常规补货已来不及（最晚下单 12/02 已过）→ 优先；B 最晚 12/16 尚可下单
        assert [(item["sku_id"], item["priority"]) for item in items] == [("sku-a", 1), ("sku-b", 2)]
        assert items[0]["action"]["kind"] == "review_transfer"
        assert items[1]["action"]["kind"] == "reorder"
        assert items[1]["first_stockout_on"] == "2026-12-26"
        assert items[1]["latest_order_by"] == "2026-12-16"


def test_planning_expedite_when_no_alternative_supply():
    """常规补货来不及且无在途、无可调池 → 建议加急（expedite）。"""
    with _login("m36-expedite") as client:
        _create_sku_with_forecast(client)
        item = _item_by_sku(_preview(client), "sku-a")
        assert item["action"]["kind"] == "expedite"
        assert item["latest_order_by"] == "2026-12-02"


def test_planning_promotion_scenario_pulls_stockout_forward():
    with _login("m36-promo-plan") as client:
        _create_sku_with_forecast(client)
        client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None))
        client.put(PROMOTIONS + "/evt-1", json=_event(revision=None))
        response = _preview(client, demand_scenario="promotion", promotion_event_ids=["evt-1"])
        item = _item_by_sku(response, "sku-a")
        # 活动日（12/9-11）需求 8 件：首次缺货提前至 12/10，备货截止倒推至 11/30
        assert item["first_stockout_on"] == "2026-12-10"
        assert next(day for day in item["daily"] if day["day"] == "2026-12-09")["demand"] == 8
        assert response.json()["baseline_reference"]["sku-a"]["first_stockout_on"] == "2026-12-12"
        assert response.json()["baseline_reference"]["sku-a"]["unmet_units"] == 10
        assert response.json()["scenario"] == "promotion"


def test_planning_multiplier_does_not_leak_across_skus():
    """回归：A 款的活动倍率不得影响 B 款推演（活动 sku_ids 未含 B）。"""
    with _login("m36-promo-leak") as client:
        _create_sku_with_forecast(client, sku="sku-a", units=5, on_hand=30)
        _create_sku_with_forecast(client, sku="sku-b", units=4, on_hand=80)
        client.put(PROMOTIONS + "/evt-1", json=_event(skus=("sku-a",), revision=None))
        response = _preview(client, sku_ids=["sku-a", "sku-b"], demand_scenario="promotion")
        a = _item_by_sku(response, "sku-a")
        b = _item_by_sku(response, "sku-b")
        assert a["first_stockout_on"] == "2026-12-10"
        # B 款无活动 → 仍按基线第 21 天（12/26）首缺
        assert b["first_stockout_on"] == "2026-12-26"


def test_planning_promotion_event_scope_is_validated():
    with _login("m36-promo-scope") as client:
        _create_sku_with_forecast(client)
        client.put(PROMOTIONS + "/evt-1", json=_event(market="美国", revision=None))
        bad = _preview(client, demand_scenario="promotion", promotion_event_ids=["nope"])
        assert bad.status_code == 400
        assert bad.json()["error"]["code"] == "VALIDATION_ERROR"
        assert "nope" in bad.json()["error"]["details"]["promotion_event_ids"]
        # 活动存在但不适用当前市场 → 同样拒绝（服务端核对适用范围）
        mismatch = _preview(client, demand_scenario="promotion", promotion_event_ids=["evt-1"])
        assert mismatch.status_code == 400


def test_planning_promotion_event_not_applicable_to_sku_is_flagged():
    """显式活动 id 存在且市场匹配，但 sku_ids 不含该 SKU → 跳过倍率并在 limitations 说明。"""
    with _login("m36-promo-skip") as client:
        _create_sku_with_forecast(client, sku="sku-a", units=5, on_hand=30)
        _create_sku_with_forecast(client, sku="sku-b", units=4, on_hand=80)
        client.put(PROMOTIONS + "/evt-1", json=_event(skus=("sku-a",), revision=None))
        response = _preview(client, sku_ids=["sku-a", "sku-b"], demand_scenario="promotion",
                            promotion_event_ids=["evt-1"])
        assert response.status_code == 200, response.text
        b = _item_by_sku(response, "sku-b")
        assert b["first_stockout_on"] == "2026-12-26"  # 未被 A 款活动倍率影响
        assert any("evt-1 不适用于 SKU sku-b" in note for note in b["limitations"])
        a = _item_by_sku(response, "sku-a")
        assert a["first_stockout_on"] == "2026-12-10"


def test_planning_received_qty_not_double_counted():
    with _login("m36-received") as client:
        _create_sku_with_forecast(client)
        client.put(SHIPMENTS + "/ship-a", json=_shipment(received=20, revision=None))
        item = _item_by_sku(_preview(client), "sku-a")
        # 在途 140 件中 20 件已签收：批次按待收 120 计入，不与已收重复
        assert next(day for day in item["daily"] if day["day"] == "2026-12-14")["incoming_available"] == 120
        assert item["unmet_units"] == 10


def test_planning_transfer_too_late_does_not_rescue_stockout():
    """国内仓 15 天调拨来不及覆盖 12/12 的缺口：不得抵消当日缺口（对照 eta-late 基线 unmet=10）。"""
    with _login("m36-transfer") as client:
        _create_sku_with_forecast(client)
        client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None))
        get_repository().planning.save_pool(_owner_id(client), _pool(transfer_days=15))
        response = _preview(client)
        item = _item_by_sku(response, "sku-a")
        assert item["unmet_units"] == 10 and item["first_stockout_on"] == "2026-12-12"
        pool = item["pools"][0]
        assert pool["earliest_transferable_on"] == (TODAY + timedelta(days=15)).isoformat()
        assert pool["transfer_days"] == 15
        # 池未明确分配渠道 → 待核对提示
        assert any("待核对" in note for note in item["limitations"])


def test_planning_pending_without_available_on_is_excluded_and_flagged():
    """缺预计可售日的在途列为待确认，未计入推演（不与 ETA 缺失的乐观假设混淆）。"""
    with _login("m36-nodates") as client:
        _create_sku_with_forecast(client)
        client.put(SHIPMENTS + "/ship-a",
                   json=_shipment(available_on=None, eta=None, revision=None))
        item = _item_by_sku(_preview(client), "sku-a")
        # 140 件不进入推演：缺口 = 无到货基线（30 件 12/11 用尽后每日 5 件）
        assert item["unmet_units"] == 120
        assert any("140 件在途缺预计可售日" in note for note in item["limitations"])


def test_planning_loss_null_without_contribution_and_price_shows_potential_revenue():
    with _login("m36-loss") as client:
        _create_sku_with_forecast(client)
        client.put(SHIPMENTS + "/ship-a", json=_shipment(revision=None))
        # 无净贡献 → 金额 null，缺口保留
        item = _item_by_sku(_preview(client), "sku-a")
        assert item["loss"] == {"basis": "contribution_margin", "amount": None, "currency": None}
        assert item["unmet_units"] == 10
        assert any("损失金额为 null" in note for note in item["limitations"])
        # 仅有售价 → 另示潜在销售额，并明确口径不同
        response = _preview(client, unit_price={"sku-a": {"amount": "25.00", "currency": "CAD"}})
        item = _item_by_sku(response, "sku-a")
        assert item["loss"]["amount"] is None
        assert item["potential_revenue"] == {"amount": "250.00", "currency": "CAD"}
        assert any("potential_revenue" in note and "口径" in note for note in item["limitations"])


def test_planning_without_forecast_flags_insufficient_and_ranks_last():
    with _login("m36-nofc") as client:
        _create_sku_with_forecast(client, sku="sku-a")
        _create_sku_with_forecast(client, sku="sku-b", with_forecast=False)
        response = _preview(client, sku_ids=["sku-a", "sku-b"])
        b = _item_by_sku(response, "sku-b")
        assert b["trend"]["direction"] == "insufficient_data" and b["daily"] == []
        assert b["first_stockout_on"] is None and b["latest_order_by"] is None
        assert any("缺少可用的日销量预测" in note for note in b["limitations"])
        # 有缺口数据的 A 排在无数据 B 之前
        assert [item["priority"] for item in response.json()["items"]] == [1, 2]


def test_planning_request_validation():
    with _login("m36-valid") as client:
        assert _preview(client, sku_ids=[]).status_code == 422
        assert _preview(client, horizon_days=0).status_code == 422
        assert _preview(client, horizon_days=91).status_code == 422
        assert _preview(client, demand_scenario="promo").status_code == 422
        assert _preview(client).status_code == 200


# ---------------------------------------------------------------------------
# 销售趋势（domain 纯函数：涨 / 平 / 跌 / 数据不足 / 零基数 / 标记）
# ---------------------------------------------------------------------------
def _hist(units_fn, days=14):
    return [{"day": (TODAY - timedelta(days=i)).isoformat(), "units": units_fn(i)} for i in range(days, 0, -1)]


@pytest.mark.parametrize("units_fn,expected", [
    (lambda i: 6 if i <= 7 else 5, "rising"),      # 近 7 日 20% 上涨
    (lambda i: 4 if i <= 7 else 5, "falling"),     # 近 7 日 20% 下跌
    (lambda i: 5, "flat"),                          # 恒定，变化 0
    (lambda i: 6 if i in (1, 2, 3) else 5, "flat"),  # +8.6%，未过 ±10% 阈值
    (lambda i: 6 if i in (1, 2, 3, 4) else 5, "rising"),  # +11.4%，刚过阈值
    (lambda i: 5 if i != 7 else None, "insufficient_data"),  # 缺天不外推
])
def test_sales_trend_directions(units_fn, expected):
    sales = [row for row in _hist(units_fn) if row["units"] is not None]
    trend = domain.sales_trend(sales, TODAY)
    assert trend["direction"] == expected
    assert trend["threshold"] == 0.1


def test_sales_trend_zero_previous_window_returns_null_change():
    trend = domain.sales_trend(_hist(lambda i: 0), TODAY)
    assert trend["direction"] == "insufficient_data"
    assert trend["change_pct"] is None and trend["previous_avg"] == 0.0
    assert any("零基数" in note for note in trend["notes"])


def test_sales_trend_notes_flag_zero_days_and_promotion_days():
    # 零销量日（漏报 / 历史断货）→ 明确说明；两窗口各含一个零日，方向仍平稳
    trend = domain.sales_trend(_hist(lambda i: 0 if i in (5, 12) else 5), TODAY)
    assert trend["direction"] == "flat"
    assert any("零销量日" in note for note in trend["notes"])
    # 与对照窗口相交的促销日 → 样本可能偏高
    windows = [(TODAY - timedelta(days=5), TODAY - timedelta(days=1))]
    trend = domain.sales_trend(_hist(lambda i: 5), TODAY, promotion_windows=windows)
    assert any("促销日" in note for note in trend["notes"])


# ---------------------------------------------------------------------------
# 断货损失（domain）：有净贡献 → 金额；没有 → null；不同币种分别展示
# ---------------------------------------------------------------------------
def test_estimate_loss_contribution_and_null_and_potential_revenue():
    loss, potential = domain.estimate_loss(10, {"amount": "8.00", "currency": "CAD"})
    assert loss == {"basis": "contribution_margin", "amount": "80.00", "currency": "CAD"}
    assert potential is None
    loss, potential = domain.estimate_loss(10, None, {"amount": "25.00", "currency": "CAD"})
    assert loss["amount"] is None and potential == {"amount": "250.00", "currency": "CAD"}
    # 无缺口且有净贡献 → 0.00（算过、无损失）；无缺口无贡献 → null
    loss, _ = domain.estimate_loss(0, {"amount": "8.00", "currency": "CAD"})
    assert loss["amount"] == "0.00"
    loss, potential = domain.estimate_loss(0, None, {"amount": "25.00", "currency": "USD"})
    assert loss["amount"] is None and potential is None


def test_estimate_loss_per_sku_currencies_are_kept_separate():
    cad, _ = domain.estimate_loss(5, {"amount": "8.00", "currency": "CAD"})
    usd, _ = domain.estimate_loss(5, {"amount": "6.00", "currency": "USD"})
    assert cad["currency"] == "CAD" and cad["amount"] == "40.00"
    assert usd["currency"] == "USD" and usd["amount"] == "30.00"


# ---------------------------------------------------------------------------
# 逐日推演口径（domain）：日末最低 0、缺口不跨日积压
# ---------------------------------------------------------------------------
def test_simulate_days_floor_zero_and_no_carryover():
    sim = domain.simulate_days(TODAY, 3, Decimal("5"), 3, [])
    assert [day["ending_available"] for day in sim["daily"]] == [0, 0, 0]
    assert [day["starting_available"] for day in sim["daily"]] == [3, 0, 0]
    assert [day["unmet_units"] for day in sim["daily"]] == [2, 5, 5]
    assert sim["first_stockout_on"] == (TODAY + timedelta(days=1)).isoformat()
    assert sim["stockout_days"] == 3 and sim["unmet_units"] == 12


def test_simulate_days_early_arrival_rescues_stockout():
    """早于缺货日的到货能救：available_on 进入推演（handoff P0-1）。"""
    sim = domain.simulate_days(TODAY, 10, Decimal("5"), 5,
                               [{"available_on": TODAY + timedelta(days=2), "qty": 20}])
    assert sim["first_stockout_on"] is None and sim["unmet_units"] == 0


# ---------------------------------------------------------------------------
# 演示入口（答辩用，公开只读、固定样例、同一计算逻辑）
# ---------------------------------------------------------------------------
def test_demo_planning_eta_late_matches_fixture_numbers():
    with TestClient(app) as visitor:
        response = visitor.get(DEMO_PLANNING, params={"scenario": "eta-late"})
        assert response.status_code == 200
        data = response.json()
        assert data["demo"] is True
        assert data["scenario"] == "eta-late"
        assert data["as_of"] == "2026-12-05T23:59:59-05:00"
        assert data["window"] == {"from": "2026-12-06", "to": "2027-01-04"}
        assert data["input_refs"] == {"inventory": "fixture-inventory-v1", "sales": "fixture-sales-v1",
                                      "shipments": "fixture-shipments-v1", "promotions": None}
        a = _item_by_sku(response, "sku-a")
        assert a["priority"] == 1 and a["first_stockout_on"] == "2026-12-12"
        assert a["stockout_days"] == 2 and a["unmet_units"] == 10
        assert a["loss"] == {"basis": "contribution_margin", "amount": "80.00", "currency": "CAD"}
        assert a["latest_order_by"] == "2026-12-02"
        assert a["action"]["kind"] == "review_transfer"
        assert a["trend"] == {"direction": "flat", "change_pct": 0.0, "recent_avg": 5.0,
                              "previous_avg": 5.0, "threshold": 0.1,
                              "notes": ["对照窗口完整，未发现零销量日或促销异常。"]}
        b = _item_by_sku(response, "sku-b")
        assert b["priority"] == 2 and b["first_stockout_on"] == "2026-12-26"
        assert b["loss"]["amount"] is None


def test_demo_planning_eta_early_and_promotion_scenarios():
    with TestClient(app) as visitor:
        early = visitor.get(DEMO_PLANNING, params={"scenario": "eta-early"}).json()

        a = next(item for item in early["items"] if item["sku_id"] == "sku-a")
        assert a["first_stockout_on"] is None and a["action"]["kind"] == "watch"
        assert a["next_available_on"] == "2026-12-10"
        assert next(item for item in early["items"] if item["sku_id"] == "sku-b")["priority"] == 1

        promo = visitor.get(DEMO_PLANNING, params={"scenario": "promotion"}).json()
        assert promo["input_refs"]["promotions"] == "fixture-promotions-v1"
        pa = next(item for item in promo["items"] if item["sku_id"] == "sku-a")
        assert pa["first_stockout_on"] == "2026-12-10"
        assert next(day for day in pa["daily"] if day["day"] == "2026-12-09")["demand"] == 8
        assert promo["baseline_reference"]["sku-a"]["first_stockout_on"] == "2026-12-12"
        pb = next(item for item in promo["items"] if item["sku_id"] == "sku-b")
        assert pb["first_stockout_on"] == "2026-12-26"


def test_demo_planning_rejects_unknown_scenario():
    with TestClient(app) as visitor:
        response = visitor.get(DEMO_PLANNING, params={"scenario": "eta-now"})
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"
        assert visitor.get(DEMO_PLANNING).json()["scenario"] == "eta-late"
