"""M6a 可观测指标：进程内计数 / LLM 耗时直方图 / 任务状态 gauge，渲染 Prometheus 文本。

只写内存（进程重启归零），不依赖外部 APM；渲染时实时向仓储取任务状态，
避免后台线程与请求线程之间共享额外状态。
"""
from __future__ import annotations

import threading

from starlette.middleware.base import BaseHTTPMiddleware

from ..storage.repository import get_repository

TASK_STATUSES = ("running", "done", "failed")
TASK_SAMPLE_LIMIT = 100

# 直方图固定桶（秒）：覆盖演示与真实 LLM 的常见耗时区间
LLM_LATENCY_BUCKETS = (0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0)

_LOCK = threading.Lock()
_requests: dict[tuple[str, str], int] = {}
_llm_calls: dict[str, int] = {}
_llm_latency: dict[str, dict] = {}


def inc_request(path: str, status: int | str) -> None:
    """累计一次请求（按路径 + 状态码）。"""
    key = (str(path or ""), str(status))
    with _LOCK:
        _requests[key] = _requests.get(key, 0) + 1


def observe_llm(capability: str, seconds: float) -> None:
    """记录一次 LLM 调用次数与耗时（计入直方图桶、总和、次数）。"""
    name = str(capability or "").strip() or "text"
    value = max(0.0, float(seconds or 0.0))
    with _LOCK:
        _llm_calls[name] = _llm_calls.get(name, 0) + 1
        stat = _llm_latency.setdefault(
            name,
            {"buckets": [0] * len(LLM_LATENCY_BUCKETS), "sum": 0.0, "count": 0},
        )
        # Prometheus 直方图桶语义是累积计数：每个满足 value <= le 的桶都要 +1
        for index, bound in enumerate(LLM_LATENCY_BUCKETS):
            if value <= bound:
                stat["buckets"][index] += 1
        stat["sum"] += value
        stat["count"] += 1


def _task_counts() -> dict[str, int]:
    """从仓储取最近任务统计状态分布；仓储异常时全部记 0，指标端点不应因此 500。"""
    counts = {status: 0 for status in TASK_STATUSES}
    try:
        tasks = get_repository().list_tasks(TASK_SAMPLE_LIMIT)
    except Exception:
        return counts
    for task in tasks or []:
        status = str((task or {}).get("status", ""))
        if status in counts:
            counts[status] += 1
    return counts


def _escape(value: str) -> str:
    """Prometheus 标签值转义：反斜杠、双引号、换行。"""
    return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render_prometheus() -> str:
    """渲染 Prometheus 文本曝光格式（text/plain; version=0.0.4）。"""
    with _LOCK:
        requests = sorted(_requests.items())
        calls = sorted(_llm_calls.items())
        latency = {name: dict(stat) for name, stat in _llm_latency.items()}

    lines: list[str] = [
        "# HELP sailcompass_requests_total 累计处理请求数（按路径与状态码）",
        "# TYPE sailcompass_requests_total counter",
    ]
    for (path, status), count in requests:
        lines.append(
            f'sailcompass_requests_total{{path="{_escape(path)}",status="{_escape(status)}"}} {count}'
        )

    lines.append("# HELP sailcompass_llm_calls_total LLM 调用次数（按能力）")
    lines.append("# TYPE sailcompass_llm_calls_total counter")
    if not calls:
        calls = [("text", 0)]
    for capability, count in calls:
        lines.append(
            f'sailcompass_llm_calls_total{{capability="{_escape(capability)}"}} {count}'
        )

    lines.append("# HELP sailcompass_llm_latency_seconds LLM 调用耗时分布（秒）")
    lines.append("# TYPE sailcompass_llm_latency_seconds histogram")
    if not latency:
        latency["text"] = {"buckets": [0] * len(LLM_LATENCY_BUCKETS), "sum": 0.0, "count": 0}
    for capability in sorted(latency):
        stat = latency[capability]
        for index, bound in enumerate(LLM_LATENCY_BUCKETS):
            lines.append(
                f'sailcompass_llm_latency_seconds_bucket{{le="{bound}",'
                f'capability="{_escape(capability)}"}} {stat["buckets"][index]}'
            )
        lines.append(
            f'sailcompass_llm_latency_seconds_bucket{{le="+Inf",'
            f'capability="{_escape(capability)}"}} {stat["count"]}'
        )
        lines.append(
            f'sailcompass_llm_latency_seconds_sum{{capability="{_escape(capability)}"}} {stat["sum"]}'
        )
        lines.append(
            f'sailcompass_llm_latency_seconds_count{{capability="{_escape(capability)}"}} {stat["count"]}'
        )

    lines.append("# HELP sailcompass_tasks 任务数量（按状态）")
    lines.append("# TYPE sailcompass_tasks gauge")
    counts = _task_counts()
    for status in TASK_STATUSES:
        lines.append(f'sailcompass_tasks{{status="{status}"}} {counts[status]}')

    return "\n".join(lines) + "\n"

class MetricsMiddleware(BaseHTTPMiddleware):
    """每个请求结束后按 (path, status) 计数；未处理异常按 500 记。"""

    async def dispatch(self, request, call_next):
        path = request.url.path
        try:
            response = await call_next(request)
        except Exception:
            inc_request(path, 500)
            raise
        inc_request(path, response.status_code)
        return response