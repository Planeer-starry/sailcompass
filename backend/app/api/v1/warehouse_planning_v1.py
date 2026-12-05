"""M36 仓库补货规划接口：在途货件行、库存池、促销活动、多 SKU 规划预览与演示入口。

契约：docs/design/warehouse-planning-handoff.md「预留接口」。权限沿用现有会话范围：
未登录 401、跨账号不可见 404、字段错误 400/422 VALIDATION_ERROR。demo 入口公开只读，
固定样例走与真实接口相同的 domain 计算（同一 _plan_response 组装）。
"""
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field

from ... import auth
from ...demo.warehouse_planning import planning_demo
from ...domain import sales_forecast as sales
from ...domain import warehouse_planning as domain
from ...storage.repository import get_repository
from ._access import viewer
from .errors import ApiError

router = APIRouter()
PLANNING_PREVIEW = "/api/v1/warehouse/planning/preview"
SHIPMENTS = "/api/v1/warehouse/shipments"
POOLS = "/api/v1/warehouse/inventory-pools"
PROMOTIONS = "/api/v1/warehouse/promotion-events"
DEMO_PLANNING = "/api/v1/warehouse/demo/planning"
LOGGER = logging.getLogger(__name__)



def _owner(request: Request) -> str:
    """登录依赖：401 必须先于 body 校验 422，故以 Depends 注入而非函数体内检查。"""
    if viewer(request) in ("admin", "user"):
        owner = auth.current_user_id(request)
        if owner:
            return owner
    raise ApiError("AUTH_REQUIRED", "请登录后管理仓库数据", 401)


def _today() -> date:
    return datetime.now(sales.BUSINESS_TZ).date()


def _now_iso() -> str:
    return datetime.now(sales.BUSINESS_TZ).isoformat(timespec="seconds")


def _conflict(message: str):
    return ApiError("WAREHOUSE_CONFLICT", message, 409)


def _shipment_view(row: dict) -> dict:
    """存储行 → 响应视图：追加待收量（发出 - 已收 - 取消），不含归属字段。"""
    return {
        **row,
        "pending_qty": row["shipped_qty"] - row["received_qty"] - row["cancelled_qty"],
    }


def _latest_stock_record(records: list[dict], sku_id: str, market: str, platform: str):
    """按 stock.sku + 市场/渠道匹配仓库记录（一对一原则），取盘点最新的快照。"""
    matches = [
        row for row in records
        if row["stock"]["sku"] == sku_id
        and row["stock"]["market"] == market
        and row["stock"]["platform"] == platform
    ]
    if not matches:
        return None
    matches.sort(key=lambda row: (row["stock"]["stock_as_of"], row["id"]), reverse=True)
    return matches[0]


def _shipment_batches(rows: list[dict]) -> tuple[list[dict], int, list[str]]:
    """未完成货件行 → (已确认到货批次, 缺可售日的待收件数, 数据时点列表)。

    已收数量以入仓库存快照为准、不重复计入在途：批次量取待收（发出 - 已收 - 取消）。
    """
    batches: list[dict] = []
    without_date = 0
    updated_at = []
    for row in rows:
        if row["status"] not in domain.INCOMING_STATUSES:
            continue
        pending = row["shipped_qty"] - row["received_qty"] - row["cancelled_qty"]
        if pending <= 0:
            continue
        updated_at.append(row["updated_at"])
        if row["available_on"]:
            batches.append({"available_on": date.fromisoformat(row["available_on"]), "qty": pending})
        else:
            without_date += pending
    return batches, without_date, updated_at


def _resolve_events(planning_store, owner: str, req: domain.PlanningPreviewRequest) -> list[dict]:
    """规划适用的活动集合：market/platform 过滤；显式 ids 由服务端核对存在性。"""
    events = planning_store.list_promotions(owner, market=req.market, platform=req.platform)
    if req.promotion_event_ids is None:
        return events
    by_id = {event["event_id"]: event for event in events}
    missing = [event_id for event_id in req.promotion_event_ids if event_id not in by_id]
    if missing:
        raise ApiError("VALIDATION_ERROR", "促销活动不存在或不适用于该市场渠道", 400,
                       {"promotion_event_ids": missing})
    return [by_id[event_id] for event_id in req.promotion_event_ids]


def _plan_response(*, today: date, as_of: str, market: str, platform: str, horizon_days: int,
                   demand_scenario: str, sku_inputs: list[dict], events: list[dict],
                   input_refs: dict, demo: bool, scenario: str) -> dict:
    """组装规划响应（demo 与真实 preview 共用；计算全部在 domain 完成）。"""
    window_from = today + timedelta(days=1)
    window_to = window_from + timedelta(days=horizon_days - 1)
    apply_promos = demand_scenario == "promotion"
    items_out: list[dict] = []
    baseline_reference: dict = {}
    for source in sku_inputs:
        sku_id = source["sku_id"]
        # 活动倍率按 SKU 过滤：活动 sku_ids 未含该 SKU 时不应用其倍率（避免跨 SKU 污染）
        sku_events = [event for event in events if sku_id in event["sku_ids"]]
        windows = [
            (date.fromisoformat(event["starts_on"]), date.fromisoformat(event["ends_on"]))
            for event in sku_events
        ]
        common = dict(
            sku_id=sku_id,
            as_of=today,
            available_now=source["available_now"],
            daily_demand=(
                Decimal(str(source["daily_demand"]))
                if source.get("daily_demand") is not None else None
            ),
            lead_days=source.get("lead_days"),
            safety_stock=source.get("safety_stock", 0),
            sales_history=source.get("sales_history"),
            incoming_batches=source.get("incoming_batches"),
            pending_without_date=source.get("pending_without_date", 0),
            pools=source.get("pools"),
            promotion_windows=windows,
            horizon_days=horizon_days,
            contribution=source.get("contribution"),
            price=source.get("price"),
        )
        item = domain.plan_sku(
            **common,
            promotion_multipliers=(
                domain.promotion_multipliers(sku_events) if apply_promos else None
            ),
            apply_promotions=apply_promos,
        )
        if apply_promos:
            ref = domain.plan_sku(**common, promotion_multipliers=None, apply_promotions=False)
            baseline_reference[sku_id] = {
                "first_stockout_on": ref["first_stockout_on"],
                "unmet_units": ref["unmet_units"],
                "latest_order_by": ref["latest_order_by"],
            }
        for note in source.get("limitations", []):
            item["limitations"].append(note)
        items_out.append(item)
    response = {
        "demo": demo,
        "as_of": as_of,
        "window": {"from": window_from.isoformat(), "to": window_to.isoformat()},
        "input_refs": input_refs,
        "scenario": scenario,
        "items": domain.sort_plan_items(items_out, today),
    }
    if apply_promos:
        response["baseline_reference"] = baseline_reference
    return response


def _preview_sku_inputs(owner: str, req: domain.PlanningPreviewRequest,
                        records: list[dict], planning_store,
                        events: list[dict]) -> tuple[list[dict], dict]:
    """仓储数据 → plan 输入（每个请求 SKU 一项）+ 数据时点引用。

    events 为 _resolve_events 产出的适用活动集合（显式 promotion_event_ids 已核对存在性）。
    """
    sku_inputs: list[dict] = []
    inventory_refs: list[str] = []
    sales_refs: list[str] = []
    shipment_refs: list[str] = []
    promotion_refs: list[str] = []
    for sku_id in req.sku_ids:
        limitations: list[str] = []
        record = _latest_stock_record(records, sku_id, req.market, req.platform)
        available_now = 0
        daily_demand = None
        lead_days = None
        safety_stock = 0
        sales_history = None
        if record is None:
            limitations.append(
                f"账号内未找到 SKU {sku_id} 在 {req.market}/{req.platform} 的仓库记录，"
                "按零可售且无预测处理。"
            )
        else:
            stock = record["stock"]
            available_now = stock["on_hand"] - stock["reserved"]
            lead_days = stock["lead_days"]
            safety_stock = stock["safety_stock"]
            forecast = record["forecast"]
            if forecast:
                daily_demand = forecast["daily_high"]
                sales_history = forecast.get("sales") or []
                sales_refs.append(forecast["observed_to"])
                if (_today() - date.fromisoformat(forecast["observed_to"])).days > 7:
                    limitations.append(
                        f"SKU {sku_id} 的销量预测观测截止 {forecast['observed_to']} 已超 7 天，"
                        "基线可能失真，请重录销量。"
                    )
            else:
                limitations.append(f"SKU {sku_id} 尚无销量预测，请先录入销量并生成预测。")
        shipments = planning_store.list_shipments(owner, sku_id=sku_id)
        batches, without_date, shipment_times = _shipment_batches(shipments)
        shipment_refs.extend(shipment_times)
        pool_rows = planning_store.list_pools(owner, sku_id=sku_id)
        supply = domain.pool_supply_rows(pool_rows)
        inventory_refs.extend(pool["updated_at"] for pool in supply if pool["updated_at"])
        events_for_sku = [event for event in events if sku_id in event["sku_ids"]]
        if req.promotion_event_ids is not None:
            # 显式传入但不适用该 SKU 的活动：跳过倍率并在 limitations 说明（服务端核对适用范围）
            applicable_ids = {event["event_id"] for event in events_for_sku}
            skipped = [event_id for event_id in req.promotion_event_ids
                       if event_id not in applicable_ids]
            if skipped:
                limitations.append(
                    f"活动 {', '.join(skipped)} 不适用于 SKU {sku_id}，未应用其需求倍率。"
                )
        promotion_refs.extend(event["updated_at"] for event in events_for_sku)
        contribution = req.unit_contribution.get(sku_id)
        price = req.unit_price.get(sku_id)
        sku_inputs.append({
            "sku_id": sku_id,
            "available_now": available_now,
            "daily_demand": daily_demand,
            "lead_days": lead_days,
            "safety_stock": safety_stock,
            "sales_history": sales_history,
            "incoming_batches": batches,
            "pending_without_date": without_date,
            "pools": supply,
            "contribution": contribution.model_dump() if contribution else None,
            "price": price.model_dump() if price else None,
            "limitations": limitations,
        })
    input_refs = {
        "inventory": max(inventory_refs) if inventory_refs else None,
        "sales": max(sales_refs) if sales_refs else None,
        "shipments": max(shipment_refs) if shipment_refs else None,
        "promotions": max(promotion_refs) if promotion_refs else None,
    }
    return sku_inputs, input_refs


@router.post(PLANNING_PREVIEW)
def planning_preview(req: domain.PlanningPreviewRequest, request: Request,
                     owner: str = Depends(_owner)):
    store = get_repository()
    planning_store = store.planning
    today = _today()
    records = store.warehouse.list(owner)
    events = _resolve_events(planning_store, owner, req)
    sku_inputs, input_refs = _preview_sku_inputs(owner, req, records, planning_store, events)
    return _plan_response(
        today=today,
        as_of=_now_iso(),
        market=req.market,
        platform=req.platform,
        horizon_days=req.horizon_days,
        demand_scenario=req.demand_scenario,
        sku_inputs=sku_inputs,
        events=events,
        input_refs=input_refs,
        demo=False,
        scenario=req.demand_scenario,
    )


@router.get(SHIPMENTS)
def list_shipments(request: Request, sku_id: str | None = None,
                   to_warehouse: str | None = None, status: str | None = None,
                   owner: str = Depends(_owner)):
    rows = get_repository().planning.list_shipments(
        owner, sku_id=sku_id, to_warehouse=to_warehouse, status=status,
    )
    return {"shipments": [_shipment_view(row) for row in rows], "demo": False}


@router.put(SHIPMENTS + "/{shipment_line_id}")
def upsert_shipment(shipment_line_id: str, req: domain.ShipmentLineUpsert, request: Request,
                    owner: str = Depends(_owner)):
    """按业务标识新增或替换货件行：重复同步幂等（内容一致不递增版本），
    旧 revision → 409 WAREHOUSE_CONFLICT（handoff「预留接口」）。"""
    store = get_repository().planning
    now = _now_iso()
    row = store.get_shipment(owner, shipment_line_id)
    if row is None:
        if req.revision is not None:
            raise ApiError("NOT_FOUND", "货件行不存在", 404)
        stored = store.put_shipment(owner, domain.build_shipment_row(shipment_line_id, req, 1, now))
        return {"shipment": _shipment_view(stored), "demo": False}
    if req.revision is None or req.revision != row["revision"]:
        raise _conflict("货件行已被其他同步更新，请重新获取最新 revision 后重试")
    payload = domain.build_shipment_row(shipment_line_id, req, row["revision"] + 1, now)
    if domain.shipment_content_signature(payload) == domain.shipment_content_signature(row):
        return {"shipment": _shipment_view(row), "demo": False}
    stored = store.put_shipment(owner, payload)
    return {"shipment": _shipment_view(stored), "demo": False}


@router.get(POOLS)
def list_inventory_pools(
    request: Request,
    sku_id: str | None = None,
    market: str | None = None,
    platform: str | None = None,
    transferable_within_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    owner: str = Depends(_owner),
):
    """多仓聚合：按池去重汇总，渠道引用按配额显示；调拨时效可筛可发货库存。"""
    rows = get_repository().planning.list_pools(owner, sku_id=sku_id, market=market, platform=platform)
    if transferable_within_days is not None:
        rows = [
            row for row in rows
            if row["transfer_days"] is not None and row["transfer_days"] <= transferable_within_days
        ]
    result = domain.aggregate_pools(rows, _today())
    result["demo"] = False
    return result


@router.get(PROMOTIONS)
def list_promotion_events(
    request: Request,
    market: str | None = None,
    platform: str | None = None,
    sku_id: str | None = None,
    from_on: Annotated[date | None, Query(alias="from")] = None,
    to_on: Annotated[date | None, Query(alias="to")] = None,
    owner: str = Depends(_owner),
):
    rows = get_repository().planning.list_promotions(
        owner, market=market, platform=platform, sku_id=sku_id,
        from_on=from_on.isoformat() if from_on else None,
        to_on=to_on.isoformat() if to_on else None,
    )
    return {"events": rows, "demo": False}


@router.put(PROMOTIONS + "/{event_id}")
def upsert_promotion_event(event_id: str, req: domain.PromotionEventUpsert, request: Request,
                           owner: str = Depends(_owner)):
    """按业务标识保存活动：范围变更按版本检查（handoff「预留接口」）。"""
    store = get_repository().planning
    now = _now_iso()
    row = store.get_promotion(owner, event_id)
    if row is None:
        if req.revision is not None:
            raise ApiError("NOT_FOUND", "促销活动不存在", 404)
        stored = store.put_promotion(owner, domain.build_promotion_row(event_id, req, 1, now))
        return {"event": stored, "demo": False}
    if req.revision is None or req.revision != row["revision"]:
        raise _conflict("促销活动已被其他同步更新，请重新获取最新 revision 后重试")
    payload = domain.build_promotion_row(event_id, req, row["revision"] + 1, now)
    if domain.promotion_content_signature(payload) == domain.promotion_content_signature(row):
        return {"event": row, "demo": False}
    stored = store.put_promotion(owner, payload)
    return {"event": stored, "demo": False}


@router.get(DEMO_PLANNING)
def demo_planning(scenario: Literal["eta-early", "eta-late", "promotion"] = "eta-late"):
    """公开演示入口：固定样例走同一计算逻辑，返回 demo: true（handoff「答辩演示」）。"""
    fixture = planning_demo(scenario)
    return _plan_response(
        today=fixture["today"],
        as_of=fixture["as_of"],
        market=fixture["market"],
        platform=fixture["platform"],
        horizon_days=fixture["horizon_days"],
        demand_scenario=fixture["demand_scenario"],
        sku_inputs=fixture["skus"],
        events=fixture["promotions"],
        input_refs=fixture["input_refs"],
        demo=True,
        scenario=scenario,
    )