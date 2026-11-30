"""LLM 网关基础：OpenAI 客户端、消息调用、提示词加载与产品信息拼装。"""
import os

from openai import OpenAI

from ..config import APP_DIR
from ..domain import catalog

# 提示词目录：backend/app/agents/prompts/
PROMPT_DIR = APP_DIR / "agents" / "prompts"

# OpenAI 客户端惰性单例：首次调用时才创建，保证 /api/health 不依赖 .env 也能用
_client = None

# 提示词里可用 catalog 渲染的枚举占位符
PLACEHOLDERS = ("categories", "platforms", "markets", "languages")


def _get_client(cfg=None) -> OpenAI:
    """获取 OpenAI 客户端：cfg 有值用临时 client，不写全局；cfg=None 沿用原单例"""
    global _client
    if cfg and cfg.get("base_url") and cfg.get("api_key"):
        return OpenAI(
            base_url=cfg["base_url"],
            api_key=cfg["api_key"],
            timeout=180,
            max_retries=1,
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


def call_llm_messages(messages: list, temperature: float = 0.3, cfg=None) -> str:
    """底层：完整 messages 列表调用大模型；异常原样抛出，由路由层转为错误响应"""
    model = (cfg or {}).get("text_model") or os.getenv("MODEL")
    if not model:
        raise RuntimeError("缺少 MODEL，请检查 .env 文件")
    resp = _get_client(cfg).chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
    )
    text = resp.choices[0].message.content
    if not text or not text.strip():
        raise RuntimeError("模型返回了空内容，请重试")
    return text.strip()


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