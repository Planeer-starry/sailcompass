"""M47 合规风险闭环 API：风险 / 证据 / 整改 / 人工复核 / 时间线 / 统计。

统一响应信封：
  成功 {"success": true, "data": ..., "message": "..."}
  失败 {"success": false, "error": {"code": "...", "message": "..."}}
（失败由全局 ApiError 处理器输出，字段兼容既有错误结构。）
"""
from __future__ import annotations

from fastapi import APIRouter, Request

from ... import auth
from ...storage.repository import get_repository
from ._access import owner_key, require_task
from .errors import ApiError
from ...domain import compliance_workflow as wf

router = APIRouter()


# ---------------------------------------------------------------------------
# 通用工具
# ---------------------------------------------------------------------------
def _ok(data, message: str = "操作成功") -> dict:
    return {"success": True, "data": data, "message": message}


def _session(request: Request) -> dict:
    sess = auth.current_session(request) or {}
    user = sess.get("user") or {}
    return user


def _principal(request: Request) -> str:
    return auth.principal(request)


def _require_login(request: Request) -> dict:
    """要求已登录（user 或 admin）；visitor/legacy/machine 一律 401。"""
    user = _session(request)
    if not user:
        raise ApiError("AUTH_REQUIRED", "请先登录", 401)
    return user


def _require_admin(request: Request) -> dict:
    user = _require_login(request)
    if _principal(request) != "admin":
        raise ApiError("FORBIDDEN", "仅管理员可执行此操作", 403)
    return user


def _owner(request: Request) -> str:
    """当前账号的归属 key（与既有资源 owner_id 口径一致）。"""
    user = _require_login(request)
    return str(user.get("id") or "") or owner_key(request)


def _handle(fn, *args, **kwargs):
    """把 domain 的 WorkflowError 转成 ApiError。"""
    try:
        return fn(*args, **kwargs)
    except wf.WorkflowError as exc:
        raise ApiError(exc.code, exc.message, exc.status) from exc


# ---------------------------------------------------------------------------
# 风险管理
# ---------------------------------------------------------------------------
@router.get("/api/v1/compliance/risks/statistics")
def risk_statistics_v1(request: Request, task_id: str = "", risk_level: str = "",
                       status: str = "", date_from: str = "", date_to: str = ""):
    """风险统计（实时计算；处理率与复核通过率分别计算）。"""
    user = _require_login(request)
    if task_id:
        require_task(request, task_id)
    data = _handle(
        wf.risk_statistics,
        owner_id=str(user.get("id") or ""),
        task_id=task_id, risk_level=risk_level, status=status,
        date_from=date_from, date_to=date_to,
    )
    return _ok(data)


@router.get("/api/v1/compliance/risks")
def list_risks_v1(request: Request, task_id: str = "", risk_level: str = "",
                  status: str = "", page: int = 1, page_size: int = 20):
    """风险清单（分页；支持按任务/等级/状态筛选）。"""
    user = _require_login(request)
    if task_id:
        require_task(request, task_id)
    page = max(1, int(page or 1))
    page_size = max(1, min(int(page_size or 20), 100))
    rows = _handle(wf.list_risk_rows, task_id=task_id) if task_id else []
    items = []
    for row in rows:
        lv = (row.get("risk_level") or "").strip()
        st = row.get("processing_status") or wf.STATUS_PENDING
        if risk_level and lv != risk_level:
            continue
        if status and st != status:
            continue
        items.append({**row, "risk_level": lv, "processing_status": st})
    total = len(items)
    start = (page - 1) * page_size
    return _ok({"items": items[start:start + page_size], "page": page,
                "page_size": page_size, "total": total})


@router.get("/api/v1/compliance/risks/{risk_id}")
def get_risk_v1(risk_id: str, request: Request, task_id: str = ""):
    """风险详情（含 7 状态 + 统计信息）。"""
    _require_login(request)
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    return _ok(_handle(wf.get_risk_row, task_id=task_id, risk_id=risk_id))


@router.patch("/api/v1/compliance/risks/{risk_id}/assign")
def assign_risk_v1(risk_id: str, request: Request, payload: dict):
    """分配处理人（校验用户存在 + 记录时间线）。"""
    user = _require_login(request)
    task_id = str(payload.get("task_id") or "").strip()
    handler_id = str(payload.get("handler_id") or "").strip()
    if not task_id or not handler_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id 或 handler_id", 400)
    require_task(request, task_id)
    repo = get_repository()
    handler = repo.get_user_by_username(handler_id)
    if handler is None:
        handler = repo.get_user_by_id(handler_id)
    if handler is None:
        raise ApiError("HANDLER_NOT_FOUND", f"处理人不存在：{handler_id}", 400)
    data = _handle(
        _assign_action, task_id=task_id, risk_id=risk_id, owner_id=str(user.get("id") or ""),
        handler_id=handler_id, operator_id=str(user.get("id") or ""),
    )
    return _ok(data)


def _assign_action(*, task_id: str, risk_id: str, owner_id: str, handler_id: str,
                   operator_id: str = "") -> dict:
    """分配处理人：仅记录时间线并确保风险进入 processing（不跳过整改）。"""
    with wf.session_scope() as session:
        row = wf._risk_row(session, task_id, risk_id)
        current = row.processing_status or wf.STATUS_PENDING
        if current == wf.STATUS_PENDING:
            row.processing_status = wf.STATUS_PROCESSING
            session.add(row)
            wf._timeline(session, task_id, risk_id, operator_id, "user",
                         "status_change", current, wf.STATUS_PROCESSING,
                         f"分配处理人：{handler_id}", owner_id=owner_id, project_id=task_id)
        else:
            wf._timeline(session, task_id, risk_id, operator_id, "user",
                         "reassigned", "", handler_id, f"重新分配处理人：{handler_id}",
                         owner_id=owner_id, project_id=task_id)
        session.commit()
        return {"risk_id": risk_id, "handler_id": handler_id,
                "processing_status": row.processing_status}


# ---------------------------------------------------------------------------
# 证据
# ---------------------------------------------------------------------------
@router.get("/api/v1/compliance/risks/{risk_id}/evidence")
def list_evidence_v1(risk_id: str, request: Request, task_id: str = ""):
    user = _require_login(request)
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    items = _handle(wf.list_evidence, task_id=task_id, risk_id=risk_id,
                    owner_id=str(user.get("id") or ""))
    return _ok({"items": items, "total": len(items)})


@router.post("/api/v1/compliance/risks/{risk_id}/evidence", status_code=201)
def add_evidence_v1(risk_id: str, request: Request, payload: dict):
    user = _require_login(request)
    task_id = str(payload.get("task_id") or "").strip()
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    ev = _handle(
        wf.add_evidence,
        task_id=task_id, risk_id=risk_id, owner_id=str(user.get("id") or ""),
        evidence_type=str(payload.get("evidence_type") or "user_material"),
        evidence_name=str(payload.get("evidence_name") or ""),
        evidence_content=str(payload.get("evidence_content") or ""),
        source_url=str(payload.get("source_url") or ""),
        source_type=str(payload.get("source_type") or "user"),
        source_agent=str(payload.get("source_agent") or ""),
        source_file_id=str(payload.get("source_file_id") or ""),
        captured_at=str(payload.get("captured_at") or ""),
        source_version=str(payload.get("source_version") or ""),
        verification_status=str(payload.get("verification_status") or "unverified"),
        operator_id=str(user.get("id") or ""),
    )
    return _ok(ev, "证据已添加")


# ---------------------------------------------------------------------------
# 整改
# ---------------------------------------------------------------------------
@router.post("/api/v1/compliance/risks/{risk_id}/remediations", status_code=201)
def create_remediation_v1(risk_id: str, request: Request, payload: dict):
    user = _require_login(request)
    task_id = str(payload.get("task_id") or "").strip()
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    rem = _handle(
        wf.create_remediation,
        task_id=task_id, risk_id=risk_id, owner_id=str(user.get("id") or ""),
        handler_id=str(payload.get("handler_id") or ""),
        remediation_action=str(payload.get("remediation_action") or ""),
        remediation_notes=str(payload.get("remediation_notes") or ""),
        attachment_ids=payload.get("attachment_ids") or [],
        operator_id=str(user.get("id") or ""),
    )
    return _ok(rem, "整改任务已创建")


@router.get("/api/v1/compliance/risks/{risk_id}/remediations")
def list_remediations_v1(risk_id: str, request: Request, task_id: str = ""):
    user = _require_login(request)
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    items = _handle(wf.list_remediations, task_id=task_id, risk_id=risk_id,
                    owner_id=str(user.get("id") or ""))
    return _ok({"items": items, "total": len(items)})


@router.post("/api/v1/compliance/remediations/{remediation_id}/submit")
def submit_remediation_v1(remediation_id: str, request: Request, payload: dict):
    user = _require_login(request)
    rem = _handle(
        wf.submit_remediation,
        remediation_id=remediation_id, owner_id=str(user.get("id") or ""),
        remediation_action=str(payload.get("remediation_action") or ""),
        remediation_notes=str(payload.get("remediation_notes") or ""),
        attachment_ids=payload.get("attachment_ids"),
        operator_id=str(user.get("id") or ""),
    )
    return _ok(rem, "整改已提交，等待复核")


# ---------------------------------------------------------------------------
# 人工复核
# ---------------------------------------------------------------------------
@router.post("/api/v1/compliance/remediations/{remediation_id}/review")
def review_remediation_v1(remediation_id: str, request: Request, payload: dict):
    user = _require_admin(request)
    rv = _handle(
        wf.review_remediation,
        remediation_id=remediation_id, owner_id=str(user.get("id") or ""),
        reviewer_id=str(user.get("id") or ""),
        review_result=str(payload.get("review_result") or ""),
        review_comment=str(payload.get("review_comment") or ""),
        review_evidence_ids=payload.get("review_evidence_ids") or [],
        is_admin=_principal(request) == "admin",
    )
    return _ok(rv, "复核已完成")


@router.get("/api/v1/compliance/risks/{risk_id}/reviews")
def list_reviews_v1(risk_id: str, request: Request, task_id: str = ""):
    user = _require_login(request)
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    items = _handle(wf.list_reviews, task_id=task_id, risk_id=risk_id,
                    owner_id=str(user.get("id") or ""))
    return _ok({"items": items, "total": len(items)})


# ---------------------------------------------------------------------------
# 时间线
# ---------------------------------------------------------------------------
@router.get("/api/v1/compliance/risks/{risk_id}/timeline")
def list_timeline_v1(risk_id: str, request: Request, task_id: str = ""):
    user = _require_login(request)
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    items = _handle(wf.list_timeline, task_id=task_id, risk_id=risk_id,
                    owner_id=str(user.get("id") or ""))
    return _ok({"items": items, "total": len(items)})
