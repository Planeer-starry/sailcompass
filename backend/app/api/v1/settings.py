"""连通测试路由（旧 /api 兼容）。"""
from fastapi import APIRouter, Request

from ... import auth
from ...agents import llm_config
from .errors import ApiError
from .schemas import TestConfigRequest

router = APIRouter()


@router.post("/api/test-config")
def test_config(req: TestConfigRequest, request: Request):
    """连通测试：管理员用服务端配置；普通账号/访客无权使用；旧机器调用沿用请求体。"""
    identity = auth.principal(request)
    if identity in ("user", "visitor"):
        raise ApiError("FORBIDDEN", "当前账号无权配置或测试平台模型", 403)
    if identity == "admin":
        cfg = llm_config.env_config()
        return llm_config.test_llm_config(cfg["base_url"], cfg["api_key"], cfg["text_model"])
    return llm_config.test_llm_config(req.base_url, req.api_key, req.model)