"""M8a v1 竞品链路：链接导入与多品对比，错误统一走 ApiError。"""
import ipaddress
from urllib.parse import urlsplit

from fastapi import APIRouter, Request

from ...agents import llm_config
from ...domain.competitors import (
    MAX_COMPETITORS,
    MIN_COMPETITORS,
    FieldValidationError,
    analyze_products,
    build_comparisons,
    demo_analysis,
    demo_product,
    extract_product,
    normalize_product,
)
from ...security_net import UnsafePageError, safe_fetch_page
from ._deps import agent_cfg, force_demo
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


@router.post("/api/v1/competitors/compare")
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
    if demo:
        payload["analysis"] = demo_analysis(own, competitors)
        return payload
    try:
        payload["analysis"] = analyze_products(own, competitors, cfg=agent_cfg(cfg))
    except Exception as exc:
        raise ApiError("LLM_UNAVAILABLE", "AI 分析暂时不可用，请稍后重试", 503) from exc
    return payload