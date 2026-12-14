import asyncio
import json
import time
from threading import Lock

import httpx


class SourceError(RuntimeError):
    pass


class RateBudget:
    """Per-process rate gates shared by all accounts. A retry spends another slot."""

    def __init__(self):
        self._lock = Lock()
        self._next = {}

    async def wait(self, key, interval):
        with self._lock:
            now = time.monotonic()
            due = max(now, self._next.get(key, now))
            if due - now > 12:
                raise SourceError('本服务的采集额度正忙，请稍后重试')
            self._next[key] = due + interval
        if due > now:
            await asyncio.sleep(due - now)


budget = RateBudget()


async def fetch(client, method, url, *, key, interval, json_body=True, **kwargs):
    for attempt in range(2):
        await budget.wait(key, interval)
        try:
            async with asyncio.timeout(18):
                async with client.stream(method, url, follow_redirects=False, **kwargs) as response:
                    code = response.status_code
                    if code in (401, 403, 429):
                        messages = {401: '认证未通过', 403: '访问权限不足或来源拒绝请求', 429: '数据源限流，请稍后重试'}
                        raise SourceError(f'{messages[code]}（HTTP {code}）')
                    if code in (500, 502, 503, 504) and not attempt:
                        continue
                    if code != 200:
                        raise SourceError(f'数据源返回 HTTP {code}')
                    body = bytearray()
                    async for chunk in response.aiter_bytes(32768):
                        body.extend(chunk)
                        if len(body) > 1_250_000:
                            raise SourceError('数据源响应超出允许大小')
                    if not json_body:
                        return body.decode('utf-8', errors='replace')
                    content_type = response.headers.get('content-type', '')
                    if 'json' not in content_type.lower():
                        raise SourceError('数据源未返回 JSON')
                    result = json.loads(body)
                    if not isinstance(result, dict):
                        raise SourceError('数据源返回结构不受支持')
                    return result
        except (httpx.TimeoutException, httpx.TransportError, TimeoutError) as exc:
            if attempt:
                raise SourceError('无法连接数据源或请求超时') from exc
        except ValueError as exc:
            raise SourceError('数据源响应无法解析') from exc
    raise SourceError('数据源暂时不可用')
