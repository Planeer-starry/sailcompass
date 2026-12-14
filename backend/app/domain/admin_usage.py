"""M23 全局用量统计（admin）：参数范围解析与聚合组装（纯函数，不直接做 IO）。

聚合语义与 M15 成本统计（domain/usage.py）同一原则：
- token 缺值传播：任一调用 tokens=0（未上报）则该侧合计为 null，绝不按 0 累计；
- 成本读落库计费快照 usage_details（provider 计费或 LLM_TEXT_PRICING_JSON 费率
  在调用时已定案），无合法定价的调用计入 unpriced_calls，绝不重新估算；
- 按业务时区 UTC+8 自然日聚合；缺测日直接跳过（不补 0）。
"""
from datetime import datetime, timedelta, timezone

BUSINESS_TZ = timezone(timedelta(hours=8))
VALID_DAYS = (7, 30, 90)
DEFAULT_DAYS = 7
MAX_BY_USER_ROWS = 20
CAPABILITY_ORDER = ("text", "vision", "image", "other")
UNKNOWN_USER_ID = "unknown"
UNKNOWN_USERNAME = "未归属"
ISO_DATE = "%Y-%m-%d"
ONE_DAY_SECONDS = timedelta(days=1).total_seconds()

# 合并行的零值模板：int 标量按值拷贝，costs 由调用方换新 dict，避免共享可变状态。
_EMPTY_ROW = {
    "calls": 0, "tokens_in": 0, "tokens_out": 0,
    "zero_in": 0, "zero_out": 0, "priced": 0, "unpriced": 0, "costs": {},
}


class RangeValidationError(ValueError):
    """days / from / to 不合法；路由层转 400 VALIDATION_ERROR 并附 field。"""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def resolve_range(days: int | None, from_str: str | None, to_str: str | None) -> dict:
    """解析查询参数为范围信息（含业务时区时间戳上下界）。

    - days 只允许 7/30/90（默认 7）：窗口为含 today 在内的最近 N 个业务自然日；
    - from/to（YYYY-MM-DD，业务时区）完整给出时优先于 days（days 完全忽略）；
      仅给一侧时 days 仍需合法：缺 to 默认今天，缺 from 默认 to 往前 days-1 天；
    - to_ts 为排他上界（to 次日 00:00 业务时区），响应 range.days 为实际窗口天数。
    """
    explicit = bool(from_str) and bool(to_str)
    day_count = days if days in VALID_DAYS else None
    if day_count is None and not explicit and days is not None:
        # days=None 表示未传（走默认）；只有显式传入非法值才报错。
        raise RangeValidationError("days", "days 只允许 7、30 或 90")
    day_count = day_count or DEFAULT_DAYS

    try:
        from_date = datetime.strptime(from_str, ISO_DATE).date() if from_str else None
    except ValueError as exc:
        raise RangeValidationError("from", "from 需为 YYYY-MM-DD 格式的 ISO 日期") from exc
    try:
        to_date = datetime.strptime(to_str, ISO_DATE).date() if to_str else None
    except ValueError as exc:
        raise RangeValidationError("to", "to 需为 YYYY-MM-DD 格式的 ISO 日期") from exc
    if from_date is not None and to_date is not None and from_date > to_date:
        raise RangeValidationError("from", "from 不能晚于 to")

    if to_date is None:
        to_date = datetime.now(tz=BUSINESS_TZ).date()
    if from_date is None:
        from_date = to_date - timedelta(days=day_count - 1)
    from_ts = datetime(from_date.year, from_date.month, from_date.day, tzinfo=BUSINESS_TZ).timestamp()
    to_end = to_date + timedelta(days=1)
    to_ts = datetime(to_end.year, to_end.month, to_end.day, tzinfo=BUSINESS_TZ).timestamp()
    return {
        "from": from_date.strftime(ISO_DATE),
        "to": to_date.strftime(ISO_DATE),
        "days": (to_date - from_date).days + 1,
        "from_ts": from_ts,
        "to_ts": to_ts,
    }


def _merge_groups(groups: list[dict]) -> dict:
    """(bucket, currency) 分组按 bucket 合并；currency 非空计入 priced 与 costs，空计 unpriced。"""
    merged: dict[str, dict] = {}
    for group in groups:
        row = merged.setdefault(group["bucket"], dict(_EMPTY_ROW, costs={}))
        row["calls"] += group["calls"]
        row["tokens_in"] += group["tokens_in"]
        row["tokens_out"] += group["tokens_out"]
        row["zero_in"] += group["zero_in"]
        row["zero_out"] += group["zero_out"]
        currency = group.get("currency")
        if currency:
            row["priced"] += group["calls"]
            row["costs"][currency] = row["costs"].get(currency, 0) + (group.get("amount") or 0)
        else:
            row["unpriced"] += group["calls"]
    return merged


def _usage_block(row: dict) -> dict:
    """合并行 → 响应片段：任一 tokens=0（缺值）则该侧合计为 null（绝不按 0 计）。"""
    return {
        "calls": row["calls"],
        "input_tokens": row["tokens_in"] if row["zero_in"] == 0 else None,
        "output_tokens": row["tokens_out"] if row["zero_out"] == 0 else None,
    }


def _cost_list(costs: dict) -> list:
    """按币种字典序输出 ISO 4217 + amount_micros（百万分之一）列表。"""
    return [{"currency": currency, "amount_micros": costs[currency]} for currency in sorted(costs)]


def _public_range(range_info: dict) -> dict:
    return {"from": range_info["from"], "to": range_info["to"], "days": range_info["days"]}


def demo_admin_usage(range_info: dict) -> dict:
    """演示模式空结构（无真实数据或强制演示）：合法、零值、不编造任何数字。"""
    return {
        "demo": True,
        "range": _public_range(range_info),
        "totals": {"calls": 0, "input_tokens": 0, "output_tokens": 0, "unpriced_calls": 0, "costs": []},
        "by_day": [],
        "by_user": [],
        "by_capability": [],
    }


def summarize_admin_usage(aggregate: dict, user_lookup: dict) -> dict:
    """仓储聚合结果 → 响应分组结构（totals / by_day / by_user / by_capability）。

    - by_day 按日期升序；缺测日不在仓储分组里，天然跳过（不补 0）；
    - by_user 按 calls 降序（同数按 user_id 稳定排序）截前 20 条，
      owner_id 为空归 unknown/未归属，user 已不存在则 username 为 null；
    - by_capability 按固定顺序 text/vision/image/other 输出（存在的才出现）。
    """
    empty = dict(_EMPTY_ROW, costs={})
    totals = _merge_groups(aggregate.get("totals") or []).get("", empty)
    by_day = _merge_groups(aggregate.get("by_day") or [])
    by_user = _merge_groups(aggregate.get("by_user") or [])
    by_cap = _merge_groups(aggregate.get("by_capability") or [])
    return {
        "totals": {
            **_usage_block(totals),
            "unpriced_calls": totals["unpriced"],
            "costs": _cost_list(totals["costs"]),
        },
        "by_day": [
            {"date": date, **_usage_block(row), "costs": _cost_list(row["costs"])}
            for date, row in sorted(by_day.items())
        ],
        "by_user": [
            {
                "user_id": owner or UNKNOWN_USER_ID,
                "username": user_lookup.get(owner) if owner else UNKNOWN_USERNAME,
                **_usage_block(row),
                "costs": _cost_list(row["costs"]),
            }
            for owner, row in sorted(
                by_user.items(), key=lambda item: (-item[1]["calls"], item[0])
            )[:MAX_BY_USER_ROWS]
        ],
        "by_capability": [
            {"capability": capability, **_usage_block(by_cap[capability])}
            for capability in CAPABILITY_ORDER if capability in by_cap
        ],
    }


def build_admin_usage(
    repo,
    days: int | None = None,
    from_str: str | None = None,
    to_str: str | None = None,
    force_demo: bool = False,
    *,
    breakdown: bool = False,
    model: str | None = None,
    tool: str | None = None,
) -> dict:
    """admin 全局用量统计：仓储范围聚合 + 响应组装。

    范围内 0 条调用（无真实数据）或请求强制演示（X-Force-Mode: demo）时返回
    demo=true 空结构；否则逐组聚合并经 get_user_by_id 补 username（≤20 个 owner）。
    """
    range_info = resolve_range(days, from_str, to_str)
    aggregate = (
        repo.admin_usage_aggregate(range_info["from_ts"], range_info["to_ts"],
                                   breakdown=True, model=model, tool=tool) if breakdown
        else repo.admin_usage_aggregate(range_info["from_ts"], range_info["to_ts"])
    )
    if force_demo or not any(group["calls"] for group in aggregate.get("totals") or []):
        usage = demo_admin_usage(range_info)
        return dict(usage, by_model=[], by_tool=[]) if breakdown else usage
    owners = {group["bucket"] for group in aggregate.get("by_user") or [] if group["bucket"]}
    user_lookup = {}
    for owner in owners:
        user = repo.get_user_by_id(owner) or {}
        user_lookup[owner] = user.get("username")
    usage = {
        "demo": False,
        "range": _public_range(range_info),
        **summarize_admin_usage(aggregate, user_lookup),
    }
    if breakdown:
        for dimension in ("by_model", "by_tool"):
            groups = _merge_groups(aggregate[dimension])
            usage[dimension] = [
                {"key": key, **_usage_block(row), "costs": _cost_list(row["costs"])}
                for key, row in sorted(groups.items(), key=lambda item: (-item[1]["calls"], item[0]))
            ]
    return usage
