"""流水线 Agent：产品分析 / 市场洞察 / 上架文案 / 合规体检 / 交叉质检（产品分析仅 v2 使用）。"""
import json

from .client import _strip_code_fence, build_info_text, call_llm, load_prompt
from .market_copy import build_listing_market_brief


# ---------- Agent 0 · 产品分析 ----------
def product_analysis(info: dict, cfg=None) -> str:
    """输入产品信息，输出四节产品分析文本（产品定位 / 已确认规格 / 可支持卖点 / 待确认项）"""
    system = load_prompt("product_analysis")
    user = build_info_text(info)
    return call_llm(system, user, cfg=cfg)


# ---------- Agent 1 · 市场洞察 ----------
def market_insight(info: dict, cfg=None, product: str = "") -> str:
    """输入产品信息（v2 附带 product 段正文），输出六小节洞察文本；product 为空串时输出与 v1 逐字符一致"""
    system = load_prompt("insight")
    user = build_info_text(info)
    if product:
        user += "\n\n===== 产品分析 =====\n" + product
    return call_llm(system, user, cfg=cfg)


# ---------- Agent 2 · 上架文案（中文） ----------
def localize_listing(info: dict, insight: str, cfg=None) -> str:
    """根据产品信息、市场洞察与运行时市场规则，生成目标市场上架文案"""
    system = load_prompt("listing")
    user = (
        build_info_text(info)
        + "\n\n===== 市场洞察 =====\n" + insight
        + "\n\n" + build_listing_market_brief(info)
    )
    return call_llm(system, user, cfg=cfg)


# ---------- Agent 3 · 合规体检 ----------
def compliance_check(info: dict, listing: str, cfg=None, word_result=None) -> tuple[list, str]:
    """对产品与 Listing 做合规体检，返回 (rows, raw)；JSON 解析失败不抛异常"""
    system = load_prompt("compliance")
    user = build_info_text(info) + "\n\n===== Listing 文案 =====\n" + listing
    if word_result:
        user += "\n\n===== 违禁词库命中（工具）=====\n" + json.dumps(word_result, ensure_ascii=False)
        user += "\n请逐条确认命中词是否真的违规并给改法；不要因为命中就一律判红。"
    raw = call_llm(system, user, cfg=cfg)
    rows = _parse_compliance_rows(raw)
    return rows, raw


def _extract_brackets(text: str) -> str:
    """截取首个 [ 到最后一个 ] 之间的内容（应对模型输出前后带说明文字）"""
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        return ""
    return text[start:end + 1]


def _fix_row(row: dict) -> dict:
    """逐条修补：risk_level 缺/非法→黄，need_verify 缺/非法→是，其余缺→空串；条目一律保留"""
    level = str(row.get("risk_level", "")).strip()
    if level not in ("红", "黄", "绿"):
        level = "黄"
    verify = str(row.get("need_verify", "")).strip()
    if verify not in ("是", "否"):
        verify = "是"
    return {
        "item": str(row.get("item", "")).strip(),
        "risk_level": level,
        "basis": str(row.get("basis", "")).strip(),
        "action": str(row.get("action", "")).strip(),
        "need_verify": verify,
    }


def _parse_compliance_rows(raw: str) -> list:
    """JSON 四级容错：直解析 → 去``` → 截取[] → 单对象包列表；全失败返回 []，不抛异常"""
    candidates = [raw.strip(), _strip_code_fence(raw), _extract_brackets(raw)]
    for text in candidates:
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, list):
            return [_fix_row(r) for r in data if isinstance(r, dict)]
        if isinstance(data, dict):
            return [_fix_row(data)]
    return []


# ---------- Agent 4 · 交叉质检 ----------
def quality_check(info: dict, insight: str, listing: str, rows: list, cfg=None) -> str:
    """独立交叉审核：核对前三份结果的一致性；temperature=0.2 求稳"""
    system = load_prompt("quality")
    user = (
        build_info_text(info)
        + "\n\n===== 市场洞察 =====\n" + insight
        + "\n\n===== Listing 文案 =====\n" + listing
        + "\n\n===== 合规体检（摘要）=====\n" + _format_rows_brief(rows)
    )
    return call_llm(system, user, temperature=0.2, cfg=cfg)


# ---------- Agent 5 · 机会评分 ----------
def opportunity_score(insight: str, info: dict, cfg=None) -> dict | None:
    """读取提示词、调模型并严格解析 JSON，返回 {score, reason, dimensions, recommendation, uncertain}；解析失败返回 None"""
    system = load_prompt("opportunity_score")
    user = (
        "===== 产品信息 =====\n" + build_info_text(info)
        + "\n\n===== 市场洞察 =====\n" + (insight or "")
    )
    raw = call_llm(system, user, temperature=0, cfg=cfg)
    return _parse_opportunity_score(raw)


def _parse_opportunity_score(raw: str) -> dict | None:
    """严格解析评分 JSON：直解析 → 去``` 包裹；结构不符或分数非法返回 None"""
    candidates = [raw.strip(), _strip_code_fence(raw)]
    for text in candidates:
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        raw_score = data.get("score")
        if isinstance(raw_score, bool):
            continue
        try:
            score = int(raw_score)
        except (KeyError, TypeError, ValueError):
            continue
        score = max(1, min(5, score))
        reason = data.get("reason", "")
        dimensions = data.get("dimensions", {})
        if not isinstance(dimensions, dict):
            dimensions = {}
        recommendation = data.get("recommendation")
        if recommendation not in ("go", "cautious_go", "no_go"):
            recommendation = None
        uncertain = data.get("uncertain")
        if not isinstance(uncertain, list):
            uncertain = []
        uncertain = [str(item) for item in uncertain if str(item).strip()]
        return {
            "score": score,
            "reason": str(reason),
            "dimensions": dimensions,
            "recommendation": recommendation,
            "uncertain": uncertain,
        }
    return None


def _format_rows_brief(rows: list) -> str:
    """合规行摘要：只给 item + risk_level，末尾附红项 action 原文（质检要判断红项是否有可执行改法）"""
    if not rows:
        return "合规结果为空或解析失败，无法交叉校验风险项；请在结论中说明此项未能校验"
    lines = []
    for r in rows:
        lines.append("- " + str(r.get("item", "")) + "｜" + str(r.get("risk_level", "")))
    red_actions = [str(r.get("action", "")).strip() for r in rows
                   if r.get("risk_level") == "红" and str(r.get("action", "")).strip()]
    if red_actions:
        lines.append("")
        lines.append("红项整改建议原文：")
        for a in red_actions:
            lines.append("- " + a)
    return "\n".join(lines)