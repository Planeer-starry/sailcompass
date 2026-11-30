"""domain/compliance.py 单测：合规风险清单转 Markdown 表格。

compliance_markdown 照搬自 v5.1 main._compliance_markdown：首行表头、次行分隔线，
其后每行一条数据；空列表返回「表头 + 分隔线」两行。
"""
from __future__ import annotations

from app.domain.compliance import compliance_markdown

HEADER = "| 风险项 | 风险等级 | 依据 | 整改建议 | 需人工核实 | 处理状态 |"
SEP = "|---|---|---|---|---|---|"


def test_compliance_markdown_writes_header_and_row() -> None:
    rows = [
        {
            "item": "电池运输",
            "risk_level": "红",
            "basis": "航空运输限制",
            "action": "补 UN38.3 报告",
            "need_verify": "是",
        }
    ]

    lines = compliance_markdown(rows).splitlines()

    assert lines[0] == HEADER
    assert lines[1] == SEP
    assert lines[2] == "| 电池运输 | 红 | 航空运输限制 | 补 UN38.3 报告 | 是 | 待处理 |"


def test_compliance_markdown_default_status_is_pending() -> None:
    rows = [{"item": "标签", "risk_level": "黄", "basis": "", "action": "", "need_verify": "否"}]

    assert compliance_markdown(rows).splitlines()[-1].endswith("| 否 | 待处理 |")


def test_compliance_markdown_keeps_given_action_status() -> None:
    rows = [{"item": "标签", "risk_level": "绿", "action_status": "已处理"}]

    assert compliance_markdown(rows).splitlines()[-1].endswith("| 已处理 |")


def test_compliance_markdown_empty_rows_only_header() -> None:
    assert compliance_markdown([]).splitlines() == [HEADER, SEP]


def test_compliance_markdown_escapes_pipe_in_cell() -> None:
    rows = [{"item": "A|B", "risk_level": "黄"}]

    assert "| A｜B | 黄 |" in compliance_markdown(rows)