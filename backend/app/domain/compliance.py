"""合规结果格式化：把风险清单转成 Markdown 表格（直出存档与历史查看共用）。"""


def compliance_markdown(rows: list) -> str:
    """把合规风险清单转成 Markdown 表格：直出存档与历史查看共用（不依赖前端）"""
    header = "| 风险项 | 风险等级 | 依据 | 整改建议 | 需人工核实 | 处理状态 |\n|---|---|---|---|---|---|"
    lines = [header]
    for row in rows or []:
        cells = [
            row.get("item", ""), row.get("risk_level", ""), row.get("basis", ""),
            row.get("action", ""), row.get("need_verify", ""), row.get("action_status", "待处理"),
        ]
        lines.append("| " + " | ".join(str(cell).replace("|", "｜") for cell in cells) + " |")
    return "\n".join(lines)