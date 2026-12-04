"""Deterministic stock and tax assessments based on a single SKU snapshot."""
import json
from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WarehousePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Units = Annotated[int, Field(strict=True, ge=0, le=10_000_000)]
Revision = Annotated[int, Field(strict=True, ge=1)]


class WarehouseTax(WarehousePayload):
    status: Literal["unknown", "pending", "paid", "not_applicable"] = "unknown"
    due_on: date | None = None
    amount: Annotated[str, Field(pattern=r"^\d{1,12}(\.\d{1,4})?$")] | None = None
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] | None = None
    reference: str = Field(default="", max_length=300)

    @model_validator(mode="after")
    def check_amount(self):
        if (self.amount is None) != (self.currency is None):
            raise ValueError("税费金额和币种须同时填写")
        return self


class WarehouseStock(WarehousePayload):
    warehouse: str = Field(min_length=1, max_length=80)
    sku: str = Field(min_length=1, max_length=80)
    product: str = Field(min_length=1, max_length=120)
    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    stock_as_of: date
    on_hand: Units
    reserved: Units = 0
    lead_days: Annotated[int, Field(strict=True, ge=1, le=365)]
    safety_stock: Units = 0
    tax: WarehouseTax = Field(default_factory=WarehouseTax)

    @model_validator(mode="after")
    def check_reserved(self):
        if self.reserved > self.on_hand:
            raise ValueError("预留数量不能超过账面库存")
        return self


class WarehouseUpdate(WarehouseStock):
    revision: Revision


class WarehouseSale(WarehousePayload):
    day: date
    units: Units


class WarehouseForecastRequest(WarehousePayload):
    revision: Revision
    horizon_days: Literal[30, 60, 90] = 30
    sales: list[WarehouseSale] = Field(min_length=14, max_length=90)


class WarehouseAssessRequest(WarehousePayload):
    revision: Revision
    use_ai: bool = False


def stock_scope(stock: dict) -> str:
    identity = [stock[key].strip().casefold() for key in ("warehouse", "sku", "market", "platform")]
    return sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()


def assess(stock: dict, forecast: dict | None, today: date) -> dict:
    available = stock["on_hand"] - stock["reserved"]
    stock_age = (today - date.fromisoformat(stock["stock_as_of"])).days
    findings = []

    def add(code, severity, title, evidence, action):
        findings.append({"code": code, "severity": severity, "title": title, "evidence": evidence, "action": action})

    coverage = suggested = None
    if stock_age > 7:
        add("stock_stale", "warning", "库存快照已过期", f"库存盘点距今 {stock_age} 天。",
            "先同步本仓库的最新可售数量和预留数量。")
    if available == 0:
        add("empty_stock", "high", "库存快照显示可售为零", "该盘点记录的账面库存减去预留库存为 0 件。",
            "核对仓内库存和未发订单，确认渠道可售数。")

    if not forecast:
        add("missing_forecast", "unknown", "缺少销量预测", "当前 SKU 没有基于成交记录的报告。",
            "录入至少 14 天连续日销量，含零销量日，再生成预测。")
    elif (today - date.fromisoformat(forecast["observed_to"])).days > 7:
        add("forecast_stale", "unknown", "成交记录已过期", f"最后成交记录日期为 {forecast['observed_to']}。",
            "补录最近的日销量并重新生成报告。")
    elif stock_age <= 7:
        rate = Decimal(str(forecast["daily_high"]))
        if rate > 0:
            coverage = round(Decimal(available) / rate, 1)
            lead_need = rate * stock["lead_days"] + stock["safety_stock"]
            target = rate * (stock["lead_days"] + 7) + stock["safety_stock"]
            suggested = max(0, int(target.to_integral_value(rounding=ROUND_CEILING)) - available)
            if available < lead_need and available > 0:
                add("stockout", "high", "补货到仓前可能缺货",
                    f"按需求上界约可覆盖 {coverage} 天，补货周期为 {stock['lead_days']} 天，"
                    f"另设安全库存 {stock['safety_stock']} 件。",
                    f"核对在途与渠道占用后，评估约 {suggested} 件补货或跨仓调拨。")
            elif coverage > 60 and stock["lead_days"] < coverage:
                add("overstock", "warning", "库存覆盖期超过 60 天",
                    f"即便按需求上界，当前库存仍可覆盖约 {coverage} 天。",
                    "暂缓增量采购，核对促销、调拨和仓储周转计划。")
        elif available > 0:
            add("no_sales", "warning", "有库存但样本期零成交",
                f"{forecast['observed_from']} 至 {forecast['observed_to']} 的录入销量均为零。",
                "核对商品是否正常在售、样本是否完整，再决定是否缩减补货。")

    tax = stock["tax"]
    due = date.fromisoformat(tax["due_on"]) if tax.get("due_on") else None
    if tax["status"] == "unknown":
        add("tax_unknown", "unknown", "税费状态待确认", "该仓库 SKU 未标记税费状态。",
            "向财务确认适用状态，并补充可追溯的台账记录。")
    elif tax["status"] == "pending":
        if due and due < today:
            add("tax_overdue", "high", "台账税费已超过截止日", f"台账截止日为 {due.isoformat()}，当前仍待处理。",
                "联系财务核对实际缴纳状态、凭证和下一步处理安排。")
        elif due and due <= today + timedelta(days=7):
            add("tax_due", "warning", "台账税费七天内到期", f"台账截止日为 {due.isoformat()}。",
                "确认财务负责人、凭证和付款安排。")
        elif not due:
            add("tax_missing_due", "unknown", "待处理税费缺少截止日", "台账暂无申报或缴款截止日。",
                "向财务确认截止日并更新台账。")
    elif not tax["reference"]:
        add("tax_missing_reference", "unknown", "税费状态缺少凭证或依据", "台账已标记处理结果，尚未填写凭证或依据。",
            "补录缴费凭证编号或财务确认依据。")

    order = {"high": 0, "warning": 1, "unknown": 2}
    findings.sort(key=lambda item: order[item["severity"]])
    return {
        "level": findings[0]["severity"] if findings else "clear",
        "available": available,
        "coverage_days": float(coverage) if coverage is not None else None,
        "suggested_replenishment": suggested,
        "findings": findings,
    }
