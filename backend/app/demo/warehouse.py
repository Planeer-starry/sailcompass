"""Read-only warehouse fixtures for live presentations."""
from datetime import date, timedelta

from ..domain.sales_forecast import build_warehouse_forecast
from ..domain.warehouse_risk import WarehouseStock, WarehouseTax


def warehouse_demo(today: date) -> list[dict]:
    paid = WarehouseTax(status="paid", reference="DEMO-FIN-01")
    pending = WarehouseTax(
        status="pending", due_on=today + timedelta(days=3),
        amount="248.50", currency="USD", reference="DEMO-FIN-02",
    )
    cases = [
        ("demo-shortage", "缺货预警", "演示北美仓", "DEMO-CUP-500", "316 不锈钢保温杯", 36, 6, 10, 3, 5, paid),
        ("demo-overstock", "库存积压", "演示北美仓", "DEMO-STAND", "折叠手机支架", 282, 12, 14, 10, 3, paid),
        ("demo-tax-due", "税费将到期", "演示西部仓", "DEMO-HEADSET", "无线蓝牙耳机", 126, 6, 12, 8, 4, pending),
    ]
    rows = []
    for case_id, scenario, warehouse, sku, product, on_hand, reserved, lead, safety, daily, tax in cases:
        stock = WarehouseStock(
            warehouse=warehouse, sku=sku, product=product, market="美国", platform="Amazon",
            stock_as_of=today, on_hand=on_hand, reserved=reserved, lead_days=lead,
            safety_stock=safety, tax=tax,
        )
        history = [
            {"day": (today - timedelta(days=offset)).isoformat(), "units": daily}
            for offset in range(28, 0, -1)
        ]
        rows.append({
            "id": case_id, "scenario": scenario, "revision": 1, "stock": stock.model_dump(mode="json"),
            "forecast": build_warehouse_forecast(history, 30, today),
        })
    return rows
