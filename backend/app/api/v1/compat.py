"""旧路径薄转发：/api/health 复用 build_health 并映射回旧响应形状。"""
from fastapi import APIRouter, Request

from .health import build_health

router = APIRouter()


@router.get("/api/health")
def health_compat(request: Request):
    """旧健康检查：字段名/含义保持不变，业务仍走同一 build_health。"""
    data = build_health(request)
    models = data["models"]
    mode = data["mode"]
    return {
        "ok": data["ok"],
        "vision_configured": models["vision"]["configured"],
        "image_configured": models["image"]["configured"],
        "text_configured": models["text"]["configured"],
        "demo_mode": mode["demo"],
        "mode_source": mode["source"],
        "text_model": models["text"]["model"],
        "vision_model": models["vision"]["model"],
        "image_model": models["image"]["model"],
    }