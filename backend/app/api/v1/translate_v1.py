"""M5a v1 多语翻译：复用旧 /api/translate 逻辑，错误统一走 ApiError。

M38：可选 market / market_style（benefit/evidence/usage/lifestyle）分市场文案风格。
校验失败 422 VALIDATION_ERROR + details.field；风格仅对商品上架文案生效，
实际注入时响应附加 localization，演示结果不返回该字段。
"""
from fastapi import APIRouter, Request

from ...agents import cache as llm_cache
from ...agents import llm_config, translate_text
from ...agents.market_copy import is_listing_doc
from ...demo import translate as demo_translate
from ...domain import degrade, market_styles
from ...observability import mask_secret
from ._deps import agent_cfg, force_demo
from .errors import ApiError
from .schemas import TranslateRequest

router = APIRouter()

MAX_TEXT_LEN = 12000

_TRANSLATE_RESPONSE_SCHEMA = {
    "description": "translation 为译文文本；demo 为演示标记；"
                   "真实模式实际应用市场风格时附加 localization（演示/降级省略）",
    "content": {"application/json": {"schema": {
        "type": "object",
        "properties": {
            "translation": {"type": "string"},
            "demo": {"type": "boolean"},
            "degraded": {"type": "boolean",
                         "description": "M44：模型繁忙（429/503/超时）本次请求降级为演示结果"},
            "note": {"type": "string", "description": "降级说明（degraded=true 时返回）"},
            "localization": {
                "type": "object",
                "description": "仅在实际使用对应风格指令时返回",
                "properties": {
                    "market": {"type": "string"},
                    "market_style": {"type": "string", "enum": list(market_styles.COPY_STYLES)},
                },
                "required": ["market", "market_style"],
            },
        },
        "required": ["translation"],
    }}},
}


def _safe_message(error: Exception, api_key: str) -> str:
    """错误文本去掉密钥，避免密钥随异常信息返回前端。"""
    message = str(error)
    if api_key and api_key in message:
        message = message.replace(api_key, mask_secret(api_key))
    return message


@router.post("/api/v1/translate", responses={200: _TRANSLATE_RESPONSE_SCHEMA})
def translate_v1(req: TranslateRequest, request: Request):
    """多语翻译：演示模式返回术语表占位，真实模式调文本模型。"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    text = (req.text or "").strip()
    if not text:
        raise ApiError("VALIDATION_ERROR", "请先粘贴要翻译的原文", 400)
    if len(text) > MAX_TEXT_LEN:
        raise ApiError("VALIDATION_ERROR", "原文太长了，请控制在 12000 字以内", 400)
    languages = [x.strip() for x in (req.languages or []) if x.strip()]
    if not languages:
        raise ApiError("VALIDATION_ERROR", "请选择至少 1 种目标语言", 400)
    terms = (req.terms or "").strip()
    market = (req.market or "").strip()
    platform = (req.platform or "").strip()
    # M38：market_style 校验先于演示/真实分支（无效组合与模式无关）
    style = (req.market_style or "").strip()
    problem = market_styles.validate_market_style(market, style, market_styles.COPY_STYLES)
    if problem:
        field, message = problem
        raise ApiError("VALIDATION_ERROR", message, 422, {"field": field})
    # 实际应用判定：风格 + 商品上架文案（其他材料保留原有翻译流程）
    style_applied = bool(style) and is_listing_doc(req.doc_type)
    if forced or not llm_config.text_ready(cfg):
        return {
            "translation": demo_translate.generate_demo_translation(
                text, req.doc_type, languages, terms, market, platform
            ),
            "demo": True,
        }
    try:
        result = translate_text(
            text, req.doc_type, languages, terms, market, platform,
            market_style=style, cfg=agent_cfg(cfg),
        )
    except Exception as error:
        if degrade.is_degradable_error(error):
            llm_cache.record_degraded()
            return {
                "translation": demo_translate.generate_demo_translation(
                    text, req.doc_type, languages, terms, market, platform
                ),
                "demo": True,
                "degraded": True,
                "note": degrade.DEGRADE_NOTE,
            }
        raise ApiError("TRANSLATE_FAILED", f"翻译失败：{_safe_message(error, cfg.get('api_key') or '')}", 500)
    response = {"translation": result}
    if style_applied:
        response["localization"] = {"market": market, "market_style": style}
    return response
