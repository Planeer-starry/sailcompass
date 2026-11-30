"""健康检查：唯一 build_health service，供 /api/v1/health 与旧 /api/health(compat) 复用。"""
import urllib.parse

from fastapi import APIRouter, Request

from ...agents import llm_config
from ...settings import get_settings
from ._deps import force_demo

router = APIRouter()


def _host(url: str) -> str:
    """取 URL 主机名，不回显密钥/路径。"""
    return urllib.parse.urlsplit(url or "").hostname or ""


def build_health(request: Request) -> dict:
    """汇总存活、版本、模式与各模型配置状态（判定复用 llm_config，不重复实现）。"""
    settings = get_settings()
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    text_ok = llm_config.text_ready(cfg)
    return {
        "ok": True,
        "version": settings.app_version,
        "build": getattr(request.app.state, "build_id", ""),
        "git_sha": settings.git_sha,
        "mode": {"demo": forced or not text_ok, "source": "forced" if forced else "auto"},
        "models": {
            "text": {
                "configured": text_ok,
                "model": cfg["text_model"],
                "provider": _host(cfg["base_url"]),
            },
            "vision": {
                "configured": llm_config.vision_ready(cfg),
                "model": cfg["vision_model"],
                "provider": _host(cfg["vision_base_url"]),
            },
            "image": {
                "configured": llm_config.image_ready(cfg),
                "model": cfg["image_model"],
                "provider": _host(cfg["image_base_url"]),
            },
        },
    }


@router.get("/api/v1/health")
def health(request: Request):
    """v1 健康检查。"""
    return build_health(request)