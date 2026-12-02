"""M5a v1 多语翻译：复用旧 /api/translate 逻辑，错误统一走 ApiError。"""
from fastapi import APIRouter, Request

from ...agents import llm_config, translate_text
from ...demo import translate as demo_translate
from ...observability import mask_secret
from ._deps import agent_cfg, force_demo
from .errors import ApiError
from .schemas import TranslateRequest

router = APIRouter()

MAX_TEXT_LEN = 12000


def _safe_message(error: Exception, api_key: str) -> str:
    """错误文本去掉密钥，避免密钥随异常信息返回前端。"""
    message = str(error)
    if api_key and api_key in message:
        message = message.replace(api_key, mask_secret(api_key))
    return message


@router.post("/api/v1/translate")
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
    if forced or not llm_config.text_ready(cfg):
        return {
            "translation": demo_translate.generate_demo_translation(
                text, req.doc_type, languages, terms, market, platform
            ),
            "demo": True,
        }
    try:
        result = translate_text(
            text, req.doc_type, languages, terms, market, platform, cfg=agent_cfg(cfg)
        )
    except Exception as error:
        raise ApiError("TRANSLATE_FAILED", f"翻译失败：{_safe_message(error, cfg.get('api_key') or '')}", 500)
    return {"translation": result}