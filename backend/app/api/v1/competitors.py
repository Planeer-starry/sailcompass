"""M8a v1 竞品链路：链接导入与多品对比，错误统一走 ApiError。"""
import asyncio
import ipaddress
from contextlib import nullcontext, suppress
from urllib.parse import urlsplit

import anyio
from fastapi import APIRouter, Request

from ...agents import llm_config
from ...agents.client import stream_llm_messages
from ...domain.compliance import compliance_markdown
from ...domain.competitors import (
    MAX_COMPETITORS,
    MIN_COMPETITORS,
    FieldValidationError,
    analysis_messages,
    analyze_products,
    build_comparisons,
    demo_analysis,
    demo_product,
    extract_product,
    normalize_analysis,
    normalize_product,
    parse_model_json,
    summary_preview,
)
from ...security_net import UnsafePageError, safe_fetch_page
from ...storage.llm_trace import llm_scope
from ...storage.repository import get_repository
from ._deps import agent_cfg, force_demo
from ._sse import HEARTBEAT_SECONDS, EventStreamResponse, format_event
from .errors import ApiError
from .schemas import CompetitorCompareRequest, CompetitorImportRequest

router = APIRouter()

_INTERNAL_SUFFIXES = (".local", ".internal", ".localhost")


def _unsafe_url_reason(url: str):
    """URL 阶段预检：非 https / 空主机 / 本机名 / 内网 IP 字面量。

    安全层把「URL 违规」与「抓取网络失败」都抛成 UnsafePageError，这里先判前者，
    以便分别返回 400 UNSAFE_URL 与 422 FETCH_FAILED。
    """
    parts = urlsplit(str(url or ""))
    if parts.scheme.lower() != "https":
        return "只允许 https 链接"
    host = (parts.hostname or "").lower()
    if not host:
        return "URL 缺少主机名"
    if host == "localhost" or host.endswith(_INTERNAL_SUFFIXES):
        return "链接指向内网地址"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return None
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_unspecified
    ):
        return "链接指向内网地址"
    return None


def _validation_error(exc: FieldValidationError) -> ApiError:
    return ApiError("VALIDATION_ERROR", exc.message, 400, {"field": exc.field})


@router.post("/api/v1/competitors/import")
def import_competitor(req: CompetitorImportRequest, request: Request):
    """按链接抓取公开商品页并抽取结构化资料；演示模式不访问外网。"""
    url = (req.url or "").strip()
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    if forced or not llm_config.text_ready(cfg):
        return {"product": demo_product(url), "demo": True}
    unsafe_reason = _unsafe_url_reason(url)
    if unsafe_reason:
        raise ApiError("UNSAFE_URL", f"链接不可用：{unsafe_reason}", 400)
    try:
        final_url, html = safe_fetch_page(url)
    except UnsafePageError as exc:
        raise ApiError("FETCH_FAILED", "商品页抓取失败，请检查链接后重试", 422) from exc
    try:
        product = extract_product(html, final_url, cfg=agent_cfg(cfg))
    except FieldValidationError as exc:
        raise _validation_error(exc) from exc
    except ValueError as exc:
        raise ApiError("PRODUCT_DATA_UNAVAILABLE", "页面没有可识别的商品资料，请手动填写", 422) from exc
    except Exception as exc:
        raise ApiError("PRODUCT_DATA_UNAVAILABLE", "商品页解析失败，请手动填写", 422) from exc
    return {"product": product, "demo": False}


def _accepts_stream(accept: str) -> bool:
    for entry in accept.split(","):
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


def _report_context(task_id: str) -> tuple[dict, bool]:
    task = get_repository().get_task(task_id)
    if task is None:
        raise ApiError("NOT_FOUND", "来源报告不存在", 404)
    result = task.get("result") or {}
    info = task.get("info") or {}
    return {
        "info": {field: str(info.get(field) or "")[:400] for field in ("category", "platform", "market")},
        "languages": list(info.get("languages") or [])[:3],
        "sections": {
            **{section: str(result.get(section) or "")[:2500] for section in ("insight", "listing", "quality")},
            "compliance": compliance_markdown((result.get("compliance") or [])[:20])[:2500],
        },
    }, bool(result.get("demo"))


async def _stream_comparison(payload: dict, own: dict, competitors: list[dict], cfg, context, task_id):
    if payload["demo"]:
        analysis = demo_analysis(own, competitors)
        yield format_event("summary_delta", {"text": analysis["summary"]})
        yield format_event("done", {**payload, "analysis": analysis})
        return
    pending = output = None
    text = preview = ""

    def next_chunk():
        with llm_scope(task_id) if task_id else nullcontext():
            return asyncio.create_task(anext(output))

    try:
        messages, products = analysis_messages(own, competitors, context)
        output = stream_llm_messages(messages, temperature=0.3, cfg=cfg)
        pending = next_chunk()
        while True:
            done, _ = await asyncio.wait({pending}, timeout=HEARTBEAT_SECONDS)
            if not done:
                yield ": ping\n\n"
                continue
            try:
                text += pending.result()
            except StopAsyncIteration:
                break
            if len(text) > 100_000:
                raise ValueError("Analysis exceeded output limit")
            pending = next_chunk()
            current = summary_preview(text) if len(text) <= 6000 else preview
            if current.startswith(preview) and current != preview:
                yield format_event("summary_delta", {"text": current[len(preview):]})
                preview = current
        analysis = normalize_analysis(parse_model_json(text), products)
        terminal = format_event("done", {**payload, "analysis": analysis})
    except Exception:
        terminal = format_event("error", {"error": {
            "code": "LLM_UNAVAILABLE", "message": "AI 分析暂时不可用，请稍后重试",
        }})
    finally:
        with anyio.CancelScope(shield=True):
            if pending is not None:
                pending.cancel()
                await asyncio.gather(pending, return_exceptions=True)
            if output is not None:
                with (llm_scope(task_id) if task_id else nullcontext()), suppress(Exception):
                    await output.aclose()
    yield terminal


@router.post("/api/v1/competitors/compare", responses={
    200: {"content": {"text/event-stream": {"schema": {"type": "string"}}},
          "description": "Comparison JSON or analysis SSE: summary_delta, done, error"},
})
def compare_competitors(req: CompetitorCompareRequest, request: Request):
    """自家产品与 1–4 个竞品对比，按需追加 AI 分析。"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    demo = forced or not llm_config.text_ready(cfg)
    try:
        own = normalize_product(req.own_product.model_dump(), "own_product.")
    except FieldValidationError as exc:
        raise _validation_error(exc) from exc
    if not MIN_COMPETITORS <= len(req.competitors) <= MAX_COMPETITORS:
        raise ApiError("VALIDATION_ERROR", "竞品数量需在 1–4 个之间", 400, {"field": "competitors"})
    competitors = []
    for index, item in enumerate(req.competitors):
        try:
            competitors.append(normalize_product(item.model_dump(), f"competitors[{index}]."))
        except FieldValidationError as exc:
            raise _validation_error(exc) from exc
    payload = {
        "own_product": own,
        "comparisons": build_comparisons(own, competitors),
        "demo": demo,
    }
    if not req.analyze:
        return payload
    task_id = req.report_context.task_id.strip() if req.report_context else None
    if req.report_context and (not task_id or len(task_id) > 100):
        raise ApiError("VALIDATION_ERROR", "来源报告 ID 无效", 400, {"field": "report_context.task_id"})
    context = None
    if task_id:
        context, report_demo = _report_context(task_id)
        payload["demo"] = demo or report_demo
    resolved = agent_cfg(cfg)
    if _accepts_stream(request.headers.get("accept", "")):
        return EventStreamResponse(_stream_comparison(payload, own, competitors, resolved, context, task_id))
    if payload["demo"]:
        payload["analysis"] = demo_analysis(own, competitors)
        return payload
    try:
        with llm_scope(task_id) if task_id else nullcontext():
            if context is None:
                payload["analysis"] = analyze_products(own, competitors, cfg=resolved)
            else:
                payload["analysis"] = analyze_products(own, competitors, cfg=resolved, report_context=context)
    except Exception as exc:
        raise ApiError("LLM_UNAVAILABLE", "AI 分析暂时不可用，请稍后重试", 503) from exc
    return payload
