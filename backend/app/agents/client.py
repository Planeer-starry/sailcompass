"""LLM 网关基础：OpenAI 客户端、消息调用、提示词加载与产品信息拼装。"""
import asyncio
import os
import time
from contextlib import aclosing, suppress
from urllib.parse import urlsplit

import anyio
from openai import AsyncOpenAI, BadRequestError, OpenAI

from ..config import APP_DIR
from ..domain import catalog, request_queue
from ..domain.usage import call_usage
from ..observability.logging import mask_secret
from ..observability.metrics import observe_llm
from ..storage.llm_trace import get_llm_context, get_llm_preview
from ..storage.repository import record_llm_call
from . import cache
from .personal_transport import personal_http_options
from .pii_redact import mask_messages

# 提示词目录：backend/app/agents/prompts/
PROMPT_DIR = APP_DIR / "agents" / "prompts"

# OpenAI 客户端惰性单例：首次调用时才创建，保证 /api/health 不依赖 .env 也能用
_client = None

# 提示词里可用 catalog 渲染的枚举占位符
PLACEHOLDERS = ("categories", "platforms", "markets", "languages")

# llm_call 表记录的提示词版本号
PROMPT_VERSION = "m1b-v1"


def _get_client(cfg=None) -> OpenAI:
    """获取 OpenAI 客户端：cfg 有值用临时 client，不写全局；cfg=None 沿用原单例"""
    global _client
    if cfg and cfg.get("base_url") and cfg.get("api_key"):
        return OpenAI(
            base_url=cfg["base_url"],
            api_key=cfg["api_key"],
            timeout=180,
            max_retries=1,
            **personal_http_options(cfg, "text"),
        )
    if _client is None:
        base_url = os.getenv("API_BASE_URL")
        api_key = os.getenv("API_KEY")
        if not base_url or not api_key:
            raise RuntimeError("缺少 API_BASE_URL 或 API_KEY，请检查 .env 文件")
        # 超时与重试按已定决策：180 秒、重试 1 次
        _client = OpenAI(base_url=base_url, api_key=api_key, timeout=180, max_retries=1)
    return _client


def call_llm(system: str, user: str, temperature: float = 0.3, cfg=None) -> str:
    """两条消息的便捷封装（四段流水线用）"""
    return call_llm_messages(
        [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature,
        cfg=cfg,
    )


def _provider_host(cfg=None) -> str:
    """provider 只取 base_url 的 host，绝不带入 api_key"""
    base_url = (cfg or {}).get("base_url") or os.getenv("API_BASE_URL") or ""
    try:
        return urlsplit(base_url).hostname or ""
    except ValueError:
        return ""


def _record_llm_call(provider: str, model: str, started: float, usage, status: str, error: str) -> None:
    """写入用量和金额快照，保留 trace 旧字段的缺值语义。"""
    details = call_usage(usage, provider, model)
    task_id, section = get_llm_context()
    record_llm_call(
        task_id=task_id or "",
        section=section or "",
        capability="text",
        provider=provider,
        model=model,
        prompt_version=PROMPT_VERSION,
        latency_ms=max(0, int((time.monotonic() - started) * 1000)),
        tokens_in=details["input_tokens"] or 0,
        tokens_out=details["output_tokens"] or 0,
        usage_details=details,
        status=status,
        error=error,
    )


def _safe_error(exc: Exception, api_key: str) -> str:
    """错误文本去掉密钥并截断，避免 api_key 随异常信息进 llm_call 表"""
    text = f"{type(exc).__name__}: {exc}"
    if api_key:
        text = text.replace(api_key, mask_secret(api_key))
    return text[:500]


def call_llm_messages(messages: list, temperature: float = 0.3, cfg=None) -> str:
    """底层：完整 messages 列表调用大模型；异常原样抛出，由路由层转为错误响应

    成功与失败各写一行 llm_call（失败先记录再抛出）。
    """
    preview = get_llm_preview()
    if preview is not None:
        return asyncio.run(_collect_stream(messages, temperature, cfg, preview))

    model = (cfg or {}).get("text_model") or os.getenv("MODEL")
    if not model:
        raise RuntimeError("缺少 MODEL，请检查 .env 文件")
    messages = mask_messages(messages)
    task_id, _ = get_llm_context()
    key = cache.request_key(
        task_id,
        (cfg or {}).get("base_url") or os.getenv("API_BASE_URL"),
        model,
        (cfg or {}).get("api_key") or os.getenv("API_KEY"),
        messages,
        temperature,
    )
    cached = cache.lookup(key)
    if cached is not None:
        return cached

    with request_queue.llm_slot():
        text = _call_text(messages, temperature, cfg, model)
    cache.store(key, text)
    return text


def _call_text(messages: list, temperature: float, cfg, model: str) -> str:
    provider = _provider_host(cfg)
    started = time.monotonic()
    resp = None
    try:
        resp = _get_client(cfg).chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
        )
        text = resp.choices[0].message.content
        if not text or not text.strip():
            raise RuntimeError("模型返回了空内容，请重试")
    except Exception as e:
        _record_llm_call(
            provider, model, started, getattr(resp, "usage", None), "error",
            _safe_error(e, (cfg or {}).get("api_key") or os.getenv("API_KEY", "")),
        )
        raise
    finally:
        # 成功/失败都计入指标直方图，便于观察真实耗时与失败率
        observe_llm("text", time.monotonic() - started)
    _record_llm_call(provider, model, started, getattr(resp, "usage", None), "success", "")
    return text.strip()


def _new_stream_client(cfg=None) -> AsyncOpenAI:
    base_url = (cfg or {}).get("base_url") or os.getenv("API_BASE_URL")
    api_key = (cfg or {}).get("api_key") or os.getenv("API_KEY")
    if not base_url or not api_key:
        raise RuntimeError("缺少 API_BASE_URL 或 API_KEY，请检查 .env 文件")
    return AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=180, max_retries=0,
                       **personal_http_options(cfg, "text", asynchronous=True))


async def _open_text_stream(client, options, **request):
    try:
        return await client.chat.completions.create(**request, **options)
    except BadRequestError as error:
        parameter = getattr(error, "param", None)
        if not options or parameter not in ("stream_options", "stream_options.include_usage"):
            raise
        # The provider rejected the parameter before accepting the generation.
        return await client.chat.completions.create(**request)


async def stream_llm_messages(messages: list, temperature: float = 0.3, cfg=None):
    """Yield upstream text deltas and record one call, including cancelled streams."""
    async with request_queue.async_llm_slot():
        async with aclosing(_stream_text(mask_messages(messages), temperature, cfg)) as output:
            async for text in output:
                yield text


async def _stream_text(messages: list, temperature: float, cfg):
    model = (cfg or {}).get("text_model") or os.getenv("MODEL")
    if not model:
        raise RuntimeError("缺少 MODEL，请检查 .env 文件")
    client = _new_stream_client(cfg)
    provider = _provider_host(cfg)
    started = time.monotonic()
    options = {}
    if os.getenv("LLM_STREAM_INCLUDE_USAGE", "1").strip().lower() not in ("0", "false", "no"):
        options["stream_options"] = {"include_usage": True}
    upstream = None
    usage = None
    status, error = "cancelled", ""
    has_text = False
    try:
        upstream = await _open_text_stream(
            client, options, model=model, messages=messages, temperature=temperature, stream=True
        )
        async for chunk in upstream:
            usage = getattr(chunk, "usage", None) or usage
            if not chunk.choices:
                continue
            text = chunk.choices[0].delta.content
            if text:
                has_text = has_text or bool(text.strip())
                yield text
        if not has_text:
            raise RuntimeError("模型返回了空内容，请重试")
        status = "success"
    except Exception as exc:
        status = "error"
        error = _safe_error(exc, (cfg or {}).get("api_key") or os.getenv("API_KEY", ""))
        raise
    finally:
        with anyio.CancelScope(shield=True):
            if upstream is not None:
                with suppress(Exception):
                    await upstream.close()
            with suppress(Exception):
                await client.close()
            observe_llm("text", time.monotonic() - started)
            await anyio.to_thread.run_sync(_record_llm_call, provider, model, started, usage, status, error)


async def _collect_stream(messages, temperature, cfg, preview) -> str:
    parts = []
    async with aclosing(stream_llm_messages(messages, temperature, cfg)) as output:
        async for text in output:
            parts.append(text)
            preview(text)
    return "".join(parts).strip()


def load_prompt(name: str) -> str:
    """读取 agents/prompts/ 下的提示词，并把 {{categories}} 等枚举占位符渲染为 catalog 文本"""
    path = PROMPT_DIR / f"{name}.md"
    if not path.exists():
        raise FileNotFoundError(f"提示词文件不存在：{path}")
    text = path.read_text(encoding="utf-8")
    for field in PLACEHOLDERS:
        token = "{{" + field + "}}"
        if token in text:
            text = text.replace(token, catalog.render_placeholder(field))
    return text


def build_info_text(info: dict) -> str:
    """把六字段产品信息拼成给模型的文本；空字段标注'未提供'，不猜测"""
    languages = info.get("languages") or []
    if isinstance(languages, list):
        languages_text = "、".join(languages)
    else:
        languages_text = str(languages)
    fields = [
        ("产品名称", info.get("product", "")),
        ("核心卖点", info.get("selling_points", "")),
        ("产品参数", info.get("params", "")),
        ("产品类目", info.get("category", "")),
        ("目标平台", info.get("platform", "")),
        ("目标站点/市场（国别或地区）", info.get("market", "")),
        ("目标语言", languages_text),
    ]
    lines = []
    for label, value in fields:
        value = (value or "").strip() if isinstance(value, str) else str(value)
        lines.append(f"{label}：{value if value else '未提供'}")
    return "\n".join(lines)


def _strip_code_fence(text: str) -> str:
    """去掉 ``` 包裹（```json ... ``` 或 ``` ... ```）"""
    text = text.strip()
    if not text.startswith("```"):
        return text
    lines = text.split("\n")
    if len(lines) >= 2 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1])
    return "\n".join(lines[1:])
