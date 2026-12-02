"""四段流水线（后台任务体）：纯函数，去掉了 Request/HTTP 关注点。"""
import time
from uuid import uuid4

from ..agents import compliance_check, localize_listing, market_insight, opportunity_score, quality_check
from ..demo.builder import build_demo_result
from ..storage import memory as task_manager
from ..storage.repository import get_repository
from . import tools
from .compliance import compliance_markdown
from .opportunity import demo_opportunity_score
from .report_stream import PREVIEW_KEY, ReportPreview
from .rules import active_ruleset

DEMO_STEP_SECONDS = 0.6      # 每段模拟耗时：四段 2.4 秒，配合前端 1.5 秒轮询可在 3 秒内出结果

PIPELINE_STAGES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")

STAGE_PREREQUISITES: dict[str, tuple[str, ...]] = {
    "insight": (),
    "listing": ("insight",),
    "compliance": ("listing",),
    "quality": ("insight", "listing", "compliance"),
}


class MissingPrerequisiteError(RuntimeError):
    """起始段所需的前置结果缺失，供 HTTP 层同步返回 409。"""

    def __init__(self, stage: str, missing: tuple[str, ...]):
        self.stage = stage
        self.missing = tuple(missing)
        super().__init__(
            f"缺少「{stage}」的前置段落：{'、'.join(self.missing)}；请先生成前置段落后再重试"
        )


def has_result(task: dict, section: str) -> bool:
    """判断任务中某段落是否已有可复用的结果。"""
    value = (task.get("result") or {}).get(section)
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return value is not None


def write_compliance_snapshot(task_id: str, rules_version: int = 0) -> None:
    """合规结果落库后追加一条不可变快照，记录当时的四段版本、合规行与该次体检使用的规则集版本。"""
    repo = get_repository()
    section_versions = {section: repo.get_current_version(task_id, section) for section in PIPELINE_STAGES}
    repo.add_compliance_snapshot(
        task_id, section_versions, repo.get_compliance_rows(task_id), rules_version=rules_version
    )


def check_prerequisites(task: dict, start_stage: str) -> None:
    """校验起始段的前置结果均在，否则抛出 MissingPrerequisiteError。未知段视为无前置。"""
    missing = tuple(
        prereq
        for prereq in STAGE_PREREQUISITES.get(start_stage, ())
        if not has_result(task, prereq)
    )
    if missing:
        raise MissingPrerequisiteError(start_stage, missing)


def run_demo_pipeline(task_id: str, from_stage: str = "insight") -> None:
    """演示流水线：从 from_stage 起写入内置示例结果，前置段只读复用，全程不调用 LLM。"""
    start = from_stage if from_stage in PIPELINE_STAGES else PIPELINE_STAGES[0]
    start_idx = PIPELINE_STAGES.index(start)
    task = task_manager.get_task(task_id) or {}
    try:
        check_prerequisites(task, start)
    except MissingPrerequisiteError as exc:
        task_manager.update_task(task_id, status="failed", error=str(exc), failed_stage=start)
        return

    current_stage = start
    run_id = uuid4().hex
    try:
        info = task.get("info", {}) or {}
        # 一次体检只读一次规则集，演示结果的词库查询与快照版本都来自这次读取
        ruleset = active_ruleset()
        data = build_demo_result(info, ruleset)
        if start_idx == 0:
            task_manager.append_result(
                task_id, demo=True, demo_notice=data.get("demo_notice", ""), tool_trace=data.get("tool_trace", {})
            )
        else:
            task_manager.append_result(task_id, demo=True, demo_notice=data.get("demo_notice", ""))
        rows = [dict(row, action_status="待处理") for row in data.get("compliance", [])]
        steps = [
            ("insight", {"insight": data.get("insight", "")}),
            ("listing", {"listing": data.get("listing", "")}),
            ("compliance", {"compliance": rows, "compliance_raw": data.get("compliance_raw", "")}),
            ("quality", {"quality": data.get("quality", "")}),
        ]
        for index, (stage, patch) in enumerate(steps):
            if index < start_idx:
                continue
            current_stage = stage
            task_manager.update_task(task_id, stage=stage, progress=index + 1, **{PREVIEW_KEY: None})
            first_content = patch.get(stage, "")
            if stage == "compliance":
                first_content = compliance_markdown(first_content)
            if DEMO_STEP_SECONDS and first_content:
                for part in (first_content[:len(first_content) // 2], first_content):
                    task_manager.append_result(task_id, **{PREVIEW_KEY: {
                        "run_id": run_id, "section": stage, "text": part,
                    }})
                    time.sleep(DEMO_STEP_SECONDS / 2)
            task_manager.append_result(task_id, **patch)
            task_manager.set_section_time(task_id, stage)
            task_manager.set_current_version(task_id, stage, 1)
            task_manager.add_revision(task_id, stage, first_content, "首次直出", version=1)
            if stage == "compliance":
                write_compliance_snapshot(task_id, rules_version=ruleset["version"])
        if task.get("opportunity_score") is None:
            scored = demo_opportunity_score(data.get("insight", ""))
            task_manager.update_task(
                task_id,
                opportunity_score=scored["score"],
                opportunity_reason=scored["reason"],
                opportunity_recommendation=scored.get("recommendation") or "",
            )
        task_manager.update_task(task_id, status="done", stage="", progress=4, **{PREVIEW_KEY: None})
    except Exception as e:
        # 演示数据缺失/损坏：明确记为失败并保留中文原因与失败段，不抛 500
        task_manager.update_task(
            task_id, status="failed", error=f"演示数据不可用：{e}", failed_stage=current_stage
        )


def run_pipeline(task_id: str, info: dict, cfg=None, from_stage: str = "insight") -> None:
    """后台四段流水线：从 from_stage 起执行，前置段只读复用；任一段失败即停并记失败段。"""
    start = from_stage if from_stage in PIPELINE_STAGES else PIPELINE_STAGES[0]
    start_idx = PIPELINE_STAGES.index(start)
    task = task_manager.get_task(task_id) or {}
    try:
        check_prerequisites(task, start)
    except MissingPrerequisiteError as exc:
        task_manager.update_task(task_id, status="failed", error=str(exc), failed_stage=start)
        return

    result = task.get("result") or {}
    insight = result.get("insight")
    listing = result.get("listing")
    rows = result.get("compliance")
    word_result = None
    ruleset = None
    current_stage = start
    run_id = uuid4().hex
    try:
        task_manager.append_result(task_id, demo=False, demo_notice="")
        for index, stage in enumerate(PIPELINE_STAGES):
            if index < start_idx:
                continue
            current_stage = stage
            task_manager.update_task(task_id, stage=stage, progress=index + 1, **{PREVIEW_KEY: None})
            preview = ReportPreview(task_manager, task_id, run_id, stage)

            if stage == "insight":
                # 市场洞察（llm 上下文仅包住模型调用，finally 必清）
                with preview.capture():
                    insight = market_insight(info, cfg=cfg)
                task_manager.append_result(task_id, insight=insight)
                task_manager.set_section_time(task_id, "insight")
                task_manager.set_current_version(task_id, "insight", 1)
                task_manager.add_revision(task_id, "insight", insight, "首次直出", version=1)

            elif stage == "listing":
                # 上架文案（中文）
                with preview.capture():
                    listing = localize_listing(info, insight, cfg=cfg)
                # 本次体检的规则集在此固定，合规段复用同一版本
                ruleset = active_ruleset()
                word_result = tools.check_text(listing, info.get("platform", ""), ruleset)
                task_manager.append_result(task_id, listing=listing, tool_trace={
                    "word_check": word_result, "vision": False, "image": False, "export": False,
                })
                task_manager.set_section_time(task_id, "listing")
                task_manager.set_current_version(task_id, "listing", 1)
                task_manager.add_revision(task_id, "listing", listing, "首次直出", version=1)

            elif stage == "compliance":
                # 合规体检（rows 结构化 + raw 原文留证）；复用 listing 时现算 word_result
                if ruleset is None:
                    ruleset = active_ruleset()
                if word_result is None:
                    word_result = tools.check_text(listing, info.get("platform", ""), ruleset)
                with preview.capture():
                    rows, raw = compliance_check(info, listing, cfg=cfg, word_result=word_result)
                task_manager.append_result(task_id, compliance=rows, compliance_raw=raw)
                task_manager.set_section_time(task_id, "compliance")
                task_manager.set_current_version(task_id, "compliance", 1)
                task_manager.add_revision(task_id, "compliance", compliance_markdown(rows), "首次直出", version=1)
                write_compliance_snapshot(task_id, rules_version=ruleset["version"])

            elif stage == "quality":
                # 交叉质检（rows 复用合规段结果）
                with preview.capture():
                    quality = quality_check(info, insight, listing, rows, cfg=cfg)
                task_manager.append_result(task_id, quality=quality)
                task_manager.set_section_time(task_id, "quality")
                task_manager.set_current_version(task_id, "quality", 1)
                task_manager.add_revision(task_id, "quality", quality, "首次直出", version=1)

        if task.get("opportunity_score") is None:
            try:
                scored = opportunity_score(insight, info, cfg=cfg)
            except Exception:
                scored = None
            if scored and isinstance(scored.get("score"), int):
                task_manager.update_task(
                    task_id,
                    opportunity_score=scored["score"],
                    opportunity_reason=scored.get("reason", ""),
                    opportunity_recommendation=scored.get("recommendation") or "",
                )
            else:
                task_manager.update_task(
                    task_id,
                    opportunity_score=None,
                    opportunity_reason="",
                    opportunity_recommendation="",
                )
        task_manager.update_task(task_id, status="done", stage="", progress=4, **{PREVIEW_KEY: None})
    except Exception as e:
        task_manager.update_task(task_id, status="failed", error=str(e), failed_stage=current_stage)
