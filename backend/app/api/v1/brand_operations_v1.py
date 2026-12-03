"""品牌运营 Agent 路由（M15 第2轮）：JSON 或 SSE 单次模型请求生成完整方案。

- 复用会话权限与能力配置：管理员用平台配置，普通账号用个人配置，未配置/访客走演示。
- SSE 事件：plan_delta（{"text"} 追加）+ done（完整 JSON）+ error；一次提交只执行一次模型请求。
- 取消由 EventStreamResponse 关闭异步生成器，进而关闭上游流。
"""
import asyncio
from contextlib import suppress
from urllib.parse import quote

import anyio
from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from ... import auth
from ...agents import llm_config
from ...agents.client import call_llm_messages, load_prompt, stream_llm_messages
from ...domain import brand_operations as bo
from ...exporters import docx as docx_exporter
from ...exporters import pdf as pdf_exporter
from ._deps import demo_for
from ._sse import HEARTBEAT_SECONDS, EventStreamResponse, format_event
from .errors import ApiError
from .exports import _safe_filename_docx
from .schemas import BrandPlanExportRequest, BrandPlanRequest

router = APIRouter()

PATH = "/api/v1/agents/brand-operations/plan"
EXPORT_PATH = "/api/v1/agents/brand-operations/export"
TEMPERATURE = 0.4
CHUNK_SIZE = 120
PLAN_DOC_SUFFIX = "-品牌运营方案"
DEFAULT_PLAN_NAME = "品牌运营方案"
FILE_NAME_LIMIT = 60


def _accepts_stream(accept: str) -> bool:
    """解析 Accept 是否明确接受 text/event-stream（支持 q 权重）。"""
    for entry in (accept or "").split(","):
        media_type, *params = (part.strip() for part in entry.split(";"))
        if media_type.lower() != "text/event-stream":
            continue
        for param in params:
            key, _, value = param.partition("=")
            if key.strip().lower() == "q":
                try:
                    return 0 < float(value) <= 1
                except ValueError:
                    return False
        return True
    return False


def _messages(brief: dict, revision: dict | None) -> list:
    """构建两条消息：system 固定格式约束，user 携带已确认资料与可选续改上下文。"""
    return [
        {"role": "system", "content": load_prompt("brand_plan")},
        {"role": "user", "content": bo.build_brief_text(brief, revision)},
    ]


def _chunks(text: str, size: int = CHUNK_SIZE):
    """演示模式按固定长度切片，模拟 SSE 增量。"""
    for index in range(0, len(text), size):
        yield text[index:index + size]


async def _stream_plan(messages: list, demo: bool, cfg: dict, brief: dict, revision: dict | None):
    """单次请求流式生成：plan_delta 累积文本与 done 正文一致。"""
    if demo:
        plan = bo.demo_plan(brief, revision)
        for chunk in _chunks(plan):
            yield format_event("plan_delta", {"text": chunk})
        yield format_event("done", {"plan_markdown": plan, "demo": True})
        return

    output = stream_llm_messages(messages, temperature=TEMPERATURE, cfg=cfg)
    pending = None
    text = ""

    def next_chunk():
        return asyncio.create_task(anext(output))

    try:
        pending = next_chunk()
        while True:
            done, _ = await asyncio.wait({pending}, timeout=HEARTBEAT_SECONDS)
            if not done:
                yield ": ping\n\n"
                continue
            try:
                delta = pending.result()
            except StopAsyncIteration:
                break
            text += delta
            if bo.utf16_len(text) > bo.MAX_PLAN_UTF16:
                # 超出契约上限：停止消费上游，保留已产出部分
                break
            yield format_event("plan_delta", {"text": delta})
            pending = next_chunk()
        plan = bo.truncate_utf16(text.strip())
        if not plan:
            raise ValueError("empty plan")
        terminal = format_event("done", {"plan_markdown": plan, "demo": False})
    except Exception:
        terminal = format_event("error", {"error": {
            "code": "LLM_UNAVAILABLE",
            "message": "品牌运营方案生成暂时不可用，请稍后重试",
        }})
    finally:
        with anyio.CancelScope(shield=True):
            if pending is not None:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            with suppress(Exception):
                await output.aclose()
    yield terminal


@router.post(PATH, responses={
    200: {"content": {
        "application/json": {"schema": {"type": "object"}},
        "text/event-stream": {"schema": {"type": "string"}},
    }, "description": "Brand plan JSON or SSE: plan_delta, done, error"},
})
def brand_operations_plan(req: BrandPlanRequest, request: Request):
    """生成品牌运营方案：先校验资料，再按演示或真实模型返回 JSON / SSE。"""
    try:
        brief = bo.normalize_brief(req.brief.model_dump())
        revision = bo.normalize_revision(req.revision.model_dump() if req.revision else None)
    except bo.BrandValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "品牌运营请求不合法", 400, exc.details)

    cfg = llm_config.resolve_capability_config(request)
    demo = demo_for(request, cfg, "text")
    messages = _messages(brief, revision)

    if _accepts_stream(request.headers.get("accept", "")):
        return EventStreamResponse(_stream_plan(messages, demo, cfg, brief, revision))

    if demo:
        return {"plan_markdown": bo.demo_plan(brief, revision), "demo": True}
    try:
        text = call_llm_messages(messages, temperature=TEMPERATURE, cfg=cfg)
    except Exception as exc:
        raise ApiError("LLM_UNAVAILABLE", "品牌运营方案生成暂时不可用，请稍后重试", 503) from exc
    plan = bo.truncate_utf16((text or "").strip())
    if not plan:
        raise ApiError("LLM_UNAVAILABLE", "模型返回空内容，请稍后重试", 503)
    return {"plan_markdown": plan, "demo": False}

def _export_filename(product: str, fmt: str) -> str:
    """M24b 下载文件名：{产品名}-品牌运营方案.{fmt}；product 为空用默认名。

    复用报告导出的非法字符清洗（_safe_filename_docx），长度与前端切片一致（60 字符）；
    HTTP 层统一走 RFC 5987 percent-encoding（filename*=UTF-8''...）。
    """
    name = _safe_filename_docx(product)[:FILE_NAME_LIMIT].strip() if product else ""
    if not name:
        return "%s.%s" % (DEFAULT_PLAN_NAME, fmt)
    return "%s%s.%s" % (name, PLAN_DOC_SUFFIX, fmt)


@router.post(EXPORT_PATH, responses={
    200: {"content": {
        docx_exporter.DOCX_MIME: {"schema": {"type": "string", "format": "binary"}},
        pdf_exporter.PDF_MIME: {"schema": {"type": "string", "format": "binary"}},
    }, "description": "Brand plan binary export: Word or PDF"},
})
def brand_operations_export(req: BrandPlanExportRequest, request: Request):
    """M24b 品牌运营方案导出：Word / PDF 二进制；纯排版渲染，绝不调用模型。

    权限口径（与生成接口对齐的折中）：失效会话 401 SESSION_EXPIRED；
    legacy / machine 机器身份 403；访客与账号会话（user / admin）可导出。
    """
    if auth.is_stale_session(request):
        raise ApiError("SESSION_EXPIRED", "登录已失效，请重新登录", 401)
    if auth.principal(request) in ("legacy", "machine"):
        raise ApiError("FORBIDDEN", "品牌运营方案导出仅限页面账号会话使用", 403)

    try:
        product, plan = bo.normalize_export_payload(req.product, req.plan_markdown)
    except bo.BrandValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "导出参数不合法", 422, exc.details)

    try:
        if req.format == "docx":
            data = docx_exporter.build_plan_docx(plan, product, req.demo)
        else:
            data = pdf_exporter.build_plan_pdf(plan, product, req.demo)
    except ApiError:
        raise
    except Exception as exc:
        raise ApiError("EXPORT_RENDER_FAILED", "方案文档渲染失败，请稍后重试", 500) from exc

    filename = _export_filename(product, req.format)
    media_type = docx_exporter.DOCX_MIME if req.format == "docx" else pdf_exporter.PDF_MIME
    headers = {"Content-Disposition": "attachment; filename*=UTF-8''%s" % quote(filename)}
    return StreamingResponse(iter([data]), media_type=media_type, headers=headers)