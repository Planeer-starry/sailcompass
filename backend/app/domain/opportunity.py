"""机会评分领域层：确定性演示规则评分。

纯函数、无 IO、无打印：只根据洞察文本计算 1..5 分，用于演示流水线在无模型时给出可复现的评分。
"""

# 演示规则关注的市场机会关键词，命中越多说明洞察越贴近增长/竞争/盈利等机会信号
OPPORTUNITY_KEYWORDS: tuple[str, ...] = (
    "机会",
    "增长",
    "需求",
    "趋势",
    "蓝海",
    "竞争",
    "利润",
    "热销",
    "痛点",
    "市场",
    "份额",
    "转化",
)


def _clamp(score: int) -> int:
    """把分数夹取到 1..5"""
    return max(1, min(5, score))


def demo_opportunity_score(insight: str) -> dict:
    """按确定性规则给市场洞察打分，返回 {score, reason, demo}"""
    text = insight or ""
    lines = text.splitlines()
    n = sum(1 for line in lines if line.startswith("- "))
    hits = sum(text.count(keyword) for keyword in OPPORTUNITY_KEYWORDS)

    bonus = 2 if n >= 6 else 1 if n >= 3 else 0
    score = _clamp(1 + bonus + min(2, hits // 3))

    reason = f"演示规则评分：洞察要点 {n} 条，关键词命中 {hits} 个"
    return {"score": score, "reason": reason, "demo": True}