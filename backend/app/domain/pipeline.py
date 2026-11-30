"""四段流水线（后台任务体）：纯函数，去掉了 Request/HTTP 关注点。"""
import time

from ..agents import compliance_check, localize_listing, market_insight, quality_check
from ..demo.builder import build_demo_result
from ..storage import memory as task_manager
from ..storage.llm_trace import clear_llm_context, set_llm_context
from . import tools
from .compliance import compliance_markdown

DEMO_STEP_SECONDS = 0.6      # 每段模拟耗时：四段 2.4 秒，配合前端 1.5 秒轮询可在 3 秒内出结果


def run_demo_pipeline(task_id: str) -> None:
    """演示流水线：四段依次推进进度并写入内置示例结果，全程不调用 LLM"""
    try:
        task = task_manager.get_task(task_id) or {}
        info = task.get("info", {}) or {}
        data = build_demo_result(info)
        task_manager.append_result(task_id, demo=True, demo_notice=data.get("demo_notice", ""), tool_trace=data.get("tool_trace", {}))
        rows = [dict(row, action_status="待处理") for row in data.get("compliance", [])]
        steps = [
            ("insight", {"insight": data.get("insight", "")}),
            ("listing", {"listing": data.get("listing", "")}),
            ("compliance", {"compliance": rows, "compliance_raw": data.get("compliance_raw", "")}),
            ("quality", {"quality": data.get("quality", "")}),
        ]
        for index, (stage, patch) in enumerate(steps, start=1):
            task_manager.update_task(task_id, stage=stage, progress=index)
            time.sleep(DEMO_STEP_SECONDS)
            task_manager.append_result(task_id, **patch)
            task_manager.set_section_time(task_id, stage)
            task_manager.set_current_version(task_id, stage, 1)
            first_content = patch.get(stage, "")
            if stage == "compliance":
                first_content = compliance_markdown(first_content)
            task_manager.add_revision(task_id, stage, first_content, "首次直出", version=1)
        task_manager.update_task(task_id, status="done", stage="")
    except Exception as e:
        # 演示数据缺失/损坏：明确记为失败并保留中文原因，不抛 500
        task_manager.update_task(task_id, status="failed", error=f"演示数据不可用：{e}")


def run_pipeline(task_id: str, info: dict, cfg=None) -> None:
    """后台四段流水线：任一段失败即停并记 error，已完成结果保留"""
    try:
        # 第 1 段：市场洞察（llm 上下文仅包住模型调用，finally 必清）
        task_manager.update_task(task_id, stage="insight", progress=1)
        set_llm_context(task_id, "insight")
        try:
            insight = market_insight(info, cfg=cfg)
        finally:
            clear_llm_context()
        task_manager.append_result(task_id, insight=insight)
        task_manager.set_section_time(task_id, "insight")
        task_manager.set_current_version(task_id, "insight", 1)
        task_manager.add_revision(task_id, "insight", insight, "首次直出", version=1)

        # 第 2 段：上架文案（中文）
        task_manager.update_task(task_id, stage="listing", progress=2)
        set_llm_context(task_id, "listing")
        try:
            listing = localize_listing(info, insight, cfg=cfg)
        finally:
            clear_llm_context()
        word_result = tools.check_text(listing, info.get("platform", ""))
        task_manager.append_result(task_id, listing=listing, tool_trace={
            "word_check": word_result, "vision": False, "image": False, "export": False,
        })
        task_manager.set_section_time(task_id, "listing")
        task_manager.set_current_version(task_id, "listing", 1)
        task_manager.add_revision(task_id, "listing", listing, "首次直出", version=1)

        # 第 3 段：合规体检（rows 结构化 + raw 原文留证）
        task_manager.update_task(task_id, stage="compliance", progress=3)
        set_llm_context(task_id, "compliance")
        try:
            rows, raw = compliance_check(info, listing, cfg=cfg, word_result=word_result)
        finally:
            clear_llm_context()
        task_manager.append_result(task_id, compliance=rows, compliance_raw=raw)
        task_manager.set_section_time(task_id, "compliance")
        task_manager.set_current_version(task_id, "compliance", 1)
        task_manager.add_revision(task_id, "compliance", compliance_markdown(rows), "首次直出", version=1)

        # 第 4 段：交叉质检
        task_manager.update_task(task_id, stage="quality", progress=4)
        set_llm_context(task_id, "quality")
        try:
            quality = quality_check(info, insight, listing, rows, cfg=cfg)
        finally:
            clear_llm_context()
        task_manager.append_result(task_id, quality=quality)
        task_manager.set_section_time(task_id, "quality")
        task_manager.set_current_version(task_id, "quality", 1)
        task_manager.add_revision(task_id, "quality", quality, "首次直出", version=1)

        task_manager.update_task(task_id, status="done", stage="")
    except Exception as e:
        task_manager.update_task(task_id, status="failed", error=str(e))