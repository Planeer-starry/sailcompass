"""M4a v1 段落路由：改写 / 版本列表 / 回退 / 删除历史 / 重算质检。

业务全部复用 domain.revision，api 层只做请求校验、响应组装与错误模型转换。
"""
import time
from collections.abc import Callable
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from ...agents import llm_config
from ...domain.agent_audit import RUN_LEASE_SECONDS
from ...domain.revision import (
    delete_revisions_business,
    recheck_quality_business,
    restore_business,
    revise as revise_business,
)
from ...domain.revision_impact import revision_impact
from ...storage.repository import MAX_REVISIONS, get_repository
from ._deps import agent_cfg, force_demo
from ._access import require_task
from .errors import ApiError
from .schemas import RevisionVersionsRequest, SectionPatchRequest

router = APIRouter()

WRITABLE_SECTIONS = ("product", "insight", "listing", "quality")
REVISION_FIELDS = ("section", "content", "quality", "revision", "previous")


class RevisionImpactRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    content: str = Field(min_length=1, max_length=100_000)
    original: str | None = Field(default=None, max_length=100_000)


class ChangedField(BaseModel):
    field: str
    label: str
    before: str
    after: str
    submitted: str
    conflict: bool


class RevisionImpactResponse(BaseModel):
    section: Literal["product", "insight", "listing"]
    current_version: int
    kind: Literal["unchanged", "formatting", "facts_changed", "uncertain"]
    changes: list[ChangedField]
    reused: list[Literal["product", "insight", "listing"]]
    needs_review: list[Literal["product", "insight", "listing", "compliance"]]
    requires_recheck: bool
    reason: str
    next_step: str


@router.post("/api/v1/tasks/{task_id}/sections/{section}/impact", response_model=RevisionImpactResponse)
def preview_revision_impact(
    task_id: str, section: Literal["product", "insight", "listing"],
    req: RevisionImpactRequest, request: Request, response: Response,
):
    """只读比对当前报告和草稿，不写版本、不调用模型，也不替代保存后的合规核验。"""
    task = require_task(request, task_id)
    if task.get("workflow_version") != 2:
        raise ApiError("VALIDATION_ERROR", "仅四段报告支持改稿影响预览", 400)
    if not req.content.strip():
        raise ApiError("VALIDATION_ERROR", "请填写完整的修改后正文", 400)
    current = (task.get("result") or {}).get(section)
    if task.get("status") != "done" or not isinstance(current, str) or not current.strip():
        raise ApiError("SECTION_UNAVAILABLE", "报告完成后可以预览修改影响", 409)
    repo = get_repository()
    version = repo.get_current_version(task_id, section)
    if ((req.original is not None and current != req.original)
            or repo.get_section_content_by_version(task_id, section, version) != current):
        raise ApiError("REVISION_CONFLICT", "当前版本已变化，请刷新报告再比对", 409)
    response.headers["Cache-Control"] = "private, no-store"
    return revision_impact(task, section, version, req.content)


class ReportFeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    submission_id: UUID
    rating: Literal["helpful", "needs_improvement"]
    comment: str = Field(default="", max_length=500)


@router.post("/api/v1/tasks/{task_id}/sections/{section}/feedback")
def submit_feedback(
    task_id: str,
    section: Literal["product", "insight", "listing", "compliance", "quality"],
    req: ReportFeedbackRequest,
    request: Request,
) -> dict[str, str]:
    task = require_task(request, task_id)
    result = task.get("result") or {}
    content = result.get(section)
    if section == "compliance":
        content = content or result.get("compliance_raw")
    if task.get("status") != "done" or not content or isinstance(content, str) and not content.strip():
        raise ApiError("SECTION_UNAVAILABLE", "该段生成后可提交反馈。", 409)

    feedback_id = str(req.submission_id)
    if not get_repository().add_report_feedback(feedback_id, task_id, section, req.rating, req.comment):
        raise ApiError("FEEDBACK_CONFLICT", "该提交标识已使用，请重新提交。", 409)
    return {"id": feedback_id}


def raise_domain_error(payload: dict) -> None:
    """domain 层失败 dict（status/ok/error）→ 统一 ApiError；版本上限映射 409 REVISION_LIMIT。"""
    status = int(payload.get("status") or 400)
    message = str(payload.get("error") or "请求失败")
    if status == 400 and "个版本" in message:
        raise ApiError("REVISION_LIMIT", message, 409)
    code = {400: "VALIDATION_ERROR", 404: "NOT_FOUND", 409: "AUDIT_VERSION_PROTECTED"}.get(status, "INTERNAL_ERROR")
    raise ApiError(code, message, status)


def _write_section(task_id: str, task: dict, write: Callable[[], dict],
                   *, expected_original: tuple[str, str] | None = None) -> dict:
    if task.get("workflow_version") != 2:
        return write()
    repo = get_repository()
    reservation = {"id": uuid4().hex, "expires_at": time.time() + RUN_LEASE_SECONDS}
    # Preserve the live compliance review rather than reinstalling the request's older task snapshot.
    if not repo.claim_report_retry(task_id, None, reservation=reservation, expected_original=expected_original):
        latest = repo.get_task(task_id)
        if expected_original and latest and (latest.get("result") or {}).get(expected_original[0]) != expected_original[1]:
            raise ApiError("REVISION_VERSION_CONFLICT", "正文已有新版本，未覆盖。请保留草稿并刷新报告后再比对", 409)
        raise ApiError("REPORT_EXECUTION_IN_PROGRESS", "工作流执行结束后可以编辑或回退段落", 409)
    from ...storage.report_jobs import ExecutionLeaseLost, worker
    token = worker.set((task_id, reservation["id"]))
    try:
        try:
            return write()
        finally:
            repo.update_task(task_id, status=task["status"], stage=task["stage"], error=task["error"],
                             _agent_lease=None, failed_stage=(task.get("result") or {}).get("failed_stage", ""))
    except ExecutionLeaseLost as exc:
        raise ApiError("REVISION_VERSION_CONFLICT", "编辑已超时或任务已变化，请刷新并核对最新版本", 409) from exc
    finally:
        worker.reset(token)


def _reject_quality_for_v2(task: dict) -> None:
    """M28：v2 任务没有 quality 段，quality 的改写/回退/删除版本/重算一律 400 零写入。"""
    if int(task.get("workflow_version", 1)) == 2:
        raise ApiError("VALIDATION_ERROR", "v2 流程没有 quality 段", 400, {"field": "section"})


@router.patch("/api/v1/tasks/{task_id}/sections/{section}")
def patch_section_v1(task_id: str, section: str, req: SectionPatchRequest, request: Request):
    """整段改写：优先 instruction（模型改写并重算质检），仅 content 时直接替换内容。"""
    if section == "quality":
        # M28：v2 没有 quality 段；版本判断先于既有 WRITABLE 校验
        _reject_quality_for_v2(require_task(request, task_id))
    if section not in WRITABLE_SECTIONS:
        if section == "compliance":
            raise ApiError("VALIDATION_ERROR", "合规表是结构化结果，不支持整段改写；可修改上架文案后重新生成", 400)
        raise ApiError("VALIDATION_ERROR", "未知段落：" + section, 400)
    instruction = (req.instruction or "").strip()
    content = req.content if req.content and str(req.content).strip() else None
    if not instruction and content is None:
        raise ApiError("VALIDATION_ERROR", "请先写一句要怎么改", 400)
    task = require_task(request, task_id)
    if req.original is not None and (task.get("workflow_version") != 2 or instruction or content is None):
        raise ApiError("VALIDATION_ERROR", "原稿比对只适用于直接编辑当前版正文", 400)
    cfg = llm_config.resolve_llm_config(request)
    demo = force_demo(request) or not llm_config.text_ready(cfg)
    # 与续跑、重核验一致：演示报告不能因为之后配置了模型而变成真实调用。
    if task.get("workflow_version") == 2 and (task.get("result") or {}).get("demo") is True:
        demo = True
    if task.get("workflow_version") == 2 and instruction and (task.get("result") or {}).get("demo") is False and demo:
        raise ApiError("MODEL_UNAVAILABLE", "真实报告需要可用的模型执行改写，也可直接编辑正文", 503)
    payload = _write_section(task_id, task, lambda: revise_business(
        task_id, section, instruction, demo=demo, cfg=agent_cfg(cfg), content=content,
    ), expected_original=(section, req.original) if req.original is not None else None)
    if payload.get("status"):
        raise_domain_error(payload)
    body = {field: payload.get(field) for field in REVISION_FIELDS}
    if demo:
        body["demo"] = True
    return body


@router.get("/api/v1/tasks/{task_id}/sections/{section}/revisions")
def list_revisions_v1(task_id: str, section: str, request: Request):
    """某段当前内容与历史版本（升序，含首版）。"""
    repo = get_repository()
    task = require_task(request, task_id)
    result = task.get("result") or {}
    return {
        "current": result.get(section, ""),
        "current_time": repo.get_section_time(task_id, section) or task.get("created"),
        "current_version": repo.get_current_version(task_id, section),
        "history": repo.get_revisions(task_id, section),
        "limit": MAX_REVISIONS,
    }


@router.post("/api/v1/tasks/{task_id}/sections/{section}/revisions/{version}/restore")
def restore_revision_v1(task_id: str, section: str, version: int, request: Request):
    """回退到历史版本：当前版先补存历史，再恢复目标内容。"""
    task = require_task(request, task_id)
    if section == "quality":
        _reject_quality_for_v2(task)
    payload = _write_section(task_id, task, lambda: restore_business(task_id, section, version))
    if payload.get("status"):
        raise_domain_error(payload)
    return {"section": payload.get("section", section), "content": payload.get("content", "")}


@router.delete("/api/v1/tasks/{task_id}/sections/{section}/revisions")
def delete_revisions_v1(task_id: str, section: str, req: RevisionVersionsRequest, request: Request):
    """删除指定历史版本（可多选）；当前版不在历史里，不受影响。"""
    task = require_task(request, task_id)
    if section == "quality":
        _reject_quality_for_v2(task)
    payload = _write_section(task_id, task, lambda: delete_revisions_business(task_id, section, req.versions))
    if payload.get("status"):
        raise_domain_error(payload)
    return {"removed": payload["removed"], "history": payload["history"]}


@router.post("/api/v1/tasks/{task_id}/quality/recheck")
def recheck_quality_v1(task_id: str, request: Request):
    """只重算第 4 段质检，不改前两段；成功后清除 quality 的待复核标记。"""
    # M28：该端点即 quality 段重算，v2 任务一律 400 零写入
    _reject_quality_for_v2(require_task(request, task_id))
    cfg = llm_config.resolve_llm_config(request)
    demo = force_demo(request) or not llm_config.text_ready(cfg)
    payload = recheck_quality_business(task_id, demo=demo, cfg=agent_cfg(cfg))
    if payload.get("status"):
        raise_domain_error(payload)
    return {field: payload.get(field) for field in ("quality", "revision", "demo", "history_full")}
