"""M47 合规报告 API：生成 / 列表 / 详情 / 下载。

统一响应信封（与 compliance_workflow_v1 一致）：
  成功 {"success": true, "data": ..., "message": "..."}
下载接口直接返回文件字节流（PDF 或 Markdown）。
"""
from __future__ import annotations

from fastapi import APIRouter, Request, Response

from ... import auth
from ...domain import compliance_report as rpt
from ...domain import compliance_workflow as wf
from .errors import ApiError
from ._access import require_task

router = APIRouter()


def _ok(data, message: str = "操作成功") -> dict:
    return {"success": True, "data": data, "message": message}


def _require_login(request: Request) -> dict:
    user = (auth.current_session(request) or {}).get("user") or {}
    if not user:
        raise ApiError("AUTH_REQUIRED", "请先登录", 401)
    return user


def _handle(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except wf.WorkflowError as exc:
        raise ApiError(exc.code, exc.message, exc.status) from exc


@router.post("/api/v1/compliance/reports/generate", status_code=201)
def generate_compliance_report_v1(request: Request, payload: dict):
    """生成合规报告（full / remediation / review），真实数据落盘 PDF。"""
    user = _require_login(request)
    uid = str(user.get("id") or "")
    task_id = str(payload.get("task_id") or "").strip()
    report_type = str(payload.get("report_type") or "full").strip()
    fmt = str(payload.get("format") or "pdf").strip().lower()
    if not task_id:
        raise ApiError("VALIDATION_ERROR", "缺少 task_id", 400)
    require_task(request, task_id)
    data = _handle(
        rpt.generate_report,
        task_id=task_id, report_type=report_type, owner_id=uid,
        generated_by=uid, format=fmt,
    )
    msg = "报告已生成" if data["report_status"] == "passed" else "报告已生成（存在未解决风险，审查未通过）"
    return _ok(data, msg)


@router.get("/api/v1/compliance/reports")
def list_compliance_reports_v1(request: Request, task_id: str = "", report_type: str = ""):
    user = _require_login(request)
    uid = str(user.get("id") or "")
    if task_id:
        require_task(request, task_id)
    items = _handle(rpt.list_reports, task_id=task_id, owner_id=uid, report_type=report_type)
    return _ok({"items": items, "total": len(items)})


@router.get("/api/v1/compliance/reports/{report_id}")
def get_compliance_report_v1(report_id: str, request: Request):
    user = _require_login(request)
    data = _handle(rpt.get_report, report_id=report_id, owner_id=str(user.get("id") or ""))
    return _ok(data)


@router.get("/api/v1/compliance/reports/{report_id}/download")
def download_compliance_report_v1(report_id: str, request: Request):
    user = _require_login(request)
    path, media, filename = _handle(
        rpt.report_file, report_id=report_id, owner_id=str(user.get("id") or "")
    )
    content = path.read_bytes()
    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
