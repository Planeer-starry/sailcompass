"""首页运营面板与全局搜索领域层（M15）。

纯函数 + 仓储读取：不直接访问 HTTP/Request，身份与权限由路由层决定后传入 user_id。
真实数据与演示数据用 `demo` 标记区分；缺源 / 上期不可比时 change 返回 None，有效零值返回 0。
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone

from . import catalog as domain_catalog
from .entitlements import PRO_PLAN_ID, has_pro_entitlement
from .opportunity import demo_opportunity_score
from ..storage.repository import MAX_TASKS, PENDING_STATUS, RISKY_LEVELS

BUSINESS_TZ = timezone(timedelta(hours=8))
TREND_LABEL = "市场机会指数"
TREND_UNIT = "点"
RISKY_LEVEL_SET = frozenset(RISKY_LEVELS)

PLANS: tuple[dict, ...] = (
    {
        "id": "basic",
        "name": "基础版",
        "description": "适合起步阶段，覆盖选品、文案与合规体检基础能力。",
        "price_label": None,
        "features": ["市场洞察", "上架文案", "合规体检", "首页运营面板"],
    },
    {
        "id": "pro",
        "name": "专业版",
        "description": "面向稳定出单团队，解锁批量任务、品牌运营与证件核验。",
        "price_label": "¥99/月",
        "features": ["基础版全部能力", "品牌运营 Agent", "证书核验", "优先算力队列"],
    },
    {
        "id": "team",
        "name": "团队版",
        "description": "面向多成员协作团队：更高的项目、分析与生图额度（团队协作席位规划中）。",
        "price_label": "¥299/月",
        "features": ["专业版全部能力", "更高项目与生图额度", "团队协作席位（规划）", "专属支持"],
    },
)
CURRENT_PLAN_ID = "basic"

STRATEGIES: tuple[dict, ...] = (
    {
        "id": "strategy-cert-first",
        "title": "先过合规，再谈上架",
        "summary": "认证与标签是上架前置条件，先确认适用认证再铺文案。",
        "steps": ["梳理目标市场认证要求", "准备检测报告或符合性声明", "在合规体检中逐条闭环红黄项"],
        "source": "内置运营策略",
    },
    {
        "id": "strategy-one-scene",
        "title": "先打透一个主场景",
        "summary": "新品类先用一个明确使用场景切入，避免一开始铺全人群。",
        "steps": ["锁定一个高频使用场景", "标题与五点围绕该场景组织", "用评价反馈再拓展第二场景"],
        "source": "内置运营策略",
    },
    {
        "id": "strategy-keyword",
        "title": "关键词按平台重排",
        "summary": "同一商品在 Amazon 与 TikTok Shop 的关键词与句式优先级不同。",
        "steps": ["按平台规则拆标题结构", "把核心卖点放到前位移", "后台关键词覆盖类目与场景词"],
        "source": "内置运营策略",
    },
)


def _clamp(value: int, low: int, high: int, default: int) -> int:
    """整型夹取：非法或超界按边界处理。"""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(number, high))


def _iso(ts: float) -> str:
    """时间戳 → 带 +08:00 业务时区的 ISO 8601 字符串。"""
    return datetime.fromtimestamp(float(ts or 0), tz=timezone.utc).astimezone(BUSINESS_TZ).isoformat()


def _local_date(ts: float) -> str:
    """时间戳 → 业务时区自然日 YYYY-MM-DD。"""
    return datetime.fromtimestamp(float(ts or 0), tz=timezone.utc).astimezone(BUSINESS_TZ).strftime("%Y-%m-%d")


def count_opportunities(insight: str) -> int:
    """从市场洞察正文提取「市场机会」条目数。

    规则：统计二级标题含「市场判断」或「人群」小节下以「- 」开头的要点数，
    结构与 prompts/insight.md 的输出约定一致。
    """
    if not insight:
        return 0
    current = ""
    count = 0
    for raw in insight.splitlines():
        line = raw.strip()
        if line.startswith("##"):
            current = line.lstrip("#").strip()
            continue
        if line.startswith("- ") and ("市场判断" in current or "人群" in current):
            count += 1
    return count


def _map_status(status: str) -> str:
    """任务状态 → 动态状态枚举 done|running|failed|info。"""
    return status if status in ("done", "running", "failed") else "info"


def _title_for(task: dict, kind: str) -> str:
    """按任务状态生成动态 / 通知标题。"""
    product = (task.get("info") or {}).get("product", "").strip() or "未命名产品"
    status = task.get("status", "")
    if status == "done":
        return f"《{product}》报告已完成"
    if status == "running":
        return f"《{product}》报告生成中"
    if status == "failed":
        return f"《{product}》报告生成失败"
    return f"《{product}》任务已更新"


# ---------------------------------------------------------------------------
# 概览
# ---------------------------------------------------------------------------
def _demo_insight(offset: int) -> str:
    """演示洞察样本：要点条数随日期偏移变化，使演示评分有起伏。"""
    count = 3 + (offset % 5)
    lines = ["## 市场判断"]
    lines.extend(f"- 演示洞察要点 {index + 1}" for index in range(count))
    return "\n".join(lines)


def demo_overview(days: int) -> dict:
    """演示概览：趋势与真实数据同一公式，基于演示评分生成，change 可为 null。"""
    day_count = days if days in (7, 30, 90) else 7
    today = datetime.now(tz=BUSINESS_TZ).date()
    demo_tasks = []
    for offset in range(day_count - 1, -1, -1):
        date = today - timedelta(days=offset)
        created = datetime.combine(date, datetime.min.time(), tzinfo=BUSINESS_TZ).timestamp()
        demo_tasks.append({
            "created": created,
            "opportunity_score": demo_opportunity_score(_demo_insight(offset))["score"],
        })
    points = _build_trend(demo_tasks, days)
    return {
        "demo": True,
        "metrics": {
            "products": {"value": 12, "change": 0.12},
            "opportunities": {"value": 8, "change": None},
            "risks": {"value": 3, "change": -0.25},
            "rating": {"value": 4.6, "change": 0.2},
        },
        "trend": {"label": TREND_LABEL, "unit": TREND_UNIT, "points": points},
    }


def build_overview(days: int, user_id: str, repo) -> dict:
    """真实概览：基于当前账号可见任务统计；无可见任务时返回空趋势与零值/空值。"""
    tasks = repo.list_tasks(limit=MAX_TASKS, owner_id=user_id)
    done = [task for task in tasks if task.get("status") == "done"]

    product_names = {
        (task.get("info") or {}).get("product", "").strip()
        for task in done
        if (task.get("info") or {}).get("product", "").strip()
    }

    opportunities = 0
    trend_tasks = []
    for task in done:
        full = repo.get_task(task["id"]) or {}
        insight = (full.get("result") or {}).get("insight", "")
        opportunities += count_opportunities(insight)
        trend_tasks.append({
            "created": task.get("created"),
            "opportunity_score": full.get("opportunity_score"),
        })

    risks = 0
    for task in tasks:
        for row in repo.get_compliance_rows(task["id"]):
            if row.get("risk_level") in RISKY_LEVEL_SET and (
                row.get("action_status") or PENDING_STATUS
            ) == PENDING_STATUS:
                risks += 1

    # M40：平均评分改用已完成任务的市场机会评分（1-5）均值；
    # 无有效评分时为 None（前端显示 "—"），不编造。
    scores = [
        item["opportunity_score"]
        for item in trend_tasks
        if isinstance(item.get("opportunity_score"), int)
        and 1 <= item["opportunity_score"] <= 5
    ]
    rating = round(sum(scores) / len(scores), 1) if scores else None

    points = _build_trend(trend_tasks, days)
    return {
        "demo": False,
        "metrics": {
            "products": {"value": len(product_names), "change": None},
            "opportunities": {"value": opportunities, "change": None},
            "risks": {"value": risks, "change": None},
            "rating": {"value": rating, "change": None},
        },
        "trend": {"label": TREND_LABEL, "unit": TREND_UNIT, "points": points},
    }


def _build_trend(done_tasks: list[dict], days: int) -> list[dict]:
    """市场机会指数：当日已完成任务的机会评分均值 × 20（百分制）；无数据为 null。

    仅统计 `opportunity_score` 为 1..5 整数的任务，按业务时区自然日分组；
    最近 N 天逐日输出，缺测日 value=None，全部无评分时返回空数组。
    """
    day_count = days if days in (7, 30, 90) else 7
    buckets: dict[str, list[int]] = {}
    for task in done_tasks:
        score = task.get("opportunity_score")
        if not isinstance(score, int) or isinstance(score, bool) or not 1 <= score <= 5:
            continue
        buckets.setdefault(_local_date(task.get("created") or 0), []).append(score)

    if not buckets:
        return []

    today = datetime.now(tz=BUSINESS_TZ).date()
    points = []
    for offset in range(day_count - 1, -1, -1):
        date = (today - timedelta(days=offset)).strftime("%Y-%m-%d")
        scores = buckets.get(date)
        value = round(sum(scores) / len(scores) * 20) if scores else None
        points.append({"date": date, "value": value})
    return points


# ---------------------------------------------------------------------------
# 动态 / 通知
# ---------------------------------------------------------------------------
def build_activity(user_id: str, limit: int, cursor: str | None, repo) -> dict:
    """按时间倒序返回动态，cursor 为不透明分页游标（base64 偏移）。"""
    count = _clamp(limit, 1, 50, 4)
    tasks = repo.list_tasks(limit=MAX_TASKS, owner_id=user_id)
    offset = _decode_cursor(cursor)
    page = tasks[offset:offset + count]
    items = []
    for task in page:
        items.append({
            "id": f"task:{task['id']}",
            "title": _title_for(task, "activity"),
            "created_at": _iso(task.get("created") or 0),
            "status": _map_status(task.get("status", "")),
            "task_id": task["id"],
        })
    next_offset = offset + count
    next_cursor = _encode_cursor(next_offset) if next_offset < len(tasks) else None
    return {"items": items, "next_cursor": next_cursor}


def build_notifications(user_id: str, limit: int, repo) -> dict:
    """从任务状态生成通知；unread_count 为当前账号全量未读数。"""
    count = _clamp(limit, 1, 50, 8)
    tasks = repo.list_tasks(limit=MAX_TASKS, owner_id=user_id)
    reads = repo.list_read_notifications(user_id)
    all_items = []
    unread = 0
    for task in tasks:
        nid = f"task:{task['id']}"
        is_read = nid in reads
        if not is_read:
            unread += 1
        all_items.append({
            "id": nid,
            "title": _title_for(task, "notification"),
            "message": (task.get("info") or {}).get("product", "") or "",
            "created_at": _iso(task.get("created") or 0),
            "read": is_read,
            "task_id": task["id"],
        })
    return {"items": all_items[:count], "unread_count": unread}


def notification_belongs_to(user_id: str, notification_id: str, repo) -> bool:
    """通知 id 形如 task:<task_id>；校验该任务归属当前账号。"""
    prefix = "task:"
    if not notification_id.startswith(prefix):
        return False
    task_id = notification_id[len(prefix):]
    if not task_id:
        return False
    return any(task["id"] == task_id for task in repo.list_tasks(limit=MAX_TASKS, owner_id=user_id))


def unread_count(user_id: str, repo) -> int:
    """重新计算当前账号全量未读数（供已读接口返回）。"""
    tasks = repo.list_tasks(limit=MAX_TASKS, owner_id=user_id)
    reads = repo.list_read_notifications(user_id)
    return sum(1 for task in tasks if f"task:{task['id']}" not in reads)


def _encode_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(str(offset).encode("ascii")).decode("ascii")


def _decode_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        return max(0, int(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("ascii")))
    except (ValueError, TypeError):
        return 0


# ---------------------------------------------------------------------------
# 搜索
# ---------------------------------------------------------------------------
def build_search(query: str, limit: int, user_id: str | None, repo) -> dict:
    """产品（当前账号可见任务）+ 类目（catalog）匹配；空 q 由路由层校验。"""
    text = (query or "").strip()
    count = _clamp(limit, 1, 20, 8)
    results = []
    if user_id:
        for task in repo.list_tasks(limit=MAX_TASKS, owner_id=user_id):
            info = task.get("info") or {}
            product = (info.get("product") or "").strip()
            if product and text.lower() in product.lower():
                market = (info.get("market") or "").strip()
                platform = (info.get("platform") or "").strip()
                subtitle = " · ".join(part for part in (market, platform) if part)
                results.append({
                    "kind": "product",
                    "title": product,
                    "subtitle": subtitle,
                    "task_id": task["id"],
                })
    for category in domain_catalog.CATEGORIES:
        if text.lower() in category.code.lower():
            results.append({"kind": "category", "title": category.code, "category": category.code})
    return {"results": results[:count]}


# ---------------------------------------------------------------------------
# 套餐
# ---------------------------------------------------------------------------
def _request_status(user_id: str | None, plan_id: str, repo) -> str | None:
    if not user_id:
        return None
    record = repo.get_upgrade_request(user_id, plan_id)
    return record["status"] if record else None


def build_plans(user_id: str | None, repo) -> dict:
    """内置套餐列表（基础版/专业版/团队版）+ 当前账号等级与额度快照。

    request_status 用服务端记录恢复刷新后的待审 / 已通过状态；
    can_request 只对「比当前等级更高的付费档」为真（basic→pro/team，pro→team）。
    """
    from . import plan_limits

    current_plan = plan_limits.current_tier(user_id, repo=repo) if user_id else CURRENT_PLAN_ID
    plans = []
    for plan in PLANS:
        plans.append({
            "id": plan["id"],
            "name": plan["name"],
            "description": plan["description"],
            "price_label": plan["price_label"],
            "features": list(plan["features"]),
            "can_request": plan["id"] in plan_limits.PLAN_IDS and plan_limits.can_request_plan(current_plan, plan["id"]),
            "request_status": _request_status(user_id, plan["id"], repo),
        })
    quota = plan_limits.quota_snapshot(user_id, repo=repo) if user_id else None
    return {"current_plan_id": current_plan, "plans": plans, "quota": quota}


def plan_exists(plan_id: str) -> bool:
    return any(plan["id"] == plan_id for plan in PLANS)
