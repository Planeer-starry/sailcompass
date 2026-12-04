"""公共选品演示与仓库历史成交预测。

公共选品尚无授权成交数据源，按以下约束提供演示候选：
- demo 恒为 true；
- limitations 明确说明无真实数据源；
- sources 始终为空数组，不造假 URL；
- estimate 始终为 null；
- decision 只允许 watch / hold，没有依据不给 test。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from . import catalog as domain_catalog

HORIZONS = (30, 60, 90)
MAX_MARKET = 80
MAX_PLATFORM = 80
MAX_QUERY = 120
MAX_CANDIDATES = 8
BUSINESS_TZ = timezone(timedelta(hours=8))

LIMITATION_NO_DATA = "当前无店铺授权成交数据源，候选与区间为演示样例，不可作为决策依据"
LIMITATION_NO_OFFICIAL_API = (
    "Amazon SP-API 需店铺授权（我们无店铺），Google Trends 无官方公开 API，故本版不接入真实销量数据源"
)
LIMITATIONS = (
    LIMITATION_NO_DATA,
    LIMITATION_NO_OFFICIAL_API,
    "未接入 Amazon SP-API、Google Trends 等授权数据源，sources 为空",
    "estimate 均为 null，未提供销量区间，不给出 test 建议",
    "候选仅用于体验接口与页面流程，不代表真实市场判断",
)

DEMO_CATEGORIES = ("家居生活", "户外运动", "美妆个护", "宠物用品", "3C电子", "办公文具")
DEMO_OFFSETS = ("", "轻量", "便携", "高性价比", "细分场景", "节日")

_MARKET_CODES = {item.code for item in domain_catalog.MARKETS}
_PLATFORM_CODES = {item.code for item in domain_catalog.PLATFORMS}

# 常见别名 → catalog 规范值；只做显式映射，未知一律报错，禁止静默替换
MARKET_ALIASES = {
    "usa": "美国", "us": "美国", "united states": "美国", "美国站": "美国",
    "uk": "英国", "united kingdom": "英国", "英国站": "英国",
    "de": "德国", "germany": "德国", "德国站": "德国",
    "fr": "法国", "france": "法国",
    "jp": "日本", "japan": "日本",
    "kr": "韩国", "korea": "韩国",
    "ca": "加拿大", "canada": "加拿大",
    "au": "澳大利亚", "australia": "澳大利亚",
}
PLATFORM_ALIASES = {
    "amazon": "Amazon", "亚马逊": "Amazon",
    "tiktok": "TikTok Shop", "tiktok shop": "TikTok Shop", "抖音": "TikTok Shop",
    "shopee": "Shopee", "虾皮": "Shopee",
    "temu": "Temu", "拼多多跨境": "Temu",
    "aliexpress": "AliExpress", "速卖通": "AliExpress",
    "ebay": "eBay", "易贝": "eBay",
    "walmart": "Walmart", "沃尔玛": "Walmart",
    "lazada": "Lazada", "mercadolibre": "Mercado Libre", "美客多": "Mercado Libre",
    "rakuten": "Rakuten", "乐天": "Rakuten", "coupang": "Coupang", "酷澎": "Coupang",
    "独立站": "独立站", "other": "其他", "其他": "其他",
}


class ForecastValidationError(ValueError):
    """字段校验失败，details 为字段路径 -> 中文原因。"""

    def __init__(self, details: dict[str, str]):
        self.details = details
        super().__init__("销量预测请求不合法")


def _resolve(value: str, aliases: dict, codes: set, field: str, details: dict[str, str], limit: int) -> str:
    text = str(value or "").strip()
    if not text:
        details[field] = f"请填写 {field}"
        return ""
    if len(text) > limit:
        details[field] = f"{field} 不能超过 {limit} 字符"
        return text
    if text in codes:
        return text
    mapped = aliases.get(text.lower())
    if mapped in codes:
        return mapped
    # 中文全角/大小写差异：再尝试原样小写映射
    mapped = aliases.get(text)
    if mapped in codes:
        return mapped
    details[field] = f"无法识别的 {field}：{text}（请使用已配置的市场或渠道）"
    return text


def normalize_request(payload: dict) -> dict:
    """校验并归一化请求：market/platform 映射到 catalog 规范值。"""
    details: dict[str, str] = {}
    market = _resolve(payload.get("market"), MARKET_ALIASES, _MARKET_CODES, "market", details, MAX_MARKET)
    platform = _resolve(
        payload.get("platform"), PLATFORM_ALIASES, _PLATFORM_CODES, "platform", details, MAX_PLATFORM
    )
    try:
        horizon = int(payload.get("horizon_days", 30))
    except (TypeError, ValueError):
        horizon = 0
    if horizon not in HORIZONS:
        details["horizon_days"] = "horizon_days 只能是 30、60 或 90"
    query = str(payload.get("query") or "").strip()
    if len(query) > MAX_QUERY:
        details["query"] = f"query 不能超过 {MAX_QUERY} 字符"
    if details:
        raise ForecastValidationError(details)
    return {"market": market, "platform": platform, "horizon_days": horizon, "query": query}


def _now() -> datetime:
    return datetime.now(tz=BUSINESS_TZ)


def build_warehouse_forecast(sales: list[dict], horizon: int, today: date) -> dict:
    """Use the historical range of seven-day rolling averages as a planning envelope."""
    rows = sorted(sales, key=lambda row: row["day"])
    first = date.fromisoformat(rows[0]["day"])
    last = date.fromisoformat(rows[-1]["day"])
    if last >= today or any(
        date.fromisoformat(row["day"]) != first + timedelta(days=index)
        for index, row in enumerate(rows)
    ):
        raise ForecastValidationError({"sales": "需要每天一条连续的已结束日销量，含零销量日，不得重复"})
    if (today - last).days > 7:
        raise ForecastValidationError({"sales": "成交样本距今超过 7 天，请补齐近期销量"})
    units = [row["units"] for row in rows]
    windows = [sum(units[index:index + 7]) for index in range(len(units) - 6)]
    low = Decimal(min(windows)) / 7
    high = Decimal(max(windows)) / 7
    return {
        "basis": "sales_history",
        "observed_from": first.isoformat(),
        "observed_to": last.isoformat(),
        "generated_on": today.isoformat(),
        "horizon_days": horizon,
        "units_low": int((low * horizon).to_integral_value(rounding=ROUND_FLOOR)),
        "units_high": int((high * horizon).to_integral_value(rounding=ROUND_CEILING)),
        "daily_high": str(high.quantize(Decimal("0.0001"), rounding=ROUND_CEILING)),
        "sales": rows,
    }


def _window(horizon_days: int) -> dict:
    """预计上架日（次日）为第 1 天，两端包含。"""
    today = _now().date()
    start = today + timedelta(days=1)
    end = today + timedelta(days=horizon_days)
    return {"from": start.strftime("%Y-%m-%d"), "to": end.strftime("%Y-%m-%d")}


def _candidate(index: int, market: str, platform: str) -> dict:
    category = DEMO_CATEGORIES[index % len(DEMO_CATEGORIES)]
    offset = DEMO_OFFSETS[index % len(DEMO_OFFSETS)]
    product = f"演示候选：{offset}{category}单品" if offset else f"演示候选：{category}单品"
    decision = "watch" if index % 2 == 0 else "hold"
    reason = (
        "无真实成交样本，仅能依据类目通用经验给出观察建议，尚不足以判断需求强度。"
        if decision == "watch"
        else "缺少该市场与渠道的可比成交数据，暂缓上架以免占用备货与投放资源。"
    )
    risk = "样本缺失导致的误判风险；季节性、促销与库存变化均未纳入。"
    next_step = (
        f"补充 {market} / {platform} 的店铺授权成交数据后重新评估。"
        if decision == "watch"
        else "先收集小样本公开信号或询价反馈，再决定是否进入试卖。"
    )
    return {
        "id": f"demo-{market}-{platform}-{index + 1}",
        "product": product,
        "category": category,
        "decision": decision,
        "reason": reason,
        "risk": risk,
        "next_step": next_step,
        "source_ids": [],
        "estimate": None,
    }


def analyze(payload: dict) -> dict:
    """生成演示版预测结果；query 可限定候选范围，无匹配返回空数组。"""
    request = normalize_request(payload)
    market = request["market"]
    platform = request["platform"]
    query = request["query"].lower()

    candidates = []
    for index in range(min(6, MAX_CANDIDATES)):
        candidate = _candidate(index, market, platform)
        if query and query not in candidate["product"].lower() and query not in candidate["category"].lower():
            continue
        candidates.append(candidate)

    return {
        "demo": True,
        "generated_at": _now().isoformat(),
        "scope": {"market": market, "platform": platform},
        "window": _window(request["horizon_days"]),
        "summary": (
            f"本次为演示结果：{market} / {platform}，预测期 {request['horizon_days']} 天。"
            "当前无真实成交数据源，候选与结论仅用于体验流程，不可作为决策依据。"
        ),
        "limitations": list(LIMITATIONS),
        "candidates": candidates[:MAX_CANDIDATES],
        "sources": [],
    }
