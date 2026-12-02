"""多语翻译路由。"""
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ...agents import llm_config, translate_text
from ...demo import translate as demo_translate
from ._deps import agent_cfg, force_demo
from .schemas import TranslateRequest

router = APIRouter()


@router.post("/api/translate")
def translate(req: TranslateRequest, request: Request):
    """独立于四项流水线的多语翻译；保留型号、参数、单位、认证编号"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    text = (req.text or "").strip()
    if not text:
        return JSONResponse(status_code=400, content={"error": "请先粘贴要翻译的原文"})
    if len(text) > 12000:
        return JSONResponse(status_code=400, content={"error": "原文太长了，请控制在 12000 字以内"})
    languages = [x.strip() for x in (req.languages or []) if x.strip()]
    if not languages:
        return JSONResponse(status_code=400, content={"error": "请选择至少 1 种目标语言"})
    if forced or not llm_config.text_ready(cfg):
        return {
            "translation": demo_translate.generate_demo_translation(
                text,
                req.doc_type,
                languages,
                (req.terms or "").strip(),
                (req.market or "").strip(),
                (req.platform or "").strip(),
            ),
            "demo": True,
        }
    try:
        result = translate_text(
            text,
            req.doc_type,
            languages,
            (req.terms or "").strip(),
            (req.market or "").strip(),
            (req.platform or "").strip(),
            cfg=agent_cfg(cfg),
        )
        return {"translation": result}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": f"翻译失败：{e}"})