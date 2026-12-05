"""M36 仓库补货规划：在途、库存池、趋势、损失与多 SKU 优先级的纯计算域。

契约来源：docs/design/warehouse-planning-handoff.md。本模块只做确定性计算，
无 IO、无打印；排序、数量与金额全部在此推导，便于用固定样例复核。

逐日推演口径（handoff「需求、到货和缺口」）：
- 盘点日次日起算第 1 天；每天依次计入当日可售的已确认到货、应用所选需求情景、
  消耗可售库存，再记录无法满足的件数；
- 日末可售最低为 0，缺口按未成交口径另计、不跨日积压；
- 促销倍率仅 demand_scenario="promotion" 时应用（handoff P1-3）。

排序口径（handoff P0-3）：已缺货或常规补货来不及的 SKU 优先，其次按最晚下单日
升序，再按预计缺口降序；priority（1 最高）由本模块回填。
"""
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .warehouse_risk import Revision, Units, WarehousePayload

# ---------------------------------------------------------------------------
# 口径常量（后端配置记录处；handoff「数据与计算约定」第 2 节）
# ---------------------------------------------------------------------------
TREND_WINDOW_DAYS = 7
TREND_FLAT_THRESHOLD = Decimal("0.10")  # 平稳阈值 ±10%，响应 threshold 字段回显口径
MONEY_PATTERN = r"^\d{1,10}(\.\d{1,2})?$"
CURRENCY_PATTERN = r"^[A-Z]{3}$"
MULTIPLIER_PATTERN = r"^\d{1,3}(\.\d{1,4})?$"
SHIPMENT_STATUSES = ("in_transit", "receiving", "completed", "cancelled")
INCOMING_STATUSES = ("in_transit", "receiving")  # 只有未完成批次进入逐日推演
PLANNING_HORIZON_LIMIT = 90
PLANNING_SKU_LIMIT = 20
SAFETY_TARGET_DAYS = 14  # 建议补货量覆盖「补货周期 + 14 天」目标库存周期

SHIPMENT_CONTENT_FIELDS = (
    "sku_id", "from_warehouse", "to_warehouse", "shipped_qty", "received_qty",
    "cancelled_qty", "status", "eta_on", "available_on", "source",
)
PROMOTION_CONTENT_FIELDS = (
    "market", "platform", "sku_ids", "starts_on", "ends_on",
    "lead_time_days", "demand_multiplier", "scenario",
)


class MoneyValue(WarehousePayload):
    """十进制金额 + ISO 币种代码（handoff：金额使用十进制字符串和 ISO 币种代码）。"""

    amount: Annotated[str, Field(pattern=MONEY_PATTERN)]
    currency: Annotated[str, Field(pattern=CURRENCY_PATTERN)]


class ShipmentLineUpsert(WarehousePayload):
    """在途货件行 upsert 载荷（业务标识在路径上；revision 为乐观锁）。

    重复同步按业务字段幂等：内容一致且版本匹配时结果不变、不叠加数量（handoff
    「来源、同步和人工确认」：相同货件重传可以更新 ETA，但不会叠加数量）。
    """

    sku_id: str = Field(min_length=1, max_length=80)
    from_warehouse: str = Field(min_length=1, max_length=80)
    to_warehouse: str = Field(min_length=1, max_length=80)
    shipped_qty: Units
    received_qty: Units = 0
    cancelled_qty: Units = 0
    status: Literal["in_transit", "receiving", "completed", "cancelled"] = "in_transit"
    eta_on: date | None = None
    available_on: date | None = None
    source: str = Field(default="", max_length=80)
    revision: Revision | None = None

    @model_validator(mode="after")
    def check_quantities(self):
        if self.received_qty + self.cancelled_qty > self.shipped_qty:
            raise ValueError("已收与取消数量之和不能超过发出数量")
        return self

    def pending_qty(self) -> int:
        """待收 = 发出 - 已收 - 取消（handoff「仓位、库存池和在途」）。"""
        return self.shipped_qty - self.received_qty - self.cancelled_qty


class InventoryPoolEntry(WarehousePayload):
    """库存池行：同一 pool_id 代表同一份实物库存，行按渠道（market/platform）引用。

    多渠道引用同一池时，汇总按池去重（同一池的量只计一次），单渠道可用量按
    allocated_qty 配额；未明确分配时标记待核对，避免每个渠道都占用全部库存。
    """

    pool_id: str = Field(min_length=1, max_length=80)
    sku_id: str = Field(min_length=1, max_length=80)
    warehouse: str = Field(min_length=1, max_length=80)
    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    actual_qty: Units
    reserved_qty: Units = 0
    frozen_qty: Units = 0
    available_qty: Units = 0
    allocated_qty: Units | None = None
    transfer_days: Annotated[int, Field(strict=True, ge=1, le=365)] | None = None
    updated_at: str = Field(default="", max_length=40)

    @model_validator(mode="after")
    def check_quantities(self):
        if self.reserved_qty + self.frozen_qty > self.actual_qty:
            raise ValueError("预留与冻结数量之和不能超过账面库存")
        if self.available_qty > self.actual_qty:
            raise ValueError("可售数量不能超过账面库存")
        return self


class PromotionEventUpsert(WarehousePayload):
    """促销活动登记（handoff P1-3）：活动日需求倍率进入逐日推演，倒推最晚备货时间。"""

    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    sku_ids: list[str] = Field(min_length=1, max_length=50)
    starts_on: date
    ends_on: date
    lead_time_days: Annotated[int, Field(strict=True, ge=0, le=365)] = 0
    demand_multiplier: Annotated[str, Field(pattern=MULTIPLIER_PATTERN)]
    scenario: Literal["promotion"] = "promotion"
    revision: Revision | None = None

    @model_validator(mode="after")
    def check_period(self):
        if self.ends_on < self.starts_on:
            raise ValueError("活动结束日不能早于开始日")
        if Decimal(self.demand_multiplier) <= 0:
            raise ValueError("需求倍率必须大于 0")
        return self


class PlanningPreviewRequest(WarehousePayload):
    """POST /api/v1/warehouse/planning/preview 请求（handoff「预留接口」）。

    promotion_event_ids 为 None 表示使用该 SKU 全部适用活动；显式空列表表示
    不应用任何活动（promotion 情景下即无倍率）。
    """

    sku_ids: list[str] = Field(min_length=1, max_length=PLANNING_SKU_LIMIT)
    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    horizon_days: Annotated[int, Field(strict=True, ge=1, le=PLANNING_HORIZON_LIMIT)] = 30
    demand_scenario: Literal["baseline", "promotion"] = "baseline"
    promotion_event_ids: list[str] | None = None
    unit_contribution: dict[str, MoneyValue] = Field(default_factory=dict)
    unit_price: dict[str, MoneyValue] = Field(default_factory=dict)


def _ceil(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def _money(amount: Decimal) -> str:
    return format(amount.quantize(Decimal("0.01")), "f")


# ---------------------------------------------------------------------------
# 逐日推演
# ---------------------------------------------------------------------------
def simulate_days(
    as_of: date,
    starting_available: int,
    daily_demand: Decimal,
    horizon_days: int,
    incoming: list[dict],
    promotion_multipliers: dict[date, Decimal] | None = None,
) -> dict:
    """逐日推演（纯函数）。

    - incoming: [{"available_on": date, "qty": int}]，已确认到货按 available_on
      进入推演（早于缺货日的到货能救，handoff P0-1）；
    - promotion_multipliers: 活动日 → 需求倍率，仅由调用方在 promotion 情景传入；
    - 每天顺序：加当日可售到货 → 计算需求（活动日乘倍率，件数向上取整）→ 消耗 →
      日末可售最低 0，缺口另计且不跨日积压。
    """
    by_day: dict[date, int] = {}
    for batch in incoming:
        qty = int(batch["qty"])
        if qty > 0:
            by_day[batch["available_on"]] = by_day.get(batch["available_on"], 0) + qty
    available = int(starting_available)
    daily: list[dict] = []
    first_stockout_on: date | None = None
    stockout_days = 0
    unmet_units = 0
    for offset in range(1, horizon_days + 1):
        day = as_of + timedelta(days=offset)
        incoming_qty = by_day.pop(day, 0)
        starting = available
        available += incoming_qty
        rate = daily_demand
        if promotion_multipliers:
            rate = rate * promotion_multipliers.get(day, Decimal(1))
        demand_qty = _ceil(rate)
        unmet = max(0, demand_qty - available)
        available = max(0, available - demand_qty)
        daily.append({
            "day": day.isoformat(),
            "starting_available": starting,
            "incoming_available": incoming_qty,
            "demand": demand_qty,
            "ending_available": available,
            "unmet_units": unmet,
        })
        if unmet > 0:
            stockout_days += 1
            unmet_units += unmet
            if first_stockout_on is None:
                first_stockout_on = day
    return {
        "daily": daily,
        "first_stockout_on": first_stockout_on.isoformat() if first_stockout_on else None,
        "stockout_days": stockout_days,
        "unmet_units": unmet_units,
    }


# ---------------------------------------------------------------------------
# 销售趋势（P1-1）
# ---------------------------------------------------------------------------
def _trend_result(direction, change_pct, recent_avg, previous_avg, threshold, notes) -> dict:
    return {
        "direction": direction,
        "change_pct": change_pct,
        "recent_avg": round(recent_avg, 2) if recent_avg is not None else None,
        "previous_avg": round(previous_avg, 2) if previous_avg is not None else None,
        "threshold": float(threshold),
        "notes": notes,
    }


def sales_trend(
    sales: list[dict],
    today: date,
    threshold: Decimal = TREND_FLAT_THRESHOLD,
    promotion_windows: list[tuple[date, date]] | None = None,
) -> dict:
    """比较最近两个完整 7 日段平均日销量（锚定样本内最新一天，保证窗口完整）。

    - 任一窗口缺天 → insufficient_data（不外推，handoff：缺天优先解释样本变化）；
    - 上一窗口均量为 0 → change_pct 返回 null，以文字标记零基数；
    - 阈值 ±10% 由后端配置（TREND_FLAT_THRESHOLD），响应 threshold 回显口径；
    - 历史断货/漏报（窗口内零销量日）与促销日（与窗口相交的活动）在 notes 说明。
    """
    units_by_day: dict[date, int] = {}
    for row in sales or []:
        units_by_day[date.fromisoformat(row["day"])] = int(row["units"])
    if not units_by_day:
        return _trend_result("insufficient_data", None, None, None, threshold,
                             ["缺少销量样本，趋势无法判定。"])
    anchor = max(units_by_day)
    recent_days = [anchor - timedelta(days=offset) for offset in range(TREND_WINDOW_DAYS - 1, -1, -1)]
    previous_days = [
        anchor - timedelta(days=offset)
        for offset in range(2 * TREND_WINDOW_DAYS - 1, TREND_WINDOW_DAYS - 1, -1)
    ]
    missing = [day for day in recent_days + previous_days if day not in units_by_day]
    if missing:
        return _trend_result("insufficient_data", None, None, None, threshold, [
            f"对照窗口缺 {len(missing)} 天销量样本（最早缺 {min(missing).isoformat()}），趋势不可判定。",
        ])
    recent_avg = Decimal(sum(units_by_day[day] for day in recent_days)) / TREND_WINDOW_DAYS
    previous_avg = Decimal(sum(units_by_day[day] for day in previous_days)) / TREND_WINDOW_DAYS
    notes = []
    zero_days = [day for day in recent_days + previous_days if units_by_day[day] == 0]
    if zero_days:
        notes.append(
            f"对照窗口含 {len(zero_days)} 个零销量日（最早 {min(zero_days).isoformat()}），"
            "可能为漏报或历史断货，请核对后再解释趋势。"
        )
    window_start = previous_days[0]
    for start, end in promotion_windows or []:
        if start <= anchor and end >= window_start:
            notes.append(
                f"对照窗口含促销日（{start.isoformat()} 至 {end.isoformat()}），样本可能偏高。"
            )
    if previous_avg == 0:
        notes.append("上一窗口平均日销量为 0，增长率按零基数处理，change_pct 返回 null。")
        return _trend_result("insufficient_data", None, float(recent_avg), 0.0, threshold, notes)
    change = (recent_avg - previous_avg) / previous_avg
    if change > threshold:
        direction = "rising"
    elif change < -threshold:
        direction = "falling"
    else:
        direction = "flat"
    if not notes:
        notes = ["对照窗口完整，未发现零销量日或促销异常。"]
    return _trend_result(direction, float(round(change * 100, 1)),
                         float(recent_avg), float(previous_avg), threshold, notes)


# ---------------------------------------------------------------------------
# 断货损失（P1-2）
# ---------------------------------------------------------------------------
def estimate_loss(unmet_units: int, contribution: dict | None = None, price: dict | None = None):
    """断货损失：Σ缺口件数 × 单位净贡献；缺净贡献 amount=null，缺口保留。

    返回 (loss, potential_revenue)：仅有售价时 potential_revenue 为潜在销售额口径，
    与净贡献损失口径不同，由调用方在 limitations 说明。
    """
    loss = {"basis": "contribution_margin", "amount": None, "currency": None}
    potential = None
    if contribution is not None:
        amount = Decimal(contribution["amount"]) * unmet_units
        loss = {
            "basis": "contribution_margin",
            "amount": _money(amount),
            "currency": contribution["currency"],
        }
    elif price is not None and unmet_units > 0:
        amount = Decimal(price["amount"]) * unmet_units
        potential = {"amount": _money(amount), "currency": price["currency"]}
    return loss, potential


# ---------------------------------------------------------------------------
# 单 SKU 规划项（P0-1 / P0-3 / P1）
# ---------------------------------------------------------------------------
def _suggested_qty(daily_demand, lead_days, safety_stock, available_now, total_incoming):
    """建议补货量：覆盖「补货周期 + 14 天」目标库存周期，扣除当前可售与全部待收。"""
    if daily_demand is None or lead_days is None:
        return None
    target = _ceil(daily_demand * (lead_days + SAFETY_TARGET_DAYS)) + int(safety_stock)
    return max(0, target - int(available_now) - int(total_incoming))


def _decide_action(as_of, first_stockout, latest_order_by, has_incoming, has_pools, daily_demand):
    """action.kind：补货 reorder / 调拨 review_transfer / 加急 expedite / 观察 watch。"""
    if daily_demand is None:
        return {"kind": "watch", "reason": "缺少日销量预测，先补齐数据后再评估补货动作。"}
    if first_stockout is None:
        return {"kind": "watch", "reason": "推演窗口内没有预计缺口，保持观察。"}
    if latest_order_by is None:
        return {"kind": "watch", "reason": "缺少补货周期，无法倒推最晚下单日，请核对补货参数。"}
    if latest_order_by >= as_of:
        return {"kind": "reorder", "reason": f"常规补货仍可赶上，最晚 {latest_order_by.isoformat()} 下单。"}
    if has_incoming or has_pools:
        return {"kind": "review_transfer",
                "reason": "常规补货已赶不上预计缺货日，先查可提前到货的调拨或在途加急。"}
    return {"kind": "expedite", "reason": "常规补货与调拨都赶不上预计缺货日，需加急采购或在途加急。"}


def plan_sku(
    *,
    sku_id: str,
    as_of: date,
    available_now: int,
    daily_demand: Decimal | None,
    lead_days: int | None,
    safety_stock: int = 0,
    sales_history: list | None = None,
    incoming_batches: list[dict] | None = None,
    pending_without_date: int = 0,
    pools: list[dict] | None = None,
    promotion_multipliers: dict[date, Decimal] | None = None,
    apply_promotions: bool = False,
    promotion_windows: list[tuple[date, date]] | None = None,
    horizon_days: int = 30,
    contribution: dict | None = None,
    price: dict | None = None,
) -> dict:
    """单个 SKU 的规划项（handoff 响应字段；日期一律 ISO 字符串）。"""
    limitations: list[str] = []
    incoming = list(incoming_batches or [])
    pools = list(pools or [])

    if sales_history:
        trend = sales_trend(sales_history, as_of, promotion_windows=promotion_windows or [])
        if trend["direction"] == "insufficient_data":
            limitations.append("销量样本未覆盖完整对照窗口，趋势按数据不足处理。")
    else:
        trend = _trend_result("insufficient_data", None, None, None, TREND_FLAT_THRESHOLD,
                              ["缺少销量历史，趋势无法判定。"])
        limitations.append("缺少销量历史，趋势无法判定。")

    if daily_demand is None:
        limitations.append("缺少可用的日销量预测，无法推演缺货窗口，请先生成或补录销量预测。")
        sim = {"daily": [], "first_stockout_on": None, "stockout_days": 0, "unmet_units": 0}
    else:
        sim = simulate_days(
            as_of, available_now, daily_demand, horizon_days, incoming,
            promotion_multipliers=promotion_multipliers if apply_promotions else None,
        )

    if pending_without_date > 0:
        limitations.append(f"{pending_without_date} 件在途缺预计可售日，列为待确认，未计入推演。")

    future = [batch["available_on"] for batch in incoming if batch["available_on"] > as_of]
    next_available_on = min(future).isoformat() if future else None

    first_stockout = date.fromisoformat(sim["first_stockout_on"]) if sim["first_stockout_on"] else None
    latest_order_by: date | None = None
    if first_stockout is not None:
        if lead_days:
            latest_order_by = first_stockout - timedelta(days=lead_days)
        else:
            limitations.append("缺少补货周期，无法倒推最晚下单日。")

    loss, potential = estimate_loss(sim["unmet_units"], contribution=contribution, price=price)
    if potential is not None:
        limitations.append("仅提供售价，potential_revenue 为潜在销售额口径，与净贡献损失口径不同。")
    if sim["unmet_units"] > 0 and contribution is None:
        limitations.append("缺少经确认的单位净贡献，损失金额为 null，仅保留缺口件数。")

    # 各仓可售与可调明细（国内仓按到目标市场的天数筛可发货，handoff P0-2）
    pool_view = []
    for pool in pools:
        transfer_days = pool.get("transfer_days")
        pool_view.append({
            "pool_id": pool["pool_id"],
            "warehouse": pool["warehouse"],
            "available_qty": pool["available_qty"],
            "allocated_qty": pool.get("allocated_qty"),
            "transfer_days": transfer_days,
            "earliest_transferable_on": (
                as_of + timedelta(days=transfer_days)
            ).isoformat() if transfer_days else None,
        })
    if any(pool.get("pending_check") for pool in pools):
        limitations.append("库存池存在未明确分配的渠道引用，单渠道可用量待核对。")

    action = _decide_action(
        as_of, first_stockout, latest_order_by, bool(incoming), bool(pool_view), daily_demand,
    )
    suggested = _suggested_qty(
        daily_demand, lead_days, safety_stock, available_now,
        sum(batch["qty"] for batch in incoming),
    )
    return {
        "sku_id": sku_id,
        "available_now": available_now,
        "trend": trend,
        "first_stockout_on": sim["first_stockout_on"],
        "stockout_days": sim["stockout_days"],
        "unmet_units": sim["unmet_units"],
        "next_available_on": next_available_on,
        "loss": loss,
        "potential_revenue": potential,
        "latest_order_by": latest_order_by.isoformat() if latest_order_by else None,
        "action": action,
        "suggested_qty": suggested,
        "pools": pool_view,
        "daily": sim["daily"],
        "limitations": limitations,
    }


def sort_plan_items(items: list[dict], today: date) -> list[dict]:
    """按 handoff P0-3 排序规则排序并回填 priority（1 最高）。

    1. 已缺货（可售 <= 0）或常规补货已来不及（最晚下单日早于今天）→ 优先；
    2. 其余按最晚下单日升序（越早越优先）；
    3. 同位按预计缺口降序；sku_id 兜底保证稳定序。
    """

    def sort_key(item: dict):
        latest = date.fromisoformat(item["latest_order_by"]) if item["latest_order_by"] else None
        urgent = item["available_now"] <= 0 or (latest is not None and latest < today)
        return (
            0 if urgent else 1,
            latest or date.max,
            -item["unmet_units"],
            item["sku_id"],
        )

    ordered = sorted(items, key=sort_key)
    for index, item in enumerate(ordered, start=1):
        item["priority"] = index
    return ordered


# ---------------------------------------------------------------------------
# 多仓聚合（P0-2）
# ---------------------------------------------------------------------------
def pool_supply_rows(rows: list[dict]) -> list[dict]:
    """行 → 按池去重的供给侧明细（同一池量只计一次；渠道引用聚为待核对标记）。"""
    pools: dict[str, dict] = {}
    for row in rows:
        entry = pools.get(row["pool_id"])
        if entry is None:
            entry = {**row, "pending_check": row.get("allocated_qty") is None}
            pools[row["pool_id"]] = entry
        elif row.get("allocated_qty") is None:
            entry["pending_check"] = True
    return sorted(pools.values(), key=lambda pool: pool["pool_id"])


def aggregate_pools(rows: list[dict], today: date) -> dict:
    """GET /inventory-pools 响应组装（纯计算）：按池去重 + 渠道配额 + 待核对标记。"""
    pools: dict[str, dict] = {}
    for row in rows:
        pool = pools.setdefault(row["pool_id"], {
            "pool_id": row["pool_id"],
            "sku_id": row["sku_id"],
            "warehouse": row["warehouse"],
            "actual_qty": row["actual_qty"],
            "reserved_qty": row["reserved_qty"],
            "frozen_qty": row["frozen_qty"],
            "available_qty": row["available_qty"],
            "transfer_days": row["transfer_days"],
            "updated_at": row["updated_at"],
            "channels": [],
        })
        pool["channels"].append({
            "market": row["market"],
            "platform": row["platform"],
            "allocated_qty": row.get("allocated_qty"),
            "pending_check": row.get("allocated_qty") is None,
        })
    items = sorted(pools.values(), key=lambda pool: pool["pool_id"])
    for pool in items:
        pool["unallocated"] = any(channel["pending_check"] for channel in pool["channels"])
        transfer_days = pool["transfer_days"]
        pool["earliest_transferable_on"] = (
            (today + timedelta(days=transfer_days)).isoformat() if transfer_days else None
        )
    return {
        "pools": items,
        "total": {
            "pool_count": len(items),
            # 汇总按池去重：同一份实物库存被多渠道引用时总量只计一次（handoff P0-2）
            "actual_qty": sum(pool["actual_qty"] for pool in items),
            "available_qty": sum(pool["available_qty"] for pool in items),
        },
        "pending_check": any(pool["unallocated"] for pool in items),
    }


# ---------------------------------------------------------------------------
# 存储行构造与幂等签名（重放同步不递增版本、不叠加数量）
# ---------------------------------------------------------------------------
def build_shipment_row(shipment_line_id: str, payload: ShipmentLineUpsert, revision: int,
                       updated_at: str) -> dict:
    """载荷 → 存储行（日期 ISO 字符串；owner_id 由仓储层拼接）。"""
    return {
        "shipment_line_id": shipment_line_id,
        **payload.model_dump(exclude={"revision"}, mode="json"),
        "revision": revision,
        "updated_at": updated_at,
    }


def shipment_content_signature(row: dict) -> tuple:
    """幂等比较签名：仅业务字段（不含 revision/updated_at）。"""
    return tuple(row.get(field) for field in SHIPMENT_CONTENT_FIELDS)


def build_promotion_row(event_id: str, payload: PromotionEventUpsert, revision: int,
                        updated_at: str) -> dict:
    """载荷 → 存储行（日期 ISO 字符串；owner_id 由仓储层拼接）。"""
    return {
        "event_id": event_id,
        **payload.model_dump(exclude={"revision"}, mode="json"),
        "revision": revision,
        "updated_at": updated_at,
    }


def promotion_content_signature(row: dict) -> tuple:
    """幂等比较签名：仅业务字段（不含 revision/updated_at）。"""
    return tuple(row.get(field) for field in PROMOTION_CONTENT_FIELDS)


def promotion_multipliers(events: list[dict]) -> dict[date, Decimal]:
    """活动列表 → 日期倍率表（活动日每天应用 demand_multiplier）。"""
    table: dict[date, Decimal] = {}
    for event in events or []:
        multiplier = Decimal(event["demand_multiplier"])
        day = date.fromisoformat(event["starts_on"])
        end = date.fromisoformat(event["ends_on"])
        while day <= end:
            table[day] = multiplier
            day += timedelta(days=1)
    return table