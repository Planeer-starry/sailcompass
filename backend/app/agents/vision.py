"""识图 Agent：调用 vision 模型识别产品图并归一化结构化结果。"""
import base64
import json
import os
from typing import Optional

from openai import OpenAI

from .client import _strip_code_fence, load_prompt
from .personal_transport import personal_http_options

# vision 客户端惰性单例：与文本客户端分开（BASE_URL / KEY / MODEL 三项独立配置）
_vision_client = None


def vision_configured() -> bool:
    """识图是否可用：VISION_* 三项任一缺失即视为未配置"""
    return bool(os.getenv("VISION_BASE_URL") and os.getenv("VISION_API_KEY") and os.getenv("VISION_MODEL"))


def _get_vision_client(cfg=None) -> OpenAI:
    """获取 vision 客户端：cfg 有专用地址/密钥时用临时 client；否则沿用原单例"""
    global _vision_client
    if cfg and cfg.get("vision_base_url") and cfg.get("vision_api_key"):
        return OpenAI(
            base_url=cfg["vision_base_url"],
            api_key=cfg["vision_api_key"],
            timeout=180,
            max_retries=1,
            **personal_http_options(cfg, "vision"),
        )
    if _vision_client is None:
        if not vision_configured():
            raise RuntimeError("识图未配置")
        _vision_client = OpenAI(
            base_url=os.getenv("VISION_BASE_URL"),
            api_key=os.getenv("VISION_API_KEY"),
            timeout=180,
            max_retries=1,
        )
    return _vision_client


def _build_image_messages(image_b64: str, mime: str) -> list:
    """OpenAI 兼容 vision 格式：content 数组 = 文本指令 + data URL 图片"""
    data_url = f"data:{mime};base64,{image_b64}"
    return [
        {"role": "system", "content": load_prompt("image")},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "请识别这张产品图，只返回 JSON。"},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        },
    ]


def _extract_braces(text: str) -> str:
    """截取首个 { 到最后一个 } 之间的内容（应对模型输出前后带说明文字）"""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return ""
    return text[start:end + 1]


def _normalize_image_result(data: dict) -> dict:
    """识图结果规整：保证五个键齐全、类型正确；字段为空即视为推测，不编数据"""
    if data.get("error"):
        return {"error": str(data["error"]).strip()}
    points = data.get("selling_points")
    if not isinstance(points, list):
        points = [str(p).strip() for p in points] if points else []
    params = data.get("params") if isinstance(data.get("params"), dict) else {}
    uncertain = data.get("uncertain")
    if not isinstance(uncertain, list):
        uncertain = [str(u).strip() for u in uncertain] if uncertain else []
    image_type = str(data.get("image_type", "")).strip()
    if image_type not in ("product", "selling_points", "params", "translation"):
        image_type = "product"
    return {
        "image_type": image_type,
        "product": str(data.get("product", "")).strip(),
        "category": str(data.get("category", "")).strip(),
        "selling_points": [str(p).strip() for p in points if str(p).strip()],
        "params": {str(k).strip(): str(v).strip() for k, v in params.items()},
        "source_text": str(data.get("source_text", "")).strip(),
        "uncertain": [str(u).strip() for u in uncertain if str(u).strip()],
    }


def analyze_product_image(image_bytes: bytes, mime: str, cfg=None) -> dict:
    """识图主入口：调 vision 模型识别产品图；解析失败返回 {"error": ...}，不抛 500"""
    if cfg:
        ready = bool(cfg.get("vision_base_url") and cfg.get("vision_api_key") and cfg.get("vision_model"))
    else:
        ready = vision_configured()
    if not ready:
        # 路由层会转成 400 + 中文提示；此处抛出保证函数单独被调用时也有明确信号
        raise RuntimeError("识图未配置")
    image_b64 = base64.b64encode(image_bytes).decode("ascii")
    messages = _build_image_messages(image_b64, mime)
    model = (cfg or {}).get("vision_model") or os.getenv("VISION_MODEL")
    resp = _get_vision_client(cfg).chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.1,
    )
    raw = resp.choices[0].message.content
    if not raw or not raw.strip():
        return {"error": "识图模型返回空内容，请重试"}
    data = _parse_image_json(raw)
    if data is None:
        return {"error": "识图结果解析失败，请重试"}
    return _normalize_image_result(data)


def _parse_image_json(raw: str) -> Optional[dict]:
    """JSON 四级容错：直解析 → 去``` → 截取{}；全失败返回 None"""
    candidates = [raw.strip(), _strip_code_fence(raw), _extract_braces(raw)]
    for text in candidates:
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    return None

def _build_prompt_messages(image_b64: str, mime: str, prompt_name: str, instruction: str) -> list:
    """按指定提示词构建 vision 消息，复用 data URL 图片格式。"""
    data_url = f"data:{mime};base64,{image_b64}"
    return [
        {"role": "system", "content": load_prompt(prompt_name)},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": instruction},
                {"type": "image_url", "image_url": {"url": data_url}},
            ],
        },
    ]


def _vision_ready(cfg=None) -> bool:
    """识图三件套是否齐全：cfg 优先，否则回退环境变量。"""
    if cfg:
        return bool(cfg.get("vision_base_url") and cfg.get("vision_api_key") and cfg.get("vision_model"))
    return vision_configured()


def _clean_string_list(value) -> list:
    """把结果中的提示列表转为非空字符串列表。"""
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _call_vision_json(image_bytes: bytes, mime: str, prompt_name: str, instruction: str, cfg=None) -> Optional[dict]:
    """调用 vision 模型并解析 JSON；空内容或解析失败返回 None。"""
    image_b64 = base64.b64encode(image_bytes).decode("ascii")
    messages = _build_prompt_messages(image_b64, mime, prompt_name, instruction)
    model = (cfg or {}).get("vision_model") or os.getenv("VISION_MODEL")
    resp = _get_vision_client(cfg).chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.1,
    )
    raw = resp.choices[0].message.content
    if not raw or not raw.strip():
        return None
    return _parse_image_json(raw)


def transcribe_import(image_bytes: bytes, cfg=None) -> dict | None:
    return _call_vision_json(image_bytes, "image/jpeg", "file_import_ocr", "转录附件的文字和原生表格，只返回 JSON。", cfg)


def recognize_document_text(image_bytes: bytes, mime: str, cfg=None) -> dict:
    """文档 OCR 入口：成功返回 {"text","warnings"}，失败返回 {"error"}。"""
    if not _vision_ready(cfg):
        raise RuntimeError("识图未配置")
    data = _call_vision_json(
        image_bytes, mime, "translate_ocr", "请识别这张图片中的文档文字，只返回 JSON。", cfg
    )
    if data is None:
        return {"error": "识图模型返回空内容或解析失败，请重试"}
    if data.get("error"):
        return {"error": str(data["error"]).strip()}
    return {
        "text": str(data.get("text", "")),
        "warnings": _clean_string_list(data.get("warnings")),
    }


def analyze_product_table(image_bytes: bytes, mime: str, cfg=None) -> dict:
    """商品资料表入口：成功返回 {"products","warnings"}，失败返回 {"error"}。"""
    if not _vision_ready(cfg):
        raise RuntimeError("识图未配置")
    data = _call_vision_json(
        image_bytes, mime, "product_table", "请识别这张图片中的商品资料表，只返回 JSON。", cfg
    )
    if data is None:
        return {"error": "识图模型返回空内容或解析失败，请重试"}
    if data.get("error"):
        return {"error": str(data["error"]).strip()}
    products = data.get("products") if isinstance(data.get("products"), list) else []
    return {
        "products": products,
        "warnings": _clean_string_list(data.get("warnings")),
    }

def recognize_certificate(image_bytes: bytes, mime: str, cfg=None) -> dict:
    """证书证面识别入口：成功返回 {fields, uncertain, warnings}，失败返回 {"error"}。"""
    if not _vision_ready(cfg):
        raise RuntimeError("识图未配置")
    data = _call_vision_json(
        image_bytes, mime, "certificate_recognize", "请识别证书证面字段，只返回 JSON。", cfg
    )
    if data is None:
        return {"error": "识图模型返回空内容或解析失败，请重试"}
    if data.get("error"):
        return {"error": str(data["error"]).strip()}
    return {
        "fields": data.get("fields") if isinstance(data.get("fields"), dict) else {},
        "uncertain": data.get("uncertain"),
        "warnings": data.get("warnings"),
    }
