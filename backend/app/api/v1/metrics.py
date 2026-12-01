"""v1 可观测指标：Prometheus 文本曝光（无需认证，只暴露聚合计数）。"""
from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from ...observability.metrics import render_prometheus

router = APIRouter()

PROMETHEUS_MEDIA_TYPE = "text/plain; version=0.0.4"


@router.get("/api/v1/metrics")
def metrics() -> PlainTextResponse:
    """返回 Prometheus 抓取格式：请求数、LLM 调用与耗时、任务状态。"""
    return PlainTextResponse(render_prometheus(), media_type=PROMETHEUS_MEDIA_TYPE)