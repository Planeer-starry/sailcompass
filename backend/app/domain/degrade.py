"""M44 模型失败降级：模型 429/503/超时 → 该次请求降级演示结果。

- 判定：is_degradable_error（openai status_code、队列异常、超时类异常）
- 计数：degraded 计入 agents.cache 的 degraded_count（GET /api/v1/admin/cache/stats）
- 不缓存降级结果：降级走演示生成本地组装，不经模型调用，天然不写缓存
"""
from .request_queue import LLMQueueFull, LLMQueueTimeout

DEGRADE_NOTE = "模型繁忙，本次用演示结果"

# 可降级状态码：限流 / 服务不可用 / 上游超时
DEGRADABLE_STATUS = (429, 503, 504)


def error_status(exc: Exception) -> "int | None":
    """提取异常的 HTTP 语义状态码：429/503/超时返回对应码，其余 None。

    openai SDK 的 APIStatusError 及测试桩都带 status_code 属性；
    超时类（内置 TimeoutError 与类名含 Timeout）按 504 口径返回。
    """
    status = getattr(exc, "status_code", None)
    if isinstance(status, int):
        return status
    if isinstance(exc, TimeoutError) or "Timeout" in type(exc).__name__:
        return 504
    return None


def is_degradable_error(exc: Exception) -> bool:
    """是否可降级错误：模型限流/不可用/超时，或本服务队列满/排队超时。"""
    status = error_status(exc)
    if status is not None and status in DEGRADABLE_STATUS:
        return True
    if isinstance(exc, (LLMQueueFull, LLMQueueTimeout)):
        return True
    if isinstance(exc, TimeoutError) or "Timeout" in type(exc).__name__:
        return True
    if "RateLimit" in type(exc).__name__:
        return True
    return False


def is_degradable_status(status: "int | None") -> bool:
    """按状态码判定可降级（生图 error dict 的 status_code 通道）。"""
    return status is not None and status in DEGRADABLE_STATUS
