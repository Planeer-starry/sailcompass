"""M5a v1 设置：连通测试（错误脱敏）与服务端配置概览（只给 host，不给密钥）。"""
from urllib.parse import urlsplit

from fastapi import APIRouter, Request

from ... import auth
from ...agents import llm_config
from ...observability import mask_secret
from ...settings import get_settings
from .errors import ApiError
from .schemas import TestConfigRequest

router = APIRouter()

MAX_ERROR_LEN = 300


class _EnvOnlyRequest:
    """无请求头配置的鸭子对象：让 resolve_llm_config 只读取 .env。"""

    headers: dict = {}


def _host(value: str) -> str:
    """只取主机名：不含协议、路径与查询串，避免泄露网关细节。"""
    try:
        return urlsplit((value or "").strip()).hostname or ""
    except ValueError:
        return ""


def _redact(text: str, api_key: str) -> str:
    """错误文本里出现的密钥一律掩码，并截断到 300 字。"""
    if api_key and api_key in text:
        text = text.replace(api_key, mask_secret(api_key))
    return text[:MAX_ERROR_LEN]


@router.post("/api/v1/settings/test")
def test_settings_v1(req: TestConfigRequest, request: Request):
    """连通测试：管理员用服务端配置测试；普通账号/访客无权使用；旧机器调用沿用请求体。"""
    identity = auth.principal(request)
    if identity in ("user", "visitor"):
        raise ApiError("FORBIDDEN", "当前账号无权配置或测试平台模型", 403)
    if identity == "admin":
        cfg = llm_config.env_config()
        result = llm_config.test_llm_config(cfg["base_url"], cfg["api_key"], cfg["text_model"])
        api_key = (cfg["api_key"] or "").strip()
    else:
        result = llm_config.test_llm_config(req.base_url, req.api_key, req.model)
        api_key = (req.api_key or "").strip()
    if not result.get("ok"):
        return {"ok": False, "error": _redact(str(result.get("error", "")), api_key)}
    return {"ok": True, "latency_ms": int(result.get("latency_ms", 0) or 0)}


@router.get("/api/v1/settings")
def get_settings_v1():
    """当前服务端模型配置：managed 由开关决定，providers 只暴露 host / model / configured。"""
    cfg = llm_config.resolve_llm_config(_EnvOnlyRequest())
    return {
        "managed": not get_settings().security_allow_browser_llm_config,
        "providers": {
            "text": {
                "base_url_host": _host(cfg.get("base_url", "")),
                "model": cfg.get("text_model", ""),
                "configured": llm_config.text_ready(cfg),
            },
            "vision": {
                "base_url_host": _host(cfg.get("vision_base_url", "")),
                "model": cfg.get("vision_model", ""),
                "configured": llm_config.vision_ready(cfg),
            },
            "image": {
                "base_url_host": _host(cfg.get("image_base_url", "")),
                "model": cfg.get("image_model", ""),
                "configured": llm_config.image_ready(cfg),
            },
        },
    }