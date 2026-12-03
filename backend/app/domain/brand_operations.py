"""品牌运营领域层（M15 第2轮）：字段校验、提示词文本拼装与演示成稿。

纯函数、无 IO；模型调用与 SSE 由路由层负责，保证「一次提交只执行一次模型请求」。
"""
from __future__ import annotations

MAX_PRODUCT = 120
MAX_BRAND = 80
MAX_MARKET = 80
MAX_CHANNEL = 100
MAX_NOTES = 800
MAX_INSTRUCTION = 300
MAX_PLAN_UTF16 = 16_000
GOALS = ("launch", "awareness", "conversion", "retention")
DAYS = (7, 30, 90)

GOAL_LABELS = {
    "launch": "新品上市",
    "awareness": "提升认知",
    "conversion": "提升转化",
    "retention": "复购与留存",
}

DEMO_NOTICE = "演示模式：本方案按你填写的资料组装，缺失信息标注为待确认，不调用模型。"


class BrandValidationError(ValueError):
    """字段校验失败，details 为字段路径 -> 中文原因。"""

    def __init__(self, details: dict[str, str]):
        self.details = details
        super().__init__("品牌运营请求不合法")


def utf16_len(text: str) -> int:
    """按 UTF-16 代码单元计数（与前端 plan 长度上限口径一致）。"""
    return len((text or "").encode("utf-16-le")) // 2


def truncate_utf16(text: str, limit: int = MAX_PLAN_UTF16) -> str:
    """按 UTF-16 单元截断，避免切断代理对。"""
    text = text or ""
    if utf16_len(text) <= limit:
        return text
    encoded = text.encode("utf-16-le")[: limit * 2]
    return encoded.decode("utf-16-le", errors="ignore")


def normalize_export_payload(product: str, plan_markdown: str) -> tuple[str, str]:
    """M24b 导出参数校验：product 可空且 ≤120 字符，方案正文去空白后非空且 ≤16000 UTF-16 单元。

    纯函数；失败抛 BrandValidationError，details 为字段路径 -> 中文原因。
    """
    details: dict[str, str] = {}
    product_text = str(product or "").strip()
    if len(product_text) > MAX_PRODUCT:
        details["product"] = f"产品名称不能超过 {MAX_PRODUCT} 字符"
    plan_text = str(plan_markdown or "").strip()
    if not plan_text:
        details["plan_markdown"] = "方案正文不能为空"
    elif utf16_len(plan_text) > MAX_PLAN_UTF16:
        details["plan_markdown"] = f"方案正文不能超过 {MAX_PLAN_UTF16} 个 UTF-16 单元"
    if details:
        raise BrandValidationError(details)
    return product_text, plan_text


def _text(value, limit: int, field: str, details: dict[str, str]) -> str:
    text = str(value or "").strip()
    if len(text) > limit:
        details[field] = f"{field} 不能超过 {limit} 字符"
    return text


def normalize_brief(payload: dict) -> dict:
    """校验并归一化 brief；product 必填，其余可为空串。"""
    details: dict[str, str] = {}
    product = _text(payload.get("product"), MAX_PRODUCT, "brief.product", details)
    if not product:
        details["brief.product"] = "请先填写产品名称"
    brand = _text(payload.get("brand"), MAX_BRAND, "brief.brand", details)
    market = _text(payload.get("market"), MAX_MARKET, "brief.market", details)
    channel = _text(payload.get("channel"), MAX_CHANNEL, "brief.channel", details)
    notes = _text(payload.get("notes"), MAX_NOTES, "brief.notes", details)

    goal = str(payload.get("goal") or "launch").strip()
    if goal not in GOALS:
        details["brief.goal"] = "goal 必须是 launch/awareness/conversion/retention"
    raw_days = payload.get("days", 30)
    try:
        days = int(raw_days)
    except (TypeError, ValueError):
        days = 0
    if days not in DAYS:
        details["brief.days"] = "days 只能是 7、30 或 90"

    if details:
        raise BrandValidationError(details)
    return {
        "product": product,
        "brand": brand,
        "market": market,
        "channel": channel,
        "goal": goal,
        "days": days,
        "notes": notes,
    }


def normalize_revision(payload: dict | None) -> dict | None:
    """校验续改对象；提供时必须带 1–300 字指令与非空上一版成稿。"""
    if payload is None:
        return None
    details: dict[str, str] = {}
    instruction = str(payload.get("instruction") or "").strip()
    previous_plan = str(payload.get("previous_plan") or "").strip()
    if not (1 <= len(instruction) <= MAX_INSTRUCTION):
        details["revision.instruction"] = f"续改指令需为 1-{MAX_INSTRUCTION} 字符"
    if not previous_plan:
        details["revision.previous_plan"] = "上一版成稿不能为空"
    elif utf16_len(previous_plan) > MAX_PLAN_UTF16:
        details["revision.previous_plan"] = f"上一版成稿不能超过 {MAX_PLAN_UTF16} 个 UTF-16 单元"
    if details:
        raise BrandValidationError(details)
    return {"instruction": instruction, "previous_plan": previous_plan}


def build_brief_text(brief: dict, revision: dict | None = None) -> str:
    """拼装 user 消息：已确认资料 + 可选续改上下文。"""
    lines = [
        "请根据以下已确认资料生成品牌运营方案。没有提供的资料一律标注「待确认」，不要编造数字。",
        "",
        f"产品：{brief['product']}",
        f"品牌：{brief['brand'] or '未提供（待确认）'}",
        f"市场：{brief['market'] or '未提供（待确认）'}",
        f"渠道：{brief['channel'] or '未提供（待确认）'}",
        f"目标：{GOAL_LABELS.get(brief['goal'], brief['goal'])}",
        f"周期：{brief['days']} 天",
        f"补充说明：{brief['notes'] or '无'}",
    ]
    if revision:
        lines += [
            "",
            "===== 上一版成稿 =====",
            revision["previous_plan"],
            "",
            "===== 续改要求 =====",
            revision["instruction"],
            "",
            "请保留原资料中已确认的事实，输出完整调整版。",
        ]
    return "\n".join(lines)


def _stage_lines(days: int) -> list[str]:
    """按周期给出行动清单：7 天按天，30/90 天按周或阶段。"""
    if days == 7:
        return [
            "- 第 1 天：整理产品实拍与参数表；素材：产品图 3 张；频次：1 条预告；验证：标题与主图能一眼看懂卖点。",
            "- 第 2 天：确定主场景与目标人群；素材：场景图 1 组；频次：1 条短视频；验证：评论能复述主场景。",
            "- 第 3 天：发布首条内容；素材：15 秒短视频；频次：1 条/天；验证：完播率与点击率。",
            "- 第 4 天：测试第二卖点；素材：对比图或演示；频次：1 条；验证：互动率是否高于首条。",
            "- 第 5 天：补充常见问题；素材：图文 FAQ；频次：1 条；验证：私信/评论问题下降。",
            "- 第 6 天：小预算投放测试；素材：复用表现最好的内容；频次：1 组；验证：点击成本与转化。",
            "- 第 7 天：复盘并排下周计划；素材：数据截图；频次：1 次；验证：保留有效内容、停掉无效内容。",
        ]
    if days == 30:
        return [
            "- 第 1 周：搭建账号与栏目；素材：品牌介绍、产品图；频次：每周 3 条；验证：主页完播与关注转化。",
            "- 第 2 周：主场景内容放量；素材：场景短视频 3 条；频次：每周 4 条；验证：点击率与加购率。",
            "- 第 3 周：差异化主张验证；素材：对比实验；频次：每周 3 条；验证：用户能否复述差异点。",
            "- 第 4 周：转化与复购动作；素材：优惠说明、FAQ；频次：每周 2 条；验证：下单转化与复购意向。",
        ]
    return [
        "- 第 1 阶段（1–30 天）：建立品牌与内容基线；素材：产品图、场景图；频次：每周 3–4 条；验证：曝光、点击与关注。",
        "- 第 2 阶段（31–60 天）：放大有效内容；素材：表现最好的 3 条内容；频次：每周 4–5 条；验证：转化率与获客成本。",
        "- 第 3 阶段（61–90 天）：复购与口碑；素材：用户反馈、使用场景；频次：每周 2–3 条；验证：复购率与评价质量。",
    ]


def demo_plan(brief: dict, revision: dict | None = None) -> str:
    """演示成稿：七个小节齐全，缺失资料明确标「待确认」，不编造数字。"""
    brand = brief["brand"] or "待确认（未提供品牌名）"
    market = brief["market"] or "待确认（未提供目标市场）"
    channel = brief["channel"] or "待确认（未提供渠道）"
    goal = GOAL_LABELS.get(brief["goal"], brief["goal"])
    revision_note = (
        f"> 续改说明：{revision['instruction']}（已基于原资料与上一版成稿调整）\n"
        if revision else ""
    )
    lines = [
        f"# {brief['product']} · 品牌运营方案（{goal} / {brief['days']} 天）",
        "",
        DEMO_NOTICE,
        revision_note,
        "## 品牌定位",
        f"- 品牌：{brand}。若品牌名未确认，先以产品名与使用场景建立识别。",
        f"- 市场：{market}；渠道：{channel}。",
        f"- 定位表述：围绕「{brief['product']}」的核心使用场景做可验证的差异化，不承诺未确认的认证或数据。",
        "",
        "## 目标受众",
        f"- 核心人群：在 {market} 有明确使用场景、会主动比较参数与评价的买家。",
        "- 次要人群：送礼与替换需求人群，先用内容测试再决定是否放量。",
        "- 人群规模、年龄与收入：待确认（缺少可引用数据源）。",
        "",
        "## 可验证的差异化主张",
        f"- 主张一：{brief['product']} 的主场景体验可被内容直接演示（素材可拍、可对比）。",
        "- 主张二：参数与使用边界讲清楚，减少因预期不符产生的退货。",
        "- 主张三：售后与响应时效可量化，作为信任背书。",
        "- 市场份额、销量与认证：待确认，不作比较结论。",
        "",
        "## 渠道内容栏目",
        f"- 栏目 A（{channel or '渠道待确认'}）：产品演示与场景短内容；频次：每周 2–3 条。",
        "- 栏目 B：参数与选购指南；频次：每周 1 条。",
        "- 栏目 C：用户问题与售后说明；频次：每周 1 条。",
        "",
        "## 按周期行动清单",
        *_stage_lines(brief["days"]),
        "",
        "## 衡量指标",
        "- 内容侧：完播率、互动率、点击率（目标值待确认，先建立基线）。",
        "- 交易侧：加购率、下单转化率、复购意向（目标值待确认）。",
        "- 验证方式：每周固定复盘一次，保留有效内容、停掉无效内容。",
        "",
        "## 待补资料",
        "- 品牌名与品牌故事：待确认。" if not brief["brand"] else "- 品牌名已提供，品牌故事与视觉规范仍待确认。",
        "- 预算与投放上限：待确认（本方案不假设具体金额）。",
        "- 市场份额、销量与竞品数据：待确认（无可靠数据源）。",
        "- 认证与检测报告：待确认（不在文案中声称已通过）。",
        "- 素材清单与拍摄排期：待确认（需按实际资源补充）。",
    ]
    return truncate_utf16("\n".join(lines))