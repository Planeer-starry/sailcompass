"""M36 答辩演示固定样例（handoff「答辩演示与验收」）。

固定样例锚定 2026-12-05 日终快照，数字与 handoff 一致：
- A 款 30 件可售 / 每天 5 件 / 140 件在途：eta-early（12/10 可售）无缺口；
  eta-late（12/14 可售）12/12-13 缺 10 件，单位净贡献 8 CAD → 损失 80 CAD；
- B 款 80 件 / 每天 4 件 → 第 21 天（12/26）首次缺口；两款的常规补货都需 10 天，
  因此同批规划里 A 款优先；
- promotion：12/9-11 A 款日需求调为 8 件（倍率 1.6）→ 晚到情景的首次缺货日
  前移至 12/10。

演示走与真实接口相同的 domain 计算逻辑（plan_sku / sort_plan_items），
数据固定并标注 demo: true，不为演示编造数据。
"""
from datetime import date, timedelta

DEMO_AS_OF = "2026-12-05T23:59:59-05:00"
DEMO_TODAY = date(2026, 12, 5)
DEMO_MARKET = "加拿大"
DEMO_PLATFORM = "Amazon"
DEMO_HORIZON = 30
DEMO_SCENARIOS = ("eta-early", "eta-late", "promotion")
DEMO_CONTRIBUTION_A = {"amount": "8.00", "currency": "CAD"}


def _history(daily: int) -> list[dict]:
    """28 天恒定日销量（趋势窗口完整，方向平稳、变化为 0）。"""
    return [
        {"day": (DEMO_TODAY - timedelta(days=offset)).isoformat(), "units": daily}
        for offset in range(28, 0, -1)
    ]


def planning_demo(scenario: str) -> dict:
    """返回演示输入；由 demo 路由交予 domain.plan_sku 计算（同一计算逻辑）。"""
    if scenario not in DEMO_SCENARIOS:
        raise ValueError(f"unsupported demo scenario: {scenario}")
    # eta-early：12/10 当天开售前可售 → 无缺口；eta-late / promotion：12/14 才可售
    available_on = date(2026, 12, 10) if scenario == "eta-early" else date(2026, 12, 14)
    promotions = (
        [{
            "event_id": "demo-evt-12-09",
            "market": DEMO_MARKET,
            "platform": DEMO_PLATFORM,
            "sku_ids": ["sku-a"],
            "starts_on": "2026-12-09",
            "ends_on": "2026-12-11",
            "lead_time_days": 3,
            "demand_multiplier": "1.6",
            "scenario": "promotion",
        }]
        if scenario == "promotion" else []
    )
    return {
        "today": DEMO_TODAY,
        "as_of": DEMO_AS_OF,
        "market": DEMO_MARKET,
        "platform": DEMO_PLATFORM,
        "horizon_days": DEMO_HORIZON,
        "demand_scenario": "promotion" if scenario == "promotion" else "baseline",
        "input_refs": {
            "inventory": "fixture-inventory-v1",
            "sales": "fixture-sales-v1",
            "shipments": "fixture-shipments-v1",
            "promotions": "fixture-promotions-v1" if scenario == "promotion" else None,
        },
        "skus": [
            {
                "sku_id": "sku-a",
                "available_now": 30,
                "daily_demand": "5",
                "lead_days": 10,
                "safety_stock": 0,
                "sales_history": _history(5),
                "incoming_batches": [{"available_on": available_on, "qty": 140}],
                "pending_without_date": 0,
                "pools": [],
                "contribution": dict(DEMO_CONTRIBUTION_A),
                "price": None,
            },
            {
                "sku_id": "sku-b",
                "available_now": 80,
                "daily_demand": "4",
                "lead_days": 10,
                "safety_stock": 0,
                "sales_history": _history(4),
                "incoming_batches": [],
                "pending_without_date": 0,
                "pools": [],
                "contribution": None,
                "price": None,
            },
        ],
        "promotions": promotions,
    }