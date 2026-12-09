"""M3a v1 tasks 路由：创建 / 列表 / 详情 / 重试 + 合规落库 + 导出 gate。

全部逻辑复用旧 service（pipeline / compliance / exporters / storage），api 层只做
请求校验、响应形状组装与错误模型转换。
"""
import re
import threading
import time
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse

from ... import auth
from ...agents import llm_config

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


def _run_retry(task_id: str, info: dict, start: str, forced: bool, cfg: dict, cfg_for_agent) -> None:
    """后台执行重跑：演示/真实分流，结束时务必释放重跑标记。"""
    try:
        if forced or not llm_config.text_ready(cfg):
            run_demo_pipeline(task_id, from_stage=start)
        else:
            run_pipeline(task_id, info, cfg=cfg_for_agent, from_stage=start)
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


def _schedule_pipeline(repo, task_id: str, info: dict, forced: bool, cfg, background_tasks) -> None:
    """复用生成逻辑：强制/无文本配置走示例流水线，否则跑真实四段流水线。"""

    if forced or not llm_config.text_ready(cfg):
        background_tasks.add_task(run_demo_pipeline, task_id)
    else:
        background_tasks.add_task(run_pipeline, task_id, info, agent_cfg(cfg))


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
    viewer(request)
    task_id = repo.create_task(owner_id=owner_key(request))
    repo.update_task(task_id, info=info)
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

    start = (
        requested
        or str((task.get("result") or {}).get("failed_stage") or "").strip()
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

    repo.update_task(task_id, status="running", error="", failed_stage="", **{PREVIEW_KEY: None})
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    info = task.get("info") or {}
    background_tasks.add_task(_run_retry, task_id, info, start, forced, cfg, agent_cfg(cfg))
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
        effective = {
            sec: int(versions_req.get(sec) or repo.get_current_version(task_id, sec))
            for sec in snapshot_sections_for(workflow_version)
        }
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
    else:
        # M27：v2 当前版导出先校验 compliance_review 状态（先于红黄待处理门槛）；
        # pending/stale 拦截、current 放行；v1 任务 review 为 None，不加新门槛。
        if int(task.get("workflow_version", 1)) == 2:
            review_state = (task.get("compliance_review") or {}).get("state")
            if review_state == "pending":
                raise ApiError(
                    "COMPLIANCE_REVIEW_PENDING",
                    "等待合规检测完成对前三步的核验",
                    422,
                    {"state": "pending"},
                )
            if review_state == "stale":
                raise ApiError(
                    "COMPLIANCE_REVIEW_STALE",
                    "前三步内容已更新，请重新核验后导出",
                    422,
                    {"state": "stale"},
                )
        pending = repo.pending_compliance_count(task_id)
        if pending > 0:
            raise ApiError(
                "COMPLIANCE_PENDING",
                f"还有 {pending} 项红黄风险待处理",
                422,
                {"pending": pending},
            )

        result = dict(task.get("result") or {})
        for key, value in (req.contents or {}).items():
            if key in ALLOWED_SECTIONS and value:
                result[key] = value
    picked = [x for x in (req.sections or []) if x in ALLOWED_SECTIONS]

    info = dict(task.get("info") or {})
    info["created"] = task.get("created") or time.time()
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
