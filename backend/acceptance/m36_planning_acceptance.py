"""M36 仓库补货规划真实验收脚本（docs/design/warehouse-planning-handoff.md）。

真实执行（不走 conftest，独立进程）：
- 启用账号系统 + 真实登录会话（HttpOnly Cookie）；
- demo 三 scenario 真实 HTTP 全通（eta-early / eta-late / promotion）；
- 真实流程链：创建 SKU + 销量预测 + 在途货件（available_on=12/14）→
  planning/preview → 缺货 12/12-13、缺口 10 件、损失 80 CAD → A/B 排序正确；
- 促销情景（12/9-11 日需求 8 件）→ 首次缺货提前至 12/10；
- 同步幂等重放（数量一致）与旧 revision 409；
- 库存池两渠道去重（总量 = 物理库存）。

业务「今天」冻结为 handoff 固定样例快照日 2026-12-05，保证验收数字可对照复核
（脚本仅 patch planning_api._today，其余全部走真实应用、路由与会话）。
运行：cd backend && python acceptance/m36_planning_acceptance.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ["SAILCOMPASS_ADMIN_PASSWORD"] = "m36-acceptance-admin"
os.environ["REPOSITORY_BACKEND"] = "memory"

from datetime import date, timedelta  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.api.v1 import warehouse_planning_v1 as planning_api  # noqa: E402

TODAY = date(2026, 12, 5)
planning_api._today = lambda: TODAY  # 验收锚定 handoff 固定样例快照日

ORIGIN = "http://testserver"
PLANNING = "/api/v1/warehouse/planning/preview"
SHIPMENTS = "/api/v1/warehouse/shipments"
POOLS = "/api/v1/warehouse/inventory-pools"
PROMOTIONS = "/api/v1/warehouse/promotion-events"
DEMO = "/api/v1/warehouse/demo/planning"
ITEMS = "/api/v1/warehouse/items"
FORECAST = "/api/v1/sales-forecasts/warehouse/"

results = []


def check(name, actual, expected):
    ok = actual == expected
    results.append((name, ok, actual if ok else f"{actual!r} != {expected!r}"))
    return ok


def main():
    # ---- 1. demo 三种 scenario（公开只读，无登录）----
    visitor = TestClient(app, base_url=ORIGIN)
    demo_late = visitor.get(DEMO, params={"scenario": "eta-late"}).json()
    a = next(item for item in demo_late["items"] if item["sku_id"] == "sku-a")
    b = next(item for item in demo_late["items"] if item["sku_id"] == "sku-b")
    check("demo eta-late: demo=true", demo_late["demo"], True)
    check("demo eta-late: as_of 固定样例", demo_late["as_of"], "2026-12-05T23:59:59-05:00")
    check("demo eta-late: A 首缺 12/12", a["first_stockout_on"], "2026-12-12")
    check("demo eta-late: A 缺 2 天 10 件", (a["stockout_days"], a["unmet_units"]), (2, 10))
    check("demo eta-late: A 损失 80 CAD", a["loss"]["amount"], "80.00")
    check("demo eta-late: A 最晚下单 12/02（已过）", a["latest_order_by"], "2026-12-02")
    check("demo eta-late: A 建议核对调拨", a["action"]["kind"], "review_transfer")
    check("demo eta-late: B 第 21 天首缺", b["first_stockout_on"], "2026-12-26")
    check("demo eta-late: A 优先（priority 1）", a["priority"], 1)

    demo_early = visitor.get(DEMO, params={"scenario": "eta-early"}).json()
    ea = next(item for item in demo_early["items"] if item["sku_id"] == "sku-a")
    check("demo eta-early: 无缺口", (ea["first_stockout_on"], ea["unmet_units"]), (None, 0))

    demo_promo = visitor.get(DEMO, params={"scenario": "promotion"}).json()
    pa = next(item for item in demo_promo["items"] if item["sku_id"] == "sku-a")
    check("demo promotion: 首缺提前至 12/10", pa["first_stockout_on"], "2026-12-10")
    check("demo promotion: 活动日需求 8 件",
          next(d for d in pa["daily"] if d["day"] == "2026-12-09")["demand"], 8)
    check("demo promotion: 常规方案对照 12/12",
          demo_promo["baseline_reference"]["sku-a"]["first_stockout_on"], "2026-12-12")

    # ---- 2. 真实流程链：创建 SKU + 预测 + 在途货件 → preview ----
    client = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    denied = client.post("/api/v1/auth/session",
                         json={"username": "m36-acceptance", "password": "m36-pass"})
    check("未注册账号登录被拒（真实登录链）", denied.status_code, 401)
    from app import auth
    auth.create_user("m36-acceptance", "m36-pass", role="user")
    login = client.post("/api/v1/auth/session",
                        json={"username": "m36-acceptance", "password": "m36-pass"})
    check("真实登录会话（HttpOnly Cookie）", login.status_code, 200)

    def create_sku(sku, units, on_hand):
        response = client.post(ITEMS, json={
            "warehouse": "加拿大仓", "sku": sku,
            "product": "316 保温杯" if sku == "sku-a" else "咖啡杯",
            "market": "加拿大", "platform": "Amazon", "stock_as_of": "2026-12-05",
            "on_hand": on_hand, "reserved": 0, "lead_days": 10, "safety_stock": 0,
            "tax": {"status": "paid", "reference": "FIN-M36"},
        })
        check(f"创建 SKU {sku}", response.status_code, 201)
        item_id = response.json()["id"]
        sales = [{"day": (date(2026, 12, 5) - timedelta(days=i)).isoformat(), "units": units}
                 for i in range(28, 0, -1)]
        forecast = client.post(f"{FORECAST}{item_id}", json={"revision": 1, "sales": sales})
        check(f"生成销量预测 {sku}", forecast.status_code, 200)
        return item_id

    create_sku("sku-a", 5, 30)
    create_sku("sku-b", 4, 80)

    shipment = client.put(SHIPMENTS + "/ship-a", json={
        "sku_id": "sku-a", "from_warehouse": "国内仓", "to_warehouse": "加拿大仓",
        "shipped_qty": 140, "received_qty": 0, "cancelled_qty": 0, "status": "in_transit",
        "eta_on": "2026-12-12", "available_on": "2026-12-14", "source": "erp-manual",
    })
    check("创建在途货件（available_on=12/14）", shipment.status_code, 200)

    contribution = {"sku-a": {"amount": "8.00", "currency": "CAD"}}
    preview = client.post(PLANNING, json={
        "sku_ids": ["sku-a", "sku-b"], "market": "加拿大", "platform": "Amazon",
        "horizon_days": 30, "demand_scenario": "baseline",
        "unit_contribution": contribution,
    })
    check("planning/preview 请求", preview.status_code, 200)
    plan = preview.json()
    a = next(item for item in plan["items"] if item["sku_id"] == "sku-a")
    b = next(item for item in plan["items"] if item["sku_id"] == "sku-b")
    check("preview: demo=false", plan["demo"], False)
    check("preview: 窗口 12/06-01/04", plan["window"], {"from": "2026-12-06", "to": "2027-01-04"})
    check("preview: A 缺货 12/12-13", (a["first_stockout_on"], a["stockout_days"]), ("2026-12-12", 2))
    check("preview: A 缺口 10 件", a["unmet_units"], 10)
    check("preview: 损失 = 10 × 8 = 80 CAD",
          (a["loss"]["amount"], a["loss"]["currency"]), ("80.00", "CAD"))
    check("preview: B 缺口保留、无净贡献 → amount null", b["loss"]["amount"], None)
    check("preview: A/B 排序正确", [item["sku_id"] for item in plan["items"]], ["sku-a", "sku-b"])
    check("preview: A action review_transfer", a["action"]["kind"], "review_transfer")
    check("preview: B action reorder（12/16 前下单）", b["action"]["kind"], "reorder")

    # ---- 3. 促销情景：活动窗口 → 首缺提前、备货提前 ----
    event = client.put(PROMOTIONS + "/evt-1211", json={
        "market": "加拿大", "platform": "Amazon", "sku_ids": ["sku-a"],
        "starts_on": "2026-12-09", "ends_on": "2026-12-11",
        "lead_time_days": 3, "demand_multiplier": "1.6",
    })
    check("登记促销活动", event.status_code, 200)
    promo = client.post(PLANNING, json={
        "sku_ids": ["sku-a", "sku-b"], "market": "加拿大", "platform": "Amazon",
        "horizon_days": 30, "demand_scenario": "promotion",
        "promotion_event_ids": ["evt-1211"], "unit_contribution": contribution,
    }).json()
    pa = next(item for item in promo["items"] if item["sku_id"] == "sku-a")
    pb = next(item for item in promo["items"] if item["sku_id"] == "sku-b")
    check("促销情景: A 首缺提前至 12/10", pa["first_stockout_on"], "2026-12-10")
    check("促销情景: 常规对照仍 12/12",
          promo["baseline_reference"]["sku-a"]["first_stockout_on"], "2026-12-12")
    check("促销情景: 倍率不泄漏到 B 款", pb["first_stockout_on"], "2026-12-26")

    # ---- 4. 同步幂等重放 + 旧 revision 409 ----
    replay = client.put(SHIPMENTS + "/ship-a", json={
        "sku_id": "sku-a", "from_warehouse": "国内仓", "to_warehouse": "加拿大仓",
        "shipped_qty": 140, "received_qty": 0, "cancelled_qty": 0, "status": "in_transit",
        "eta_on": "2026-12-12", "available_on": "2026-12-14", "source": "erp-manual",
        "revision": 1,
    })
    check("重放同步消息幂等（revision 不变）", replay.json()["shipment"]["revision"], 1)
    conflict = client.put(SHIPMENTS + "/ship-a", json={
        "sku_id": "sku-a", "from_warehouse": "国内仓", "to_warehouse": "加拿大仓",
        "shipped_qty": 140, "received_qty": 0, "cancelled_qty": 0, "status": "in_transit",
        "eta_on": "2026-12-12", "available_on": "2026-12-14", "source": "erp-late",
        "revision": 1,
    })
    check("内容变更 + 当前 revision → revision 递增",
          conflict.json().get("shipment", {}).get("revision"), 2)
    stale = client.put(SHIPMENTS + "/ship-a", json={
        "sku_id": "sku-a", "from_warehouse": "国内仓", "to_warehouse": "加拿大仓",
        "shipped_qty": 140, "received_qty": 0, "cancelled_qty": 0, "status": "in_transit",
        "eta_on": "2026-12-12", "available_on": "2026-12-14", "source": "erp", "revision": 1,
    })
    check("旧 revision → 409 WAREHOUSE_CONFLICT", stale.status_code, 409)

    # ---- 5. 库存池两渠道去重 ----
    from app.storage.repository import get_repository
    store = get_repository().planning
    owner = client.get("/api/v1/auth/session").json()["user"]["id"]
    for market, allocated in (("加拿大", 60), ("美国", None)):
        store.save_pool(owner, {
            "pool_id": "pool-overseas-1", "sku_id": "sku-a", "warehouse": "温哥华海外仓",
            "market": market, "platform": "Amazon", "actual_qty": 100, "reserved_qty": 0,
            "frozen_qty": 0, "available_qty": 90, "allocated_qty": allocated,
            "transfer_days": 4, "updated_at": "2026-12-05T08:00:00+08:00",
        })
    pools = client.get(POOLS, params={"sku_id": "sku-a"}).json()
    check("池去重: 总量 = 物理库存 100", pools["total"]["actual_qty"], 100)
    check("池去重: 两渠道引用", len(pools["pools"][0]["channels"]), 2)
    check("池去重: 未分配渠道标记待核对", pools["pending_check"], True)
    transferable = client.get(POOLS, params={"sku_id": "sku-a", "transferable_within_days": 7}).json()
    check("调拨时效 7 天内可发货池保留", len(transferable["pools"]), 1)

    # ---- 6. 跨账号隔离 ----

    other = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    auth.create_user("m36-other", "m36-pass", role="user")
    other.post("/api/v1/auth/session", json={"username": "m36-other", "password": "m36-pass"})
    check("跨账号: 他账号看不到货件", other.get(SHIPMENTS).json()["shipments"], [])
    other_plan = other.post(PLANNING, json={
        "sku_ids": ["sku-a"], "market": "加拿大", "platform": "Amazon", "horizon_days": 30,
    }).json()
    check("跨账号: 他账号 preview 按零可售无预测处理",
          other_plan["items"][0]["available_now"], 0)

    passed = sum(1 for _, ok, _ in results if ok)
    failed = [(name, detail) for name, ok, detail in results if not ok]
    print(f"\n===== M36 验收结果：{passed}/{len(results)} PASS =====")
    for name, ok, detail in results:
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f"  → {detail}"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())