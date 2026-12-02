"""个人 API 配置领域层（M15）：字段校验、摘要组装与只写密钥语义。

只做纯校验与展示组装，不落库、不解密；密钥加解密与存储分别由 secure_store 与仓储负责。
"""
from __future__ import annotations

from urllib.parse import urlsplit

KINDS: tuple[str, ...] = ("text", "vision", "image")
MAX_URL_LEN = 2048
MAX_MODEL_LEN = 160
MAX_KEY_LEN = 2048


class PersonalModelValidationError(ValueError):
    """字段校验失败，details 为字段路径 -> 中文原因。"""

    def __init__(self, details: dict[str, str]):
        self.details = details
        super().__init__("个人模型配置字段不合法")


def normalize_kind(kind: str) -> str:
    """kind 只允许 text/vision/image。"""
    value = (kind or "").strip()
    if value not in KINDS:
        raise PersonalModelValidationError({"kind": "kind 必须是 text/vision/image"})
    return value


def validate_base_url(value: str) -> str:
    """HTTPS、≤2048、禁止用户信息/查询参数/片段。"""
    text = (value or "").strip()
    details: dict[str, str] = {}
    if not text:
        raise PersonalModelValidationError({"base_url": "base_url 不能为空"})
    if len(text) > MAX_URL_LEN:
        raise PersonalModelValidationError({"base_url": f"base_url 不能超过 {MAX_URL_LEN} 字符"})
    parts = urlsplit(text)
    if parts.scheme.lower() != "https":
        details["base_url"] = "base_url 必须使用 https"
    if not parts.hostname:
        details["base_url"] = "base_url 缺少主机名"
    if parts.username or parts.password:
        details["base_url"] = "base_url 不能包含用户信息"
    if parts.query:
        details["base_url"] = "base_url 不能包含查询参数"
    if parts.fragment:
        details["base_url"] = "base_url 不能包含片段"
    if details:
        raise PersonalModelValidationError(details)
    return text


def validate_model(value: str) -> str:
    """模型名去空白后 1–160 字符。"""
    text = (value or "").strip()
    if not (1 <= len(text) <= MAX_MODEL_LEN):
        raise PersonalModelValidationError({"model": f"model 去空白后需为 1-{MAX_MODEL_LEN} 字符"})
    return text


def validate_api_key(value: str | None) -> str | None:
    """密钥可选：None 或空串表示未提供；非空时 ≤2048 字符。"""
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) > MAX_KEY_LEN:
        raise PersonalModelValidationError({"api_key": f"api_key 不能超过 {MAX_KEY_LEN} 字符"})
    return text


def build_summary(rows: list[dict]) -> dict:
    """按三类能力组装摘要；密钥永不出现在结果中，configured 只反映是否存在可用密钥。"""
    by_kind = {row.get("kind"): row for row in rows}
    providers: dict[str, dict] = {}
    ai: dict[str, bool] = {}
    for kind in KINDS:
        row = by_kind.get(kind)
        base_url = (row or {}).get("base_url", "") if row else ""
        model = (row or {}).get("model", "") if row else ""
        configured = bool(row and base_url and model and (row or {}).get("api_key_enc"))
        providers[kind] = {"base_url": base_url, "model": model, "configured": configured}
        ai[kind] = configured
    return {"providers": providers, "ai": ai}