"""拍照录入领域层：OCR 文本校验与商品资料表归一化；纯业务、无 IO。"""
from __future__ import annotations

from . import catalog

MAX_OCR_CHARS = 12000
MAX_TABLE_PRODUCTS = 20
MAX_TABLE_LANGUAGES = 3
ALLOWED_TABLE_FIELDS = (
    "product",
    "selling_points",
    "params",
    "category",
    "platform",
    "market",
    "languages",
)

# catalog 标准集合：模块加载时构建，供归一化校验使用
_CATALOG_VALUES = {
    "category": {item.code for item in catalog.CATEGORIES},
    "platform": {item.code for item in catalog.PLATFORMS},
    "market": {item.code for item in catalog.MARKETS},
}
_LANGUAGE_VALUES = {item.code for item in catalog.LANGUAGES}


class PhotoIntakeError(Exception):
    """拍照录入业务异常：统一承载错误码、中文文案与 HTTP 状态码。"""

    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _clean_warnings(value) -> list:
    """只保留非空字符串提醒，去除首尾空白。"""
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def normalize_ocr_result(raw: dict) -> dict:
    """校验并归一化 OCR 结果：空文本 / 超长分别抛业务异常。"""
    raw = raw or {}
    text = str(raw.get("text", "")).strip()
    if not text:
        raise PhotoIntakeError(
            "DOCUMENT_TEXT_UNAVAILABLE",
            "没有识别到可读文字，请拍清整页，减少反光和阴影",
            422,
        )
    if len(text) > MAX_OCR_CHARS:
        raise PhotoIntakeError(
            "DOCUMENT_TOO_LONG",
            "单页文字超过 12000 字，请分开拍摄",
            422,
        )
    return {"text": text, "warnings": _clean_warnings(raw.get("warnings")), "demo": False}


def normalize_table_result(raw: dict) -> dict:
    """归一化商品资料表：字段白名单 / catalog 校验 / languages 去重 / 20 项上限。"""
    raw = raw or {}
    products_raw = raw.get("products")
    if not isinstance(products_raw, list):
        products_raw = []
    products = []
    for index, item in enumerate(products_raw):
        normalized = _normalize_product(item, index)
        if normalized is not None:
            products.append(normalized)
    if not products:
        raise PhotoIntakeError(
            "PRODUCT_TABLE_UNAVAILABLE",
            "没有识别到可用的商品资料表，请拍清整页，减少反光和阴影",
            422,
        )
    warnings = _clean_warnings(raw.get("warnings"))
    if len(products) > MAX_TABLE_PRODUCTS:
        products = products[:MAX_TABLE_PRODUCTS]
        warnings.append("识别到超过 20 项商品，请分次拍摄以完整填入")
    return {"products": products, "warnings": warnings, "demo": False}


def _normalize_product(item, index: int):
    """归一化单个商品项；无可保留字段时返回 None（该项被丢弃）。"""
    if not isinstance(item, dict):
        return None
    fields_raw = item.get("fields")
    if not isinstance(fields_raw, dict):
        fields_raw = {}
    fields: dict = {}
    for key in ALLOWED_TABLE_FIELDS:
        if key not in fields_raw:
            continue
        value = fields_raw[key]
        if key == "languages":
            languages = _normalize_languages(value)
            if languages:
                fields["languages"] = languages
            continue
        text = _as_text(value)
        if not text:
            continue
        if key in _CATALOG_VALUES and text not in _CATALOG_VALUES[key]:
            continue
        fields[key] = text
    if not fields:
        return None
    label = str(item.get("label", "")).strip() or f"第 {index + 1} 行"
    result = {
        "label": label,
        "fields": fields,
        "uncertain": _normalize_uncertain(item.get("uncertain")),
    }
    evidence = _normalize_evidence(item.get("evidence"))
    if evidence:
        result["evidence"] = evidence
    return result


def _as_text(value) -> str:
    """把标量值转成去空白字符串；非字符串/数字一律视为空。"""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value).strip()
    return ""


def _normalize_languages(value) -> list:
    """仅保留 catalog 语言，去重且最多 3 个；空则返回空列表。"""
    if isinstance(value, str):
        candidates = [value]
    elif isinstance(value, list):
        candidates = value
    else:
        return []
    languages: list = []
    seen: set = set()
    for candidate in candidates:
        code = str(candidate).strip()
        if not code or code in seen or code not in _LANGUAGE_VALUES:
            continue
        seen.add(code)
        languages.append(code)
        if len(languages) >= MAX_TABLE_LANGUAGES:
            break
    return languages


def _normalize_uncertain(value) -> list:
    """过滤为白名单字段并去重，保持出现顺序。"""
    if not isinstance(value, list):
        return []
    result: list = []
    for key in value:
        name = str(key).strip()
        if name in ALLOWED_TABLE_FIELDS and name not in result:
            result.append(name)
    return result


def _normalize_evidence(value) -> dict:
    """仅保留白名单字段且值为非空字符串的 evidence。"""
    if not isinstance(value, dict):
        return {}
    result: dict = {}
    for key in ALLOWED_TABLE_FIELDS:
        if key not in value:
            continue
        cell = value[key]
        if isinstance(cell, str) and cell.strip():
            result[key] = cell.strip()
    return result