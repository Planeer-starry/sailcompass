"""M3a v1 tasks 路由：创建 / 列表 / 详情 / 重试 + 合规落库 + 导出 gate。

全部逻辑复用旧 service（pipeline / compliance / exporters / storage），api 层只做
请求校验、响应形状组装与错误模型转换。
"""
import re
import threading
import time
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from ... import auth
from ...agents import llm_config

from ...domain import plan_limits
from ...domain.agent_audit import fingerprint, recoverable_run, repair_budget
from ...domain.compliance import compliance_markdown
from ...domain.pipeline import (
    MissingPrerequisiteError,
    check_prerequisites,
    run_demo_pipeline,
    run_pipeline,
    snapshot_sections_for,
    stages_for,
)
from ...domain.report_stream import PREVIEW_KEY
from ...domain.report_jobs import reserve_report, run_reserved
from ...domain.release_review import SOURCES, evaluate_review
from ...domain.usage import summarize_usage
from ...exporters import docx as docx_exporter
from ...exporters import markdown as markdown_exporter
from ...exporters import pdf as pdf_exporter
from ...storage.repository import MAX_TASKS, PENDING_STATUS, RISKY_LEVELS, get_repository
from ._deps import agent_cfg, force_demo
from ._access import owner_key, owner_scope, require_task, viewer
from .errors import ApiError
from .schemas import (
    ComplianceStatusRequest,
    ExportRequest,
    RetryRequest,
    TaskCreateOut,
    TaskCreateRequest,
    TaskDetailOut,
    TaskListOut,
    TaskRetryOut,
    TaskUsageResponse,
    generate_to_info,
)

router = APIRouter()

# M24a：product 放开导出白名单（v2 五段流程的导出 gate）
ALLOWED_SECTIONS = {"product", "insight", "listing", "compliance", "quality", "translate"}
ALLOWED_COMPLIANCE_STATUS = {"待处理", "已整改", "不适用", "已确认"}
MD_MIME = "text/markdown; charset=utf-8"

# 红黄待处理判定复用仓储常量，保证与 pending_compliance_count 同规则
PENDING_STATUSES = PENDING_STATUS


# 进程内重跑标记：同一任务任一时刻最多一个重跑，检查与占位原子完成
_retry_guard = threading.Lock()
_retry_inflight: set[str] = set()


def try_begin_retry(task_id: str) -> bool:
    """占位某任务的重跑标记；已存在返回 False，否则加入并返回 True。"""
    with _retry_guard:
        if task_id in _retry_inflight:
            return False
        _retry_inflight.add(task_id)
        return True


def end_retry(task_id: str) -> None:
    """释放重跑标记，允许后续再次重试。"""
    with _retry_guard:
        _retry_inflight.discard(task_id)


def _run_retry(task_id: str, info: dict, start: str, forced: bool, cfg: dict, cfg_for_agent,
               reservation: dict | None = None) -> None:
    """后台执行重跑：演示/真实分流，结束时务必释放重跑标记。"""
    try:
        demo = forced or not llm_config.text_ready(cfg)
        callback = run_demo_pipeline if demo else run_pipeline
        args = () if demo else (info, cfg_for_agent)
        if reservation:
            run_reserved(task_id, reservation, callback, *args, from_stage=start)
        else:
            callback(task_id, *args, from_stage=start)
    finally:
        end_retry(task_id)


def _task_brief(task_id: str, task: dict) -> dict:
    """任务轻量视图：创建 / 重试后的即时快照（后台流水线尚未执行）。"""
    return {
        "id": task_id,
        "status": task["status"],
        "stage": task["stage"],
        "progress": task["progress"],
        "error": task["error"],
        "created": task["created"],
        "info": task["info"],
        "workflow_version": int(task.get("workflow_version", 1)),
    }


def _safe_name(product, limit=None) -> str:
    """文件名安全化：Windows 非法字符替换下划线，可按格式截断长度。"""
    cleaned = re.sub(r'[/\\:*?"<>|]', "_", str(product or "")).strip() or "未命名产品"
    return cleaned[:limit] if limit else cleaned


def _file_response(data: bytes, info: dict, suffix: str, media_type: str, limit=None):
    """按旧命名规则下载：出海罗盘报告_<产品>_<日期>.<后缀>。"""
    filename = "出海罗盘报告_%s_%s.%s" % (
        _safe_name(info.get("product"), limit),
        time.strftime("%Y%m%d", time.localtime(info.get("created") or time.time())),
        suffix,
    )
    headers = {"Content-Disposition": "attachment; filename*=UTF-8''%s" % quote(filename)}
    return StreamingResponse(iter([data]), media_type=media_type, headers=headers)


def _pending_from_rows(rows: list) -> int:
    """按快照合规行计算红黄待处理数，规则与 pending_compliance_count 一致。"""
    return sum(
        1
        for r in rows
        if r.get("risk_level") in RISKY_LEVELS
        and (r.get("action_status") or PENDING_STATUSES) == PENDING_STATUSES
    )


def _require_current_export(repo, task_id: str, task: dict) -> None:
    """显式选中当前版本与默认导出都要检查现时状态，包括快照创建后重开的风险。"""
    serial = int(task.get("workflow_version", 1)) == 2
    if serial:
        state = (task.get("compliance_review") or {}).get("state")
        if state == "stale":
            raise ApiError("COMPLIANCE_REVIEW_STALE", "前三步内容已更新，请重新核验后导出",
                           422, {"state": "stale"})
        if state != "current":
            raise ApiError("COMPLIANCE_REVIEW_PENDING", "等待合规检测完成对前三步的核验",
                           422, {"state": "pending"})
    pending = repo.pending_compliance_count(task_id)
    if pending > 0:
        raise ApiError("COMPLIANCE_PENDING", f"还有 {pending} 项红黄风险待处理", 422, {"pending": pending})
    if serial and task.get("status") != "done":
        raise ApiError("COMPLIANCE_REVIEW_PENDING", "等待工作流完成核验后导出", 422, {"state": "pending"})


def _snapshot_audit(snapshot: dict, result: dict) -> tuple[dict | None, bool]:
    """同一份正文和三项 checks 可能产生不同的独立发现，不能用最新一轮替代当时审查。"""
    versions = {key: snapshot["section_versions"][key] for key in SOURCES}
    signature = fingerprint(snapshot.get("checks"))
    matches = [
        record for record in (result.get("agent_audits") or [])
        if record.get("task_id") == snapshot["task_id"] and record.get("source_versions") == versions
        and record.get("rules_version") == snapshot["rules_version"] and record.get("checks_hash") == signature
    ]
    if "audit_id" in snapshot:
        # 已绑定的快照缺失审查记录时不得降级使用旧逻辑。
        matches = [a for a in matches if snapshot["audit_id"] and a.get("audit_id") == snapshot["audit_id"]]
    else:
        # 旧版没有审查历史时沿用原来的 checks + 规则门槛；不可借用快照之后的审查。
        matches = [a for a in matches if a.get("reviewed_at", 0) <= snapshot["created_at"]]
        if not matches:
            return None, True
        runs = [r for r in (result.get("agent_runs") or []) if r.get("section") == "compliance"
                and r.get("input_versions") == versions and r.get("state") == "completed"]
        if runs:
            matches = [a for a in matches if any(
                r.get("output_version") == snapshot["section_versions"]["compliance"]
                and (r.get("started_at") or 0) <= a.get("reviewed_at", 0) <= (r.get("finished_at") or 0)
                for r in runs
            )]
    if len(matches) != 1 or not isinstance(matches[0].get("observations"), list):
        return None, False
    return matches[0], True


def _release_review(repo, task_id: str, task: dict, versions: dict | None = None):
    effective = {section: (versions or {}).get(section) or repo.get_current_version(task_id, section)
                 for section in snapshot_sections_for(2)}
    snapshot = repo.get_compliance_snapshot(task_id, effective)
    demo = bool((task.get("result") or {}).get("demo"))
    bodies = {section: repo.get_section_content_by_version(task_id, section, effective[section]) for section in SOURCES}
    if versions is None:
        result = task.get("result") or {}
        if any(bodies[section] != result.get(section) for section in SOURCES):
            snapshot = None
    rows = (snapshot or {}).get("rows") or []
    if snapshot and snapshot["rules_version"] != repo.get_rules_version() and not demo:
        snapshot = None
    audit = None
    if snapshot and not demo:
        audit, matched = _snapshot_audit(snapshot, task.get("result") or {})
        if not matched:
            snapshot = None  # 复用缺失核验证据的 NEEDS_REVIEW 状态与导出门禁。
    checks = (snapshot or {}).get("checks")
    gate = evaluate_review(checks, rows, bodies, effective, demo=demo, info=task.get("info") or {},
                           observations=audit["observations"] if audit else None)
    if audit:
        gate["audit_id"] = audit["audit_id"]
    gate["rules_version"] = snapshot["rules_version"] if snapshot else None
    sources = (task.get("result") or {}).get("review_sources") or {}
    gate["evidence"] = list(sources.get("items") or []) if (
        snapshot is not None and sources.get("audit_id") == snapshot.get("audit_id")
        and sources.get("rules_version") == gate["rules_version"]
        and sources.get("versions") == gate["versions"]
    ) else []
    return gate, bodies, rows, checks


def _require_release(gate: dict) -> None:
    status = gate["overall_status"]
    if status in {"BLOCKED", "NEEDS_REVIEW"}:
        raise ApiError("COMPLIANCE_RELEASE_" + status,
                       "仍有重大风险，请修订正文后重新核验。" if status == "BLOCKED"
                       else "核验证据不足或已失效，请核对正文与来源后重新核验。",
                       422, {"overall_status": status, "findings": gate["findings"][:12]})


def _schedule_pipeline(repo, task_id: str, info: dict, forced: bool, cfg, background_tasks) -> None:
    """复用生成逻辑：强制/无文本配置走示例流水线，否则跑真实四段流水线。"""

    reservation = reserve_report()
    demo = forced or not llm_config.text_ready(cfg)
    repo.append_result(task_id, _agent_lease=reservation, demo=demo)
    if demo:
        background_tasks.add_task(run_reserved, task_id, reservation, run_demo_pipeline)
    else:
        background_tasks.add_task(run_reserved, task_id, reservation, run_pipeline, info, agent_cfg(cfg))


def _ensure_report_quota(identity: str, owner_id: str, repo) -> None:
    """M51：已登录普通账号创建商品项目（报告）前的额度硬校验（项目数 + 当月分析次数）。"""
    if identity != "user" or not owner_id:
        return  # 管理员 / 访客 / legacy / machine 不受账号额度限制
    try:
        plan_limits.ensure_project_quota(owner_id, repo)
    except plan_limits.QuotaExceeded as exc:
        raise ApiError("PLAN_LIMIT_REACHED", exc.message, 403, exc.details) from exc


@router.post("/api/v1/tasks", response_model=TaskCreateOut)
def create_task_v1(
    req: TaskCreateRequest, background_tasks: BackgroundTasks, request: Request
):
    """创建任务并立刻返回任务快照；生成在后台执行（复用旧 /api/generate 逻辑）。"""
    if not req.product.strip():
        raise ApiError("VALIDATION_ERROR", "请先填写产品名称", 400)
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    info = generate_to_info(req)
    repo = get_repository()
    identity = viewer(request)
    owner_id = owner_key(request)
    request_key = request.headers.get("Idempotency-Key")
    if request_key is None:
        _ensure_report_quota(identity, owner_id, repo)
        task_id = repo.create_task(owner_id=owner_id)
        repo.update_task(task_id, info=info)
    else:
        try:
            key = str(UUID(request_key))
        except ValueError as exc:
            raise ApiError("VALIDATION_ERROR", "Idempotency-Key 必须为 UUID", 400) from exc
        task_id = fingerprint(["report-create", owner_id or identity, key])[:32]
        request_hash = fingerprint([info, forced])
        # 幂等重放先于额度校验：同 Idempotency-Key 重试不会因额度变化被误拒
        if repo.get_task(task_id) is not None:
            existing = require_task(request, task_id)
            if (existing.get("result") or {}).get("_request_hash") != request_hash:
                raise ApiError("IDEMPOTENCY_CONFLICT", "提交标识已用于另一份报告", 409)
            return {"task": _task_brief(task_id, existing)}
        _ensure_report_quota(identity, owner_id, repo)
        if not repo.create_task_once(task_id, owner_id, info, request_hash):
            existing = require_task(request, task_id)
            if (existing.get("result") or {}).get("_request_hash") != request_hash:
                raise ApiError("IDEMPOTENCY_CONFLICT", "提交标识已用于另一份报告", 409)
            return {"task": _task_brief(task_id, existing)}
    _schedule_pipeline(repo, task_id, info, forced, cfg, background_tasks)
    return {"task": _task_brief(task_id, repo.get_task(task_id))}


@router.get("/api/v1/tasks", response_model=TaskListOut)
def list_tasks_v1(request: Request, limit: int = 10):
    """任务列表：按创建时间倒序，按当前会话可见范围过滤。"""
    return {"tasks": get_repository().list_tasks(limit, owner_id=owner_scope(request))}


@router.get("/api/v1/tasks/export-mine", response_class=JSONResponse)
def export_my_reports(request: Request):
    """下载当前登录账号的报告资料、正文与风险状态（JSON）。"""
    viewer(request)
    owner_id = auth.current_user_id(request)
    if not owner_id:
        raise ApiError("UNAUTHORIZED", "请先登录后再导出报告数据", 401)

    repo = get_repository()
    reports = []
    for entry in repo.list_tasks(MAX_TASKS, owner_id=owner_id):
        task_id = entry["id"]
        task = repo.get_task(task_id)
        if task is None or task.get("owner_id") != owner_id:
            continue
        detail = _task_detail(repo, task_id, task)
        detail.pop("error", None)
        reports.append(detail)
    return JSONResponse(
        {"version": 1, "exported_at": time.time(), "task_count": len(reports), "tasks": reports},
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=sailcompass-reports.json",
        },
    )


def _task_detail(repo, task_id: str, task: dict) -> dict:
    result = task.get("result") or {}
    if int(task.get("workflow_version", 1)) == 2:
        # M28：v2 详情只出四段不含 quality；review 为 current 且 checks 非空时
        # 合规正文追加「质检结论」小节（pending/stale 对应旧版本结论，不追加防误导）
        review = task.get("compliance_review") or {}
        checks = (
            review.get("checks")
            if review.get("state") == "current" and review.get("checks")
            else None
        )
        sections = {
            "product": str(result.get("product") or ""),
            "insight": result.get("insight", ""),
            "listing": result.get("listing", ""),
            "compliance": compliance_markdown(result.get("compliance") or [], checks=checks),
        }
    else:
        sections = {
            "product": str(result.get("product") or ""),
            "insight": result.get("insight", ""),
            "listing": result.get("listing", ""),
            "compliance": compliance_markdown(result.get("compliance") or []),
            "quality": result.get("quality", ""),
        }
    return {
        "id": task_id,
        "status": task["status"],
        "stage": task["stage"],
        "progress": task["progress"],
        "error": task["error"],
        "created": task["created"],
        "info": task["info"],
        "opportunity_score": task.get("opportunity_score"),
        "opportunity_recommendation": task.get("opportunity_recommendation", ""),
        "sections": sections,
        "needs_review": list(task.get("needs_review") or []),
        "compliance_rows": repo.get_compliance_rows(task_id),
        "demo": bool(result.get("demo", False)),
        "demo_notice": result.get("demo_notice", ""),
        "workflow_version": int(task.get("workflow_version", 1)),
        # M27：合规核验状态（v2 任务为结构 dict 或 pending 默认，v1 任务为 None）
        "compliance_review": task.get("compliance_review"),
    }


@router.get("/api/v1/tasks/{task_id}", response_model=TaskDetailOut)
def get_task_v1(task_id: str, request: Request):
    """任务详情超集：product 空段占位 + 四段文本 + 合规 Markdown + 含 row_key 的合规行。"""
    repo = get_repository()
    task = require_task(request, task_id)
    return {"task": _task_detail(repo, task_id, task)}


def _trace_call(row: dict) -> dict:
    """单条 llm_call → trace 视图：数值 0 与空字符串归一为 None。"""

    def _clean(value):
        if value is None or value == "" or value == 0:
            return None
        return value

    return {
        "section": _clean(row.get("section")),
        "capability": _clean(row.get("capability")),
        "provider": _clean(row.get("provider")),
        "model": _clean(row.get("model")),
        "prompt_version": _clean(row.get("prompt_version")),
        "latency_ms": _clean(row.get("latency_ms")),
        "tokens_in": _clean(row.get("tokens_in")),
        "tokens_out": _clean(row.get("tokens_out")),
        "status": _clean(row.get("status")),
        "error": _clean(row.get("error")),
        "created_at": _clean(row.get("created_at")),
    }


@router.get("/api/v1/tasks/{task_id}/trace")
def get_task_trace_v1(task_id: str, request: Request):
    """任务 LLM 调用证据：按任务读取 llm_call 记录 + result.tool_trace（只读）。"""
    repo = get_repository()
    task = require_task(request, task_id)
    tool_trace = (task.get("result") or {}).get("tool_trace")
    tools = tool_trace if isinstance(tool_trace, dict) else {}
    return {
        "calls": [_trace_call(row) for row in repo.list_llm_calls(task_id)],
        "tools": tools,
    }


@router.get("/api/v1/tasks/{task_id}/execution")
def task_execution_v1(task_id: str, request: Request, response: Response):
    repo = get_repository()
    task = require_task(request, task_id)
    response.headers["Cache-Control"] = "private, no-store"
    result = task.get("result") or {}
    runs = result.get("agent_runs") or []
    gate = None
    if int(task.get("workflow_version", 1)) == 2 and task.get("status") == "done":
        gate = _release_review(repo, task_id, task)[0]
        gate["pending_count"] = repo.pending_compliance_count(task_id)
        if (task.get("compliance_review") or {}).get("state") != "current":
            gate["overall_status"] = "NEEDS_REVIEW"
            gate["human_review_required"] = True
    calls = repo.list_llm_calls(task_id)
    lease = result.get("_agent_lease") or {}
    cancellable = (task.get("status") == "running" and lease.get("kind") == "pipeline"
                   and viewer(request) != "visitor")
    return {
        "status": task.get("status"),
        "cancellable_run": lease.get("id") if cancellable else None,
        "stops": result.get("agent_stops") or [],
        "runs": runs,
        "calls": [{key: row.get(key) for key in ("section", "capability", "latency_ms", "status", "created_at")}
                  for row in calls],
        "word_check": (result.get("tool_trace") or {}).get("word_check"),
        "review": gate,
        "audits": [{key: value for key, value in audit.items() if key not in ("checks_hash", "observations")}
                   for audit in (result.get("agent_audits") or [])],
        "repairs": result.get("agent_repairs") or [],
        "repair_limit": repair_budget(),
        "recoverable": recoverable_run(task, time.time()) is not None,
        "human_actions": result.get("audit_actions") or [],
    }


class CancelReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str = Field(pattern="^[0-9a-f]{32}$")


@router.post("/api/v1/tasks/{task_id}/cancel")
def cancel_report(task_id: str, req: CancelReportRequest, request: Request):
    task = require_task(request, task_id)
    if viewer(request) == "visitor":
        raise ApiError("UNAUTHORIZED", "登录后可停止自己的报告生成", 401)
    result = task["result"]
    lease = result.get("_agent_lease") or {}
    if task["status"] == "failed" and any(
        row["run_id"] == req.run_id and row["reason"] == "CANCELLED" for row in result.get("agent_stops", [])[-1:]
    ):
        return {"stopped": True}
    if (lease.get("kind") != "pipeline" or req.run_id != lease.get("id")
            or not get_repository().interrupt_report(task_id, lease, time.time(), cancelled=True)):
        raise ApiError("REPORT_EXECUTION_CHANGED", "执行已结束或发生变化，请刷新后重试", 409)
    return {"stopped": True}


class AuditActionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    submission_id: UUID
    finding_id: str = Field(min_length=20, max_length=20, pattern="^[0-9a-f]+$")
    action: Literal["acknowledge", "provide_evidence", "escalate"]
    note: str = Field(min_length=1, max_length=1800)


@router.post("/api/v1/tasks/{task_id}/audits/{audit_id}/actions")
def add_audit_action(task_id: str, audit_id: str, req: AuditActionRequest, request: Request, response: Response):
    task = require_task(request, task_id)
    principal = viewer(request)
    if principal == "visitor":
        raise ApiError("UNAUTHORIZED", "登录后可提交人工核实记录", 401)
    if task.get("workflow_version") != 2:
        raise ApiError("VALIDATION_ERROR", "此报告没有独立审查记录", 400)
    event = {
        "submission_id": str(req.submission_id), "audit_id": audit_id, "finding_id": req.finding_id,
        "action": req.action, "note": req.note, "actor": owner_key(request) or principal, "created_at": time.time(),
        "verification_status": "unverified" if req.action == "provide_evidence" else None,
    }
    stored = get_repository().append_audit_action(task_id, audit_id, event)
    if stored is None:
        raise ApiError("AUDIT_ACTION_CONFLICT", "审查版本或请求已变化，请刷新后再提交", 409)
    response.headers["Cache-Control"] = "private, no-store"
    return {"action": stored}


@router.get("/api/v1/tasks/{task_id}/usage", response_model=TaskUsageResponse)
def get_task_usage_v1(task_id: str, request: Request):
    """Return only report-linked aggregate billing data."""
    repo = get_repository()
    task = require_task(request, task_id)
    rows = repo.list_llm_calls(task_id)
    # A report retried in demo mode can still have charges from prior real runs.
    demo = bool((task.get("result") or {}).get("demo")) and not rows
    return summarize_usage(rows, demo)


@router.post("/api/v1/tasks/{task_id}/retry", response_model=TaskRetryOut)
def retry_task_v1(
    task_id: str,
    background_tasks: BackgroundTasks,
    request: Request,
    req: RetryRequest = RetryRequest(),
):
    """重试：按失败段/显式起始段恢复，前置段只读复用；起始段与前置按任务自身版本校验。"""
    repo = get_repository()
    task = require_task(request, task_id)

    # M24a：v1 任务四段白名单、v2 任务五段含 product，均按任务自身版本判定
    workflow_version = int(task.get("workflow_version", 1))
    stages = stages_for(workflow_version)

    requested = (req.from_stage or "").strip()
    if requested and requested not in stages:
        raise ApiError(
            "VALIDATION_ERROR",
            f"不支持的起始段：{requested}",
            400,
            {"field": "from_stage"},
        )

    result = task.get("result") or {}
    expired_lease = recoverable_run(task, time.time())
    checkpoint = str(result.get("_audit_resume_stage") or "").strip()
    if checkpoint in stages and requested and stages.index(requested) > stages.index(checkpoint):
        raise ApiError("REPAIR_DEPENDENCY_PENDING", "请先恢复修订中断的段落", 409, {"stage": checkpoint})
    start = (
        requested
        or checkpoint
        or str(result.get("failed_stage") or "").strip()
        or str(task.get("stage") or "").strip()
        or stages[0]
    )
    if start not in stages:
        start = stages[0]

    if not try_begin_retry(task_id):
        raise ApiError("RETRY_IN_PROGRESS", "该任务正在重跑，请稍后再试", 409)
    try:
        check_prerequisites(task, start, workflow_version=workflow_version)
    except MissingPrerequisiteError as exc:
        end_retry(task_id)
        raise ApiError(
            "MISSING_PREREQUISITE",
            str(exc),
            409,
            {"stage": exc.stage, "missing": list(exc.missing)},
        )
    if workflow_version == 2 and task.get("status") == "running" and not expired_lease:
        end_retry(task_id)
        raise ApiError("RETRY_IN_PROGRESS", "该任务正在生成，请等待当前执行结束", 409)

    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    reservation = None
    if workflow_version == 2:
        mode = (task.get("result") or {}).get("demo")
        if mode is False and (forced or not llm_config.text_ready(cfg)):
            end_retry(task_id)
            raise ApiError("MODEL_UNAVAILABLE", "真实报告需要可用的模型续跑", 503)
        if mode is True:
            forced = True
        review = task.get("compliance_review") or {}
        reservation = reserve_report(start)
        if not repo.claim_report_retry(task_id, {"state": "stale", "checks": review.get("checks") or {}},
                                       expired_lease=expired_lease, reservation=reservation):
            end_retry(task_id)
            raise ApiError("RETRY_IN_PROGRESS", "任务状态已经变化，请刷新后再试", 409)
    else:
        repo.update_task(task_id, status="running", error="", failed_stage="", **{PREVIEW_KEY: None})
    info = task.get("info") or {}
    background_tasks.add_task(_run_retry, task_id, info, start, forced, cfg, agent_cfg(cfg), reservation)
    return {"task": _task_brief(task_id, repo.get_task(task_id)), "from_stage": start}


@router.patch("/api/v1/tasks/{task_id}/compliance/{row_key}")
def patch_compliance_v1(task_id: str, row_key: str, req: ComplianceStatusRequest, request: Request):
    """合规条目状态落库，返回更新行与该任务当前红黄待处理数。"""
    if req.status not in ALLOWED_COMPLIANCE_STATUS:
        raise ApiError("VALIDATION_ERROR", "非法的处理状态", 400)
    repo = get_repository()
    require_task(request, task_id)
    row = repo.set_compliance_status(task_id, row_key, req.status)
    if row is None:
        raise ApiError("NOT_FOUND", "合规条目不存在", 404)
    return {"row": row, "pending_count": repo.pending_compliance_count(task_id)}


@router.post("/api/v1/tasks/{task_id}/export")
def export_task_v1(task_id: str, req: ExportRequest, request: Request):
    """导出报告：不传 versions 走当前版旧行为，传 versions 按历史正文 + 匹配快照校验。"""
    repo = get_repository()
    task = require_task(request, task_id)
    workflow_version = int(task.get("workflow_version", 1))

    # M28：v2 没有 quality 段，导出请求三处（sections/versions/contents）任一出现
    # quality 一律 400；versions 的校验先于既有段合法性校验（契约顺序），v1 不加校验
    if workflow_version == 2:
        if "quality" in (req.sections or []):
            raise ApiError(
                "VALIDATION_ERROR",
                "v2 流程没有 quality 段，无法导出该段落",
                400,
                {"field": "sections.quality"},
            )
        if "quality" in (req.versions or {}):
            raise ApiError(
                "VALIDATION_ERROR",
                "v2 流程没有 quality 段，无法导出该段落",
                400,
                {"field": "sections.quality"},
            )
        if "quality" in (req.contents or {}):
            raise ApiError(
                "VALIDATION_ERROR",
                "v2 流程没有 quality 段，无法导出该段落",
                400,
                {"field": "sections.quality"},
            )

    versions_req = dict(req.versions or {})
    for sec, ver in versions_req.items():
        if sec not in ALLOWED_SECTIONS:
            raise ApiError(
                "VALIDATION_ERROR",
                f"不支持的段落：{sec}",
                400,
                {"field": f"versions.{sec}"},
            )
        if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
            raise ApiError(
                "VALIDATION_ERROR",
                f"段落 {sec} 的版本号非法",
                400,
                {"field": f"versions.{sec}"},
            )

    if versions_req:
        # 指定版本时以历史正文与匹配快照为准，忽略 contents 以避免正文与快照脱节
        historic: dict[str, str] = {}
        for sec, ver in versions_req.items():
            content = repo.get_section_content_by_version(task_id, sec, ver)
            if content is None:
                raise ApiError(
                    "VERSION_NOT_FOUND",
                    f"段落 {sec} 的版本 {ver} 不属于该任务或不存在",
                    422,
                    {"section": sec, "version": ver},
                )
            historic[sec] = content

        # M28：按任务版本的快照段集组装 effective（v2 四新段 / v1 旧四段），
        # 与写入端（流水线初次快照 / recheck 快照）共用 snapshot_sections_for 保持两端一致
        current = {sec: repo.get_current_version(task_id, sec) for sec in snapshot_sections_for(workflow_version)}
        effective = {sec: versions_req.get(sec, version) for sec, version in current.items()}
        is_current = workflow_version == 2 and effective == current
        if is_current:
            _require_current_export(repo, task_id, task)
        snap = repo.get_compliance_snapshot(task_id, effective)
        if snap is None:
            raise ApiError(
                "MISSING_COMPLIANCE_SNAPSHOT",
                "该版本缺少合规快照，请恢复该版本并重跑合规",
                422,
                {"versions": effective},
            )
        pending = _pending_from_rows(snap.get("rows") or [])
        if pending > 0:
            raise ApiError(
                "COMPLIANCE_PENDING",
                f"还有 {pending} 项红黄风险待处理",
                422,
                {"pending": pending},
            )

        result = dict(task.get("result") or {})
        result.update(historic)
        if workflow_version == 2:
            gate, bodies, rows, checks = _release_review(
                repo, task_id, task, versions=None if is_current else effective,
            )
            _require_release(gate)
            result.update(bodies)
            result["compliance"] = (task.get("result") or {}).get("compliance", []) if is_current else rows
    else:
        _require_current_export(repo, task_id, task)
        result = dict(task.get("result") or {})
        if workflow_version == 2:
            saved = _task_detail(repo, task_id, task)["sections"]
            if any(value and value != saved.get(key) for key, value in (req.contents or {}).items()):
                raise ApiError("COMPLIANCE_CONTENT_NOT_REVIEWED", "请先保存并重新核验修改后的正文", 422)
            gate, bodies, _, checks = _release_review(repo, task_id, task)
            _require_release(gate)
            result.update(bodies)
        else:
            for key, value in (req.contents or {}).items():
                if key in ALLOWED_SECTIONS and value:
                    result[key] = value
    picked = [x for x in (req.sections or []) if x in ALLOWED_SECTIONS]
    if workflow_version == 2:
        allowed = {*SOURCES, "compliance"}
        if any(section not in allowed for section in picked):
            raise ApiError("VALIDATION_ERROR", "报告导出仅包含本次核验覆盖的章节", 400)
        result = {section: value for section, value in result.items() if section in allowed}

    info = dict(task.get("info") or {})
    info["created"] = task.get("created") or time.time()
    if workflow_version == 2 and gate["overall_status"] == "WARNING":
        notice = ("演示资料，仅供流程展示" if gate["demo"] else "含风险提示，请结合来源与合规记录人工复核")
        if not gate["demo"]:
            explanations = list(dict.fromkeys(
                " ".join(item["basis"].split())[:120]
                for item in gate["findings"] if item["status"] == "WARNING"
            ))
            if explanations:
                notice += "。" + "；".join(explanations[:5])
        for section in SOURCES:
            result[section] = "> " + notice + "\n\n" + (result.get(section) or "")
        if picked == ["compliance"]:
            result["compliance"] = [*result["compliance"], {
                "item": "交付限制", "risk_level": "黄", "basis": notice, "action": "核对审查记录", "need_verify": "是",
            }]
    try:
        if req.format == "docx":
            data = docx_exporter.build_report_docx(result, info, picked or None)
            return _file_response(data, info, "docx", docx_exporter.DOCX_MIME)
        if req.format == "pdf":
            data = pdf_exporter.build_report_pdf(result, info, picked or None)
            return _file_response(data, info, "pdf", pdf_exporter.PDF_MIME, limit=24)
        if req.format == "md":
            text = markdown_exporter.build_report_markdown(result, info, picked or None)
            return _file_response(text.encode("utf-8"), info, "md", MD_MIME)
    except ValueError as e:
        raise ApiError("VALIDATION_ERROR", str(e), 400)
    raise ApiError("VALIDATION_ERROR", "不支持的导出格式", 400)

@router.delete("/api/v1/tasks/{task_id}", status_code=204)
def delete_task_v1(task_id: str, request: Request):
    """删除本人 done/failed 报告（软删除）：成功 204。

    - 访客（未登录）401 AUTH_REQUIRED；失效会话由 viewer 抛 401 SESSION_EXPIRED；
    - 不存在 / 非本人 / 重复删除 404 NOT_FOUND；
    - 生成中或与重试并发占用 409 TASK_BUSY。
    归属、状态与写 deleted_at 由仓储在同一事务/锁内完成；忙标记与重试复用同一把任务级锁。
    """
    identity = viewer(request)
    if identity == "visitor":
        raise ApiError("AUTH_REQUIRED", "请先登录后再删除报告", 401)
    owner = owner_scope(request)
    if not try_begin_retry(task_id):
        raise ApiError("TASK_BUSY", "该报告正在生成或处理中，请稍后再试", 409)
    try:
        result = get_repository().delete_task(task_id, owner_id=owner)
    finally:
        end_retry(task_id)
    if result == "not_found":
        raise ApiError("NOT_FOUND", "任务不存在", 404)
    if result == "busy":
        raise ApiError("TASK_BUSY", "报告正在生成或处理中，请稍后再试", 409)
    return Response(status_code=204)
