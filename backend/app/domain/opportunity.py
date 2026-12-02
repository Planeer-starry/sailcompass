"""机会评分领域层：确定性演示规则评分。

纯函数、无 IO、无打印：只根据洞察文本按五个市场机会维度计算 1..5 分与建议，
用于演示流水线在无模型时给出可复现的评分。维度与 market-opportunity-scanner
方法论一致：demand / competition / timing / moat / unit_economics。
"""

# 五个维度各自的关键词，命中越多说明该维度在洞察中越有依据
DIMENSION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "demand": ("需求", "痛点", "复购", "使用场景", "场景", "人群", "买家", "增长", "搜索", "评价"),
    "competition": ("竞争", "差异化", "细分", "价格带", "红海", "蓝海", "对手", "同质", "份额"),
    "timing": ("时机", "现在", "趋势", "变化", "政策", "窗口", "崛起", "爆发", "近期"),
    "moat": ("壁垒", "护城河", "专利", "独家", "品牌", "阻止", "抄", "技术门槛"),
    "unit_economics": ("成本", "定价", "毛利", "利润", "客单", "单位经济", "单价", "售价", "价格"),
}

RECOMMENDATION_GO = "go"
RECOMMENDATION_CAUTIOUS = "cautious_go"
RECOMMENDATION_NO_GO = "no_go"
RECOMMENDATIONS: tuple[str, ...] = (
    RECOMMENDATION_GO,
    RECOMMENDATION_CAUTIOUS,
    RECOMMENDATION_NO_GO,
)


def _clamp(value: int) -> int:
    """把分数夹取到 1..5"""
    return max(1, min(5, value))


def _recommendation(score: int, dimensions: dict[str, int]) -> str:
    """按「需求明确 + 单位经济成立 + 时机合适」给出 go / cautious_go / no_go"""
    demand_ok = dimensions["demand"] >= 3
    unit_ok = dimensions["unit_economics"] >= 3
    timing_ok = dimensions["timing"] >= 3
    if not demand_ok or not unit_ok:
        return RECOMMENDATION_NO_GO if score <= 2 else RECOMMENDATION_CAUTIOUS
    if score >= 4 and timing_ok:
        return RECOMMENDATION_GO
    return RECOMMENDATION_CAUTIOUS


def demo_opportunity_score(insight: str) -> dict:
    """按确定性规则给市场洞察打分，返回 {score, reason, demo, dimensions, recommendation}"""
    text = insight or ""
    lines = text.splitlines()
    n = sum(1 for line in lines if line.strip().startswith("- "))
    base = 2 if n >= 3 else 1
    dimensions = {
        name: _clamp(base + min(3, sum(text.count(keyword) for keyword in keywords)))
        for name, keywords in DIMENSION_KEYWORDS.items()
    }
    strong = sum(1 for value in dimensions.values() if value >= 4)
    if strong >= 5 and dimensions["demand"] >= 4 and dimensions["unit_economics"] >= 4:
        score = 5
    elif strong >= 4:
        score = 4
    elif strong >= 3:
        score = 3
    elif strong >= 1 or n >= 6:
        score = 2
    else:
        score = 1
    score = _clamp(score)
    reason = f"演示规则评分：洞察要点 {n} 条，强维度 {strong} 个"
    return {
        "score": score,
        "reason": reason,
        "demo": True,
        "dimensions": dimensions,
        "recommendation": _recommendation(score, dimensions),
    }