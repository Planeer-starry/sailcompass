"""Markdown 导出：把四段结果拼成可直接存档的 Markdown 报告（纯函数）。"""
import time

from ..domain.compliance import compliance_markdown

DEFAULT_SECTIONS = ["insight", "listing", "compliance", "quality"]


def build_report_markdown(result: dict, info: dict, sections=None) -> str:
    """按所选章节拼出 Markdown 报告；sections 为空表示四段全导，空结果抛 ValueError。"""
    result = result or {}
    info = info or {}
    created = info.get("created") or time.time()
    product = str(info.get("product") or "").strip() or "未命名产品"
    stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(created))

    lines = [
        "# 出海罗盘 · 出海诊断报告",
        "",
        "%s · %s · 信风队 Tradewind" % (product, stamp),
        "",
        "---",
        "",
    ]

    selected = set(sections or DEFAULT_SECTIONS)
    added = 0
    # M24a：product 节渲染在报告最前（不编号），内容缺失自动跳过
    if "product" in selected and result.get("product"):
        lines += ["## 产品分析", "", str(result["product"]).strip(), ""]
        added += 1
    if "insight" in selected and result.get("insight"):
        lines += ["## 一、市场洞察", "", str(result["insight"]).strip(), ""]
        added += 1
    if "listing" in selected and result.get("listing"):
        lines += ["## 二、上架文案（中文）", "", str(result["listing"]).strip(), ""]
        added += 1
    compliance = result.get("compliance")
    if "compliance" in selected and compliance:
        lines += ["## 三、合规体检", ""]
        if isinstance(compliance, list):
            lines += [compliance_markdown(compliance), ""]
        else:
            lines += [str(compliance).strip(), ""]
        added += 1
    if "quality" in selected and result.get("quality"):
        lines += ["## 四、交叉质检", "", str(result["quality"]).strip(), ""]
        added += 1
    if "translate" in selected and result.get("translate"):
        lines += ["## 多语翻译", "", str(result["translate"]).strip(), ""]
        added += 1

    if added == 0:
        raise ValueError("所选部分还没有生成结果")

    lines += [
        "---",
        "",
        "本报告由 AI 生成，仅供参考。所有风险项需人工复核后方可对外使用。",
        "",
        "出海罗盘 SailCompass · 信风队 Tradewind",
    ]
    return "\n".join(lines)