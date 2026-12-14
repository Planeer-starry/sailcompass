"""Word / PDF 导出路由（文档构建见 exporters 包）。"""
import re
import time
from urllib.parse import quote

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse, StreamingResponse

from ...exporters import docx as docx_exporter
from ...exporters import pdf as pdf_exporter
from ...storage import memory as task_manager
from ._access import is_visible
from .schemas import ExportRequest

router = APIRouter()

# M24a：product 放开导出白名单（v2 五段流程的导出 gate）
ALLOWED_SECTIONS = {"product", "insight", "listing", "compliance", "quality", "translate"}


def _safe_filename_docx(name: str) -> str:
    """文件名安全化：Windows 非法字符一律替换为下划线"""
    cleaned = re.sub(r'[/\\:*?"<>|]', "_", name or "").strip()
    return cleaned or "未命名产品"


def _safe_filename_pdf(product: str) -> str:
    """PDF 文件名安全化：去掉非法字符并截到 24 字符"""
    cleaned = "".join(c for c in str(product or "") if c not in '\\/:*?"<>|').strip()
    return cleaned[:24] or "report"


def _docx_response(data: bytes, info: dict):
    filename = "出海罗盘报告_%s_%s.docx" % (
        _safe_filename_docx(info.get("product")),
        time.strftime("%Y%m%d", time.localtime(info["created"])))
    headers = {"Content-Disposition": "attachment; filename*=UTF-8''%s" % quote(filename)}
    return StreamingResponse(iter([data]), media_type=docx_exporter.DOCX_MIME, headers=headers)


def _pdf_response(data: bytes, info: dict):
    filename = "出海罗盘报告_%s_%s.pdf" % (
        _safe_filename_pdf(info.get("product")),
        time.strftime("%Y%m%d", time.localtime(info["created"])),
    )
    headers = {"Content-Disposition": "attachment; filename*=UTF-8''%s" % quote(filename)}
    return StreamingResponse(iter([data]), media_type=pdf_exporter.PDF_MIME, headers=headers)


@router.get("/api/export-docx/{task_id}")
def export_docx_route(task_id: str, request: Request, sections: str = ""):
    """按任务已生成结果导出 Word；sections=insight,listing,... 可只导所选段"""
    task = task_manager.get_task(task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    if int(task.get("workflow_version", 1)) == 2:
        from .tasks_v1 import export_task_v1

        return export_task_v1(task_id, ExportRequest(format="docx", sections=sections.split(",")), request)
    result = task.get("result") or {}
    if not result:
        return JSONResponse(status_code=400, content={"error": "还没有生成结果"})
    info = dict(task.get("info") or {})
    info["created"] = task.get("created") or time.time()
    picked = [x.strip() for x in sections.split(",") if x.strip() in ALLOWED_SECTIONS]
    try:
        data = docx_exporter.build_report_docx(result, info, picked or None)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    return _docx_response(data, info)


@router.post("/api/export-docx/{task_id}")
def export_docx_with_contents(task_id: str, request: Request, payload: dict = Body(default={})):
    """按前端选定的版本内容导出 Word；contents 优先于任务当前结果

    多语翻译是独立功能，可能没有生成任务：此时允许仅凭 contents 导出。
    """
    task = task_manager.get_task(task_id)
    if task is not None and not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    if task is not None and int(task.get("workflow_version", 1)) == 2:
        from .tasks_v1 import export_task_v1

        return export_task_v1(task_id, ExportRequest(format="docx", sections=payload.get("sections") or [],
                                                      contents=payload.get("contents") or {}), request)
    if task is None and set(payload.get("contents") or {}) - {"translate"}:
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    result = dict(task.get("result") or {}) if task else {}
    contents = payload.get("contents") or {}
    for key in ALLOWED_SECTIONS:
        value = contents.get(key)
        if value:
            result[key] = value
    if not result:
        return JSONResponse(status_code=400, content={"error": "还没有生成结果"})
    picked = [x for x in (payload.get("sections") or []) if x in ALLOWED_SECTIONS]
    info = dict(task.get("info") or {}) if task else {"product": "多语翻译"}
    info["created"] = (task.get("created") if task else None) or time.time()
    try:
        data = docx_exporter.build_report_docx(result, info, picked or None)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    return _docx_response(data, info)


@router.get("/api/export-pdf/{task_id}")
def export_pdf_get(task_id: str, request: Request, sections: str = ""):
    """按任务已生成结果导出 PDF；sections 逗号分隔可只导所选段"""
    task = task_manager.get_task(task_id)
    if task is None or not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    if int(task.get("workflow_version", 1)) == 2:
        from .tasks_v1 import export_task_v1

        return export_task_v1(task_id, ExportRequest(format="pdf", sections=sections.split(",")), request)
    result = task.get("result") or {}
    if not result:
        return JSONResponse(status_code=400, content={"error": "还没有生成结果"})
    info = dict(task.get("info") or {})
    info["created"] = task.get("created") or time.time()
    picked = [x.strip() for x in sections.split(",") if x.strip() in ALLOWED_SECTIONS]
    try:
        data = pdf_exporter.build_report_pdf(result, info, picked or None)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    return _pdf_response(data, info)


@router.post("/api/export-pdf/{task_id}")
def export_pdf_post(task_id: str, request: Request, payload: dict = Body(default={})):
    """多语翻译可能没有生成任务：允许仅凭 contents 导出"""
    task = task_manager.get_task(task_id)
    if task is not None and not is_visible(request, task):
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    if task is not None and int(task.get("workflow_version", 1)) == 2:
        from .tasks_v1 import export_task_v1

        return export_task_v1(task_id, ExportRequest(format="pdf", sections=payload.get("sections") or [],
                                                      contents=payload.get("contents") or {}), request)
    if task is None and set(payload.get("contents") or {}) - {"translate"}:
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    result = dict(task.get("result") or {}) if task else {}
    contents = payload.get("contents") or {}
    for key in ALLOWED_SECTIONS:
        value = contents.get(key)
        if value:
            result[key] = value
    if not result:
        return JSONResponse(status_code=400, content={"error": "还没有生成结果"})
    picked = [x for x in (payload.get("sections") or []) if x in ALLOWED_SECTIONS]
    info = dict(task.get("info") or {}) if task else {"product": "多语翻译"}
    info["created"] = (task.get("created") if task else None) or time.time()
    try:
        data = pdf_exporter.build_report_pdf(result, info, picked or None)
    except ValueError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    return _pdf_response(data, info)
