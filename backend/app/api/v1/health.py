"""健康检查路由。"""
from fastapi import APIRouter, Request

from ...agents import llm_config
from ._deps import force_demo

router = APIRouter()


@router.get("/api/health")
def health(request: Request):
    """健康检查：存活 + 各能力配置状态 + 模式来源（header > .env > 演示模式）"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    text_ok = llm_config.text_ready(cfg)
    return {
        "ok": True,
        "vision_configured": llm_config.vision_ready(cfg),
        "image_configured": llm_config.image_ready(cfg),
        "text_configured": text_ok,
        "demo_mode": forced or not text_ok,
        "mode_source": "forced" if forced else "auto",
        "text_model": cfg["text_model"],
        "vision_model": cfg["vision_model"],
        "image_model": cfg["image_model"],
    }