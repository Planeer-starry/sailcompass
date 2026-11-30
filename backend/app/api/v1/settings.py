"""连通测试路由。"""
from fastapi import APIRouter

from ...agents import llm_config
from .schemas import TestConfigRequest

router = APIRouter()


@router.post("/api/test-config")
def test_config(req: TestConfigRequest):
    """连通测试：HTTP 200 返回 ok/error，失败原因明文返回"""
    return llm_config.test_llm_config(req.base_url, req.api_key, req.model)