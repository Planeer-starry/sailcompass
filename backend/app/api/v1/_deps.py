"""HTTP 关注点小工具：演示模式判定、请求头配置透传、演示数据读取与响应转换。"""
import json

from fastapi.responses import JSONResponse

from ...agents import llm_config
from ...auth import principal
from ...config import APP_DIR

DEMO_DATA_PATH = APP_DIR / "agents" / "prompts" / "demo_answers.json"
_demo_data = None


def force_demo(request) -> bool:
    """是否强制演示。

    - 账号系统启用：admin / user 不强制（按服务端配置判定，普通账号也能用平台 AI）；
    - visitor 一律强制演示；
    - legacy（未启用）或 machine（X-App-Key）：沿用 X-Force-Mode: demo 的旧语义。
    """
    identity = principal(request)
    if identity in ("legacy", "machine"):
        return request.headers.get("X-Force-Mode", "").strip().lower() == "demo"
    if identity in ("admin", "user"):
        return False
    return True


def agent_cfg(cfg: dict):
    """请求头触发的配置才透传给 Agent；.env / 个人配置返回 None，沿用按 cfg 构造的临时客户端"""
    return cfg if cfg.get("from_header") else None


def demo_for(request, cfg: dict, capability: str) -> bool:
    """按身份与能力配置判定是否演示。

    - visitor：一律演示；
    - admin / user：对应能力未配置即演示；
    - legacy / machine：沿用旧 X-Force-Mode: demo，且能力未配置时演示。
    """
    identity = principal(request)
    if identity == "visitor":
        return True
    ready = llm_config.capability_ready(cfg, capability)
    if identity in ("admin", "user"):
        return not ready
    forced = request.headers.get("X-Force-Mode", "").strip().lower() == "demo"
    return forced or not ready


def load_demo_data() -> dict:
    """读取演示问答/识图/模型清单；首次读取后缓存，文件缺失时抛出明确异常"""
    global _demo_data
    if _demo_data is None:
        _demo_data = json.loads(DEMO_DATA_PATH.read_text(encoding="utf-8"))
    return _demo_data


def demo_ask_answer(question: str) -> str:
    """演示模式首页问答：按关键词返回预置回答，未命中给兜底引导"""
    ask = load_demo_data()["ask"]
    upper = question.upper()
    if any(keyword.upper() in upper for keyword in ask["cert_keywords"]):
        return ask["cert_answer"]
    if any(keyword in question for keyword in ask["time_keywords"]):
        return ask["time_answer"]
    return ask["fallback_answer"]


def to_response(payload: dict):
    """domain 层用 status 标记失败：弹出 status 后按错误码返回；成功体原样返回"""
    if "status" in payload:
        body = dict(payload)
        status = body.pop("status")
        return JSONResponse(status_code=status, content=body)
    return payload