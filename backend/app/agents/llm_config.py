"""出海罗盘 · 请求级模型配置（header > .env > 演示模式）与连通测试

配置只来自请求头或 .env，不落盘、不写日志、不进入全局变量。
"""
import os
import time

from openai import OpenAI

from ..auth import current_user_id, principal


def _header(request, name: str) -> str:
    """读取请求头并去空白；缺失返回空串"""
    return (request.headers.get(name, "") or "").strip()


def _header_config(request) -> dict:
    """旧逻辑：header 有值优先，缺失字段逐项回落 .env（仅供 legacy / machine 身份）。"""
    base_url = _header(request, "X-LLM-Base-Url")
    api_key = _header(request, "X-LLM-Key")
    text_model = _header(request, "X-LLM-Model")
    vision_model = _header(request, "X-Vision-Model")
    image_model = _header(request, "X-Image-Model")

    text_base = base_url or os.getenv("API_BASE_URL", "")
    text_key = api_key or os.getenv("API_KEY", "")
    from_header = any((base_url, api_key, text_model, vision_model, image_model))

    # 内部回退：header > .env 专用；仅当请求带 header 时才继续回落文本，
    # 保证不带 header 时 vision/image 判定与 .env 原行为完全一致
    vision_base = base_url or os.getenv("VISION_BASE_URL", "")
    vision_key = api_key or os.getenv("VISION_API_KEY", "")
    image_base = base_url or os.getenv("IMAGE_BASE_URL", "")
    image_key = api_key or os.getenv("IMAGE_API_KEY", "")
    if from_header:
        vision_base = vision_base or text_base
        vision_key = vision_key or text_key
        image_base = image_base or text_base
        image_key = image_key or text_key

    return {
        "base_url": text_base,
        "api_key": text_key,
        "text_model": text_model or os.getenv("MODEL", ""),
        "vision_model": vision_model or os.getenv("VISION_MODEL", ""),
        "image_model": image_model or os.getenv("IMAGE_MODEL", ""),
        "vision_base_url": vision_base,
        "vision_api_key": vision_key,
        "image_base_url": image_base,
        "image_api_key": image_key,
        "from_header": from_header,
    }


def _env_config() -> dict:
    """纯服务端 .env 配置（from_header=False）：管理员能力与配置状态的唯一来源。"""
    return {
        "base_url": os.getenv("API_BASE_URL", ""),
        "api_key": os.getenv("API_KEY", ""),
        "text_model": os.getenv("MODEL", ""),
        "vision_model": os.getenv("VISION_MODEL", ""),
        "image_model": os.getenv("IMAGE_MODEL", ""),
        "vision_base_url": os.getenv("VISION_BASE_URL", ""),
        "vision_api_key": os.getenv("VISION_API_KEY", ""),
        "image_base_url": os.getenv("IMAGE_BASE_URL", ""),
        "image_api_key": os.getenv("IMAGE_API_KEY", ""),
        "from_header": False,
    }


def env_config() -> dict:
    """对外暴露纯 .env 配置（供会话能力计算与设置概览使用）。"""
    return _env_config()


def resolve_llm_config(request) -> dict:
    """请求级配置解析。

    账号系统启用时，模型访问只由服务端会话决定：
    - admin：用服务端 .env 配置，忽略浏览器提交的 X-LLM-* 头；
    - user / visitor：同样忽略请求头（其请求会被强制走演示，不会真调供应商）。
    账号系统未启用、或携带有效 X-App-Key 的机器身份：沿用旧 header > .env 行为。
    """
    if principal(request) in ("admin", "user", "visitor"):
        return _env_config()
    return _header_config(request)


def text_ready(cfg: dict) -> bool:
    """文本三件套是否齐全（header 或 .env 任一路径）"""
    return bool(cfg.get("base_url") and cfg.get("api_key") and cfg.get("text_model"))


def vision_ready(cfg: dict) -> bool:
    """识图三件套是否齐全（优先专用 vision 地址/密钥）"""
    return bool(cfg.get("vision_base_url") and cfg.get("vision_api_key") and cfg.get("vision_model"))


def image_ready(cfg: dict) -> bool:
    """生图三件套是否齐全（优先专用 image 地址/密钥）"""
    return bool(cfg.get("image_base_url") and cfg.get("image_api_key") and cfg.get("image_model"))


def test_llm_config(base_url: str, api_key: str, model: str) -> dict:
    """极小请求测试连通：成功返回延迟，失败返回原因；不打印密钥"""
    base_url = (base_url or "").strip()
    api_key = (api_key or "").strip()
    model = (model or "").strip()
    if not base_url or not api_key or not model:
        return {"ok": False, "error": "请填写 base_url、api_key 和 model"}
    started = time.time()
    try:
        client = OpenAI(base_url=base_url, api_key=api_key, timeout=20, max_retries=0)
        client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": "回复 OK"}],
            temperature=0,
        )
    except Exception as e:
        return {"ok": False, "error": (f"{type(e).__name__}: {e}")[:300]}
    return {"ok": True, "latency_ms": int((time.time() - started) * 1000)}

def _empty_config() -> dict:
    """三类能力全空的配置骨架，供个人未配置与访客使用。"""
    return {
        "base_url": "",
        "api_key": "",
        "text_model": "",
        "vision_model": "",
        "image_model": "",
        "vision_base_url": "",
        "vision_api_key": "",
        "image_base_url": "",
        "image_api_key": "",
        "from_header": False,
    }


def _personal_config(user_id: str) -> dict:
    """普通账号：只读本人加密配置并解密，不使用平台 .env 配置。"""
    if not user_id:
        return _empty_config()
    from ..secure_store import decrypt_secret
    from ..storage.repository import get_repository

    cfg = _empty_config()
    for row in get_repository().list_personal_models(user_id):
        kind = row.get("kind")
        base_url = row.get("base_url", "")
        model = row.get("model", "")
        api_key = decrypt_secret(row.get("api_key_enc", "")) or ""
        if kind == "text":
            cfg["base_url"], cfg["api_key"], cfg["text_model"] = base_url, api_key, model
        elif kind == "vision":
            cfg["vision_base_url"] = base_url
            cfg["vision_api_key"] = api_key
            cfg["vision_model"] = model
        elif kind == "image":
            cfg["image_base_url"] = base_url
            cfg["image_api_key"] = api_key
            cfg["image_model"] = model
    return cfg


def _user_capability_config(user_id: str) -> dict:
    """普通账号能力配置：专业版有效模型选择优先，其次本人个人 API 配置。

    专业版选择有效时用平台供应商凭证 + 所选模型；某能力未选择 / 会员到期 / 模型下架
    则回落到该能力原有个人配置。管理员不经过此分支（仍用平台配置）。
    """
    cfg = _personal_config(user_id)
    from ..domain import plan_models as pmodels
    from ..storage.repository import get_repository

    overrides = pmodels.active_selection_models(user_id, get_repository())
    if not overrides:
        return cfg

    env = _env_config()
    merged = dict(cfg)
    if "text" in overrides:
        merged["base_url"] = env.get("base_url", "")
        merged["api_key"] = env.get("api_key", "")
        merged["text_model"] = overrides["text"]
    if "vision" in overrides:
        merged["vision_base_url"] = env.get("vision_base_url", "") or env.get("base_url", "")
        merged["vision_api_key"] = env.get("vision_api_key", "") or env.get("api_key", "")
        merged["vision_model"] = overrides["vision"]
    if "image" in overrides:
        merged["image_base_url"] = env.get("image_base_url", "") or env.get("base_url", "")
        merged["image_api_key"] = env.get("image_api_key", "") or env.get("api_key", "")
        merged["image_model"] = overrides["image"]
    return merged


def resolve_capability_config(request) -> dict:
    """按会话身份解析能力配置（M15 第2轮，M18 增加专业版选择优先）。

    - admin：平台 .env 配置（不受专业版选择影响）；
    - user：专业版有效选择优先，其次本人个人配置（不回落平台，防止越权）；
    - legacy / machine：沿用 header > .env 旧语义；
    - visitor：全空（只能走演示）。
    """
    identity = principal(request)
    if identity == "admin":
        return _env_config()
    if identity == "user":
        return _user_capability_config(current_user_id(request))
    if identity in ("legacy", "machine"):
        return _header_config(request)
    return _empty_config()


def capability_ready(cfg: dict, capability: str) -> bool:
    """指定能力三件套是否齐全。"""
    if capability == "text":
        return text_ready(cfg)
    if capability == "vision":
        return vision_ready(cfg)
    if capability == "image":
        return image_ready(cfg)
    return False