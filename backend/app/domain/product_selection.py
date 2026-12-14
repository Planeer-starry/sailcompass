"""Opportunity scoring from declared observations and the account's own SKU sales."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from json import dumps
from statistics import mean
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import catalog, sales_forecast

KEYS = ("demand", "competition", "profit", "trend", "coverage")
DEFAULT_WEIGHTS = dict(zip(KEYS, (30, 20, 25, 15, 10)))
Currency = Literal["USD", "EUR", "GBP", "JPY", "CAD", "AUD", "CNY", "HKD"]
Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
PositiveAmount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


class SelectionInputError(ValueError):
    pass


class InputModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Observation(InputModel):
    product: str = Field(min_length=1, max_length=100)
    category: str = Field(default="", max_length=80)
    keyword: str = Field(default="", max_length=120)
    day: date
    value: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    competitors: int | None = Field(default=None, ge=0, le=1_000_000)
    low: Amount | None = None
    high: Amount | None = None
    currency: Currency | None = None
    sale_price: PositiveAmount | None = None
    unit_cost: Amount | None = None

    @model_validator(mode="after")
    def check_pairs(self):
        if (self.low is None) != (self.high is None) or (
            self.low is not None and self.high is not None and self.low > self.high
        ):
            raise ValueError("价格区间需填写有效的低价与高价")
        if (self.sale_price is None) != (self.unit_cost is None):
            raise ValueError("利润依据需同时填写计划售价和单位总成本")
        if (self.low is not None or self.sale_price is not None) and not self.currency:
            raise ValueError("填写价格或成本时必须标明币种")
        if all(value is None for value in (self.value, self.competitors, self.low, self.sale_price)):
            raise ValueError("每行至少包含一个可用观测指标")
        return self


class Dataset(InputModel):
    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    kind: Literal["search_interest", "market_signal"]
    source: str = Field(min_length=1, max_length=120)
    method: str = Field(min_length=1, max_length=240)
    source_url: str = Field(default="", max_length=2048)
    rows: list[Observation] = Field(min_length=1, max_length=1000)


class OpportunityQuery(InputModel):
    market: str = Field(min_length=1, max_length=80)
    platform: str = Field(min_length=1, max_length=80)
    days: Literal[7, 30, 90, 365] = 30
    query: str = Field(default="", max_length=120)
    category: str = Field(default="", max_length=80)
    weights: dict[str, Annotated[int, Field(strict=True, ge=0, le=100)]] = Field(default_factory=lambda: DEFAULT_WEIGHTS.copy())
    id: str = Field(default="", max_length=80)


class PoolRequest(OpportunityQuery):
    id: str = Field(min_length=1, max_length=80)
    notes: str = Field(default="", max_length=500)
    folder: str = Field(default="", max_length=60)


class PoolEdit(InputModel):
    notes: str = Field(default="", max_length=500)
    folder: str = Field(default="", max_length=60)


def normalize_scope(market: str, platform: str) -> tuple[str, str]:
    details = {}
    market = sales_forecast._resolve(
        market, sales_forecast.MARKET_ALIASES, {item.code for item in catalog.MARKETS}, "目标市场", details, 80,
    )
    platforms = {item.code for item in catalog.PLATFORMS} | {"Shopify", "Etsy"}
    platform = sales_forecast._resolve(
        platform, {**sales_forecast.PLATFORM_ALIASES, "shopify": "Shopify", "etsy": "Etsy"},
        platforms, "销售平台", details, 80,
    )
    if details:
        raise SelectionInputError("；".join(details.values()))
    return market, platform


def fingerprint(*parts) -> str:
    return sha256(dumps(parts, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:32]


def prepare_dataset(dataset: Dataset, today: date, imported_at: str) -> dict:
    market, platform = normalize_scope(dataset.market, dataset.platform)
    if dataset.source_url:
        try:
            url = urlsplit(dataset.source_url)
            allowed = url.scheme == "https" and url.hostname and not (url.username or url.password)
        except ValueError:
            allowed = False
        if not allowed:
            raise SelectionInputError("来源链接需为有效的 HTTPS 链接")
    if any(row.day > today for row in dataset.rows):
        raise SelectionInputError("观测日期不能晚于今天")
    keys = {(row.product.casefold(), row.category.casefold(), row.keyword.casefold(), row.day) for row in dataset.rows}
    if len(keys) != len(dataset.rows):
        raise SelectionInputError("同一商品、类目、关键词和日期只允许一条记录")
    data = dataset.model_dump(mode="json")
    data.update(market=market, platform=platform)
    data["rows"].sort(key=lambda row: (row["product"], row["category"], row["keyword"], row["day"]))
    return {**data, "id": fingerprint(data), "imported_at": imported_at}


def score_weights(weights):
    if set(weights) != set(KEYS) or any(type(n) is not int or not 0 <= n <= 100 for n in weights.values()) or sum(weights.values()) != 100:
        raise SelectionInputError("五项评分权重需为 0–100 的整数，合计 100")
    return weights


def _trend(rows):
    values = [row["value"] for row in rows if row["value"] is not None]
    if len(values) < 4:
        return "unknown", None, None
    count = len(values) // 2
    first, last = mean(values[:count]), mean(values[-count:])
    if not first:
        return ("up" if last else "stable"), None, None
    change = (last - first) / first
    label = "up" if change >= 0.1 else "down" if change <= -0.1 else "stable"
    return label, round(change * 100, 1), round(min(100, max(0, 50 + change * 100)), 1)


def _score(rows, kind, weights):
    latest = rows[-1]
    direction, change, trend_score = _trend(rows)
    demand = [row["value"] for row in rows if row["value"] is not None]
    competitors = latest["competitors"]
    margin = None
    if latest["sale_price"] is not None:
        price, cost = Decimal(latest["sale_price"]), Decimal(latest["unit_cost"])
        margin = round(float((price - cost) / price * 100), 2)
    scores = {
        "demand": round(mean(demand), 1) if kind == "market_signal" and demand else None,
        "competition": max(0, 100 - 2 * competitors) if competitors is not None else None,
        "profit": max(0, min(100, margin)) if margin is not None else None,
        "trend": trend_score,
    }
    measured = sum(weights[key] for key, value in scores.items() if value is not None)
    possible = 100 - weights["coverage"]
    coverage = round(100 * measured / possible) if possible else 0
    count = sum(value is not None and weights[key] > 0 for key, value in scores.items())
    scores["coverage"] = coverage
    result = round(sum(weights[key] * value for key, value in scores.items() if value is not None) / 100, 1)
    return {
        "score": result if count >= 2 and coverage >= 50 else None,
        "scores": scores, "coverage": coverage, "demand": scores["demand"],
        "trend": direction, "trend_change": change, "margin": margin,
        "competition": ("low" if competitors <= 10 else "medium" if competitors <= 50 else "high")
        if competitors is not None else "unknown",
        "competitors": competitors,
        "price": {"low": latest["low"], "high": latest["high"], "currency": latest["currency"], "day": latest["day"]}
        if latest["low"] is not None else None,
        "economics": {"sale_price": latest["sale_price"], "unit_cost": latest["unit_cost"], "currency": latest["currency"]}
        if margin is not None else None,
    }


def _dataset_opportunities(datasets, market, platform, start, end, weights):
    groups = defaultdict(dict)
    for batch in sorted(datasets, key=lambda item: (item["imported_at"], item["id"])):
        if (batch["market"], batch["platform"]) != (market, platform):
            continue
        origin = (batch["kind"], batch["source"], batch["method"], batch["source_url"])
        for row in batch["rows"]:
            if start <= row["day"] <= end:
                key = tuple(row[name].casefold() for name in ("product", "category", "keyword"))
                groups[key].setdefault(origin, {})[row["day"]] = row
    for key, by_source in groups.items():
        series = [(origin, [records[day] for day in sorted(records)]) for origin, records in by_source.items()]
        series.sort(key=lambda item: (item[1][-1]["day"], item[0][0] == "market_signal", len(item[1])), reverse=True)
        origin, rows = series[0]
        latest = rows[-1]
        kind, _, _, _ = origin
        yield {
            "id": "market-" + fingerprint(market, platform, key),
            "product": latest["product"], "category": latest["category"], "keyword": latest["keyword"],
            "market": market, "platform": platform, "observed_at": latest["day"],
            "series": [
                {"kind": origin[0], "source": origin[1], "method": origin[2], "source_url": origin[3] or None,
                 "from": records[0]["day"], "to": records[-1]["day"],
                 "points": [{"day": row["day"], "value": row["value"]} for row in records if row["value"] is not None]}
                for origin, records in series
            ],
            **_score(rows, kind, weights),
        }


def _warehouse_opportunities(rows, market, platform, start, end, weights):
    for row in rows:
        stock = row["stock"]
        try:
            scope = normalize_scope(stock["market"], stock["platform"])
        except SelectionInputError:
            continue
        if scope != (market, platform):
            continue
        sales = (row.get("forecast") or {}).get("sales", [])
        points = [{"day": item["day"], "value": item["units"]} for item in sales if start <= item["day"] <= end]
        if not points:
            continue
        points.sort(key=lambda item: item["day"])
        yield {
            "id": "sales-" + row["id"], "product": stock["product"], "category": "", "keyword": stock["sku"],
            "market": market, "platform": platform, "observed_at": points[-1]["day"],
            "warehouse_id": row["id"],
            "series": [{"kind": "observed_sales", "source": stock["warehouse"] + " · " + stock["sku"],
                        "source_url": None, "method": "当前账号已保存的单 SKU 日销量",
                        "from": points[0]["day"], "to": points[-1]["day"], "points": points}],
            **_score([{"value": point["value"], "competitors": None, "sale_price": None, "low": None}
                      for point in points], "observed_sales", weights),
        }


def opportunities(query: OpportunityQuery, datasets, warehouse, today: date) -> dict:
    market, platform = normalize_scope(query.market, query.platform)
    weights = score_weights(query.weights)
    start, end = (today - timedelta(days=query.days - 1)).isoformat(), today.isoformat()
    candidates = [
        *_dataset_opportunities(datasets, market, platform, start, end, weights),
        *_warehouse_opportunities(warehouse, market, platform, start, end, weights),
    ]
    needle = query.query.casefold()
    candidates = [item for item in candidates if
                  (not query.category or query.category.casefold() in item["category"].casefold())
                  and (not needle or needle in " ".join(item[key] for key in ("product", "category", "keyword")).casefold())]
    candidates.sort(key=lambda item: (
        item["score"] is None, -(item["score"] or 0), -item["coverage"], item["product"], item["id"],
    ))
    rank = 0
    for item in candidates:
        if item["score"] is not None:
            rank += 1
        item["rank"] = rank if item["score"] is not None else None
    return {"market": market, "platform": platform, "from": start, "to": end, "weights": weights,
            "items": [item for item in candidates if not query.id or item["id"] == query.id]}
