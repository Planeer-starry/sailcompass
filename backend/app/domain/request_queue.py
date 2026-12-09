"""M44 模型调用并发保护：进程内 FIFO 排队（threading.Condition 实现）。

任务书原文为 asyncio.Semaphore；实际调用栈（FastAPI def 端点线程池、后台流水线
线程、生图同步 SDK）均为同步线程，asyncio.Semaphore 无法跨线程保护，故用
threading.Condition 实现等价语义：

- 最大并发：LLM_MAX_CONCURRENT（默认 5）个模型调用同时在途；
- FIFO 排队：超出的调用按先后顺序排队，队列上限 LLM_QUEUE_MAX（默认 20）；
- 队列满：抛 LLMQueueFull → 调用方转 429 RATE_LIMITED（建议稍后重试）；
- 排队超时：等待超过 LLM_QUEUE_TIMEOUT（默认 15 秒）→ LLMQueueTimeout → 503。

多 worker：本队列是进程内资源，各 worker 独立计数（总并发 = worker 数 × 上限），
不做跨进程协调（不引入 Redis，如实局限）。演示模式不走模型调用，天然不排队。
"""
import logging
import os
import threading
import time
from collections import deque
from contextlib import asynccontextmanager, contextmanager
from math import isfinite

import anyio

logger = logging.getLogger(__name__)

DEFAULT_MAX_CONCURRENT = 5
DEFAULT_QUEUE_MAX = 20
DEFAULT_QUEUE_TIMEOUT = 15.0


class LLMQueueFull(Exception):
    """排队队列已满：调用方应转 429 RATE_LIMITED。"""

    code = "RATE_LIMITED"
    status = 429
    message = "当前请求较多，请稍后重试"


class LLMQueueTimeout(Exception):
    """排队等待超时：调用方应转 503 QUEUE_TIMEOUT。"""

    code = "QUEUE_TIMEOUT"
    status = 503
    message = "排队等待超时，请稍后重试"


def _positive_int_env(name: str, default: int) -> int:
    """读取正整数环境变量：非法或 <1 回退默认并记警告。"""
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        logger.warning("环境变量 %s=%r 非法，回退默认 %s", name, raw, default)
        return default
    if value < 1:
        logger.warning("环境变量 %s=%r 必须 >=1，回退默认 %s", name, raw, default)
        return default
    return value


def max_concurrent() -> int:
    """最大并发模型调用数（LLM_MAX_CONCURRENT，默认 5）。"""
    return _positive_int_env("LLM_MAX_CONCURRENT", DEFAULT_MAX_CONCURRENT)


def queue_max() -> int:
    """排队上限（LLM_QUEUE_MAX，默认 100）。"""
    return _positive_int_env("LLM_QUEUE_MAX", DEFAULT_QUEUE_MAX)


def queue_timeout() -> float:
    """排队超时秒数（LLM_QUEUE_TIMEOUT，默认 120；非法或 <=0 回退默认）。"""
    raw = (os.getenv("LLM_QUEUE_TIMEOUT") or "").strip()
    if not raw:
        return DEFAULT_QUEUE_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        logger.warning("环境变量 LLM_QUEUE_TIMEOUT=%r 非法，回退默认 %s", raw, DEFAULT_QUEUE_TIMEOUT)
        return DEFAULT_QUEUE_TIMEOUT
    return value if isfinite(value) and value > 0 else DEFAULT_QUEUE_TIMEOUT


# 进程内状态（观测口径：active 为在途模型调用数，waiting 为排队数）
_cond = threading.Condition()
_pending = deque()
_active = 0


def snapshot() -> dict:
    """当前队列观测快照（active / waiting），供日志与压测观察。"""
    with _cond:
        return {"active": _active, "waiting": len(_pending)}


def _enqueue(source: str) -> object:
    ticket = object()
    with _cond:
        if len(_pending) >= queue_max():
            logger.warning("llm queue full: source=%s", source)
            raise LLMQueueFull(LLMQueueFull.message)
        _pending.append(ticket)
    return ticket


def _try_acquire(ticket: object, limit: int) -> bool:
    global _active
    if _active >= limit or _pending[0] is not ticket:
        return False
    _pending.popleft()
    _active += 1
    _cond.notify_all()
    return True


def _finish(ticket: object, acquired: bool) -> None:
    global _active
    with _cond:
        if acquired:
            _active -= 1
        else:
            _pending.remove(ticket)
        _cond.notify_all()


@contextmanager
def llm_slot(source: str = "text"):
    """占一个模型调用槽位：超过并发即 FIFO 排队；队列满 / 超时抛对应异常。

    排队等待发生在进入 with 之前（调用方的 llm_call 记录与耗时统计不含排队时间，
    保持既有口径）。退出时归还槽位并唤醒一个等待者。
    """
    limit = max_concurrent()
    deadline = time.monotonic() + queue_timeout()
    ticket = _enqueue(source)
    acquired = False
    try:
        with _cond:
            while not _try_acquire(ticket, limit):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise LLMQueueTimeout(LLMQueueTimeout.message)
                _cond.wait(remaining)
            acquired = True
        yield
    finally:
        _finish(ticket, acquired)


@asynccontextmanager
async def async_llm_slot(source: str = "text-stream"):
    """流式调用共享同一 FIFO，等待可取消且不占用请求线程池。"""
    limit = max_concurrent()
    deadline = time.monotonic() + queue_timeout()
    ticket = _enqueue(source)
    acquired = False
    try:
        while not acquired:
            with _cond:
                acquired = _try_acquire(ticket, limit)
            if not acquired:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise LLMQueueTimeout(LLMQueueTimeout.message)
                await anyio.sleep(min(remaining, 0.05))
        yield
    finally:
        _finish(ticket, acquired)
