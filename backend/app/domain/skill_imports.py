"""专业版 Skill 导入的校验与解析（M18）。纯函数，不落库、无 IO。

- 扩展名 .md、大小 1–131072 字节、UTF-8、非空文本；
- YAML 元数据用 yaml.safe_load 安全解析，取 name / description；
- 内容 sha256 用于同账号去重。
"""
from __future__ import annotations

import hashlib
import re

import yaml

MAX_BYTES = 131072
MAX_NAME_LEN = 120
MAX_DESCRIPTION_LEN = 2000

_FRONTMATTER_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.DOTALL)


class SkillImportValidationError(ValueError):
    """校验失败：携带建议 HTTP 状态码与可选字段。"""

    def __init__(self, message: str, status: int = 422, field: str | None = None):
        super().__init__(message)
        self.status = status
        self.field = field


def safe_basename(filename: str) -> str:
    """仅取文件名的最后一段用于展示，去掉任何路径前缀。"""
    name = (filename or "").strip()
    name = name.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    return name


def check_filename(filename: str) -> str:
    """扩展名必须是 .md；返回用于展示的 basename。"""
    name = safe_basename(filename)
    if not name or not name.lower().endswith(".md"):
        raise SkillImportValidationError("仅支持 .md 文件", 422, "file")
    return name


def check_size(size: int) -> None:
    """大小超过上限返回 413；为空返回 422。"""
    if size > MAX_BYTES:
        raise SkillImportValidationError("文件超出导入大小限制", 413, "file")
    if size <= 0:
        raise SkillImportValidationError("文件内容为空", 422, "file")


def decode_text(data: bytes) -> str:
    """按 UTF-8 严格解码；失败 422，空文本 422。"""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SkillImportValidationError("文件必须是 UTF-8 编码", 422, "file") from exc
    if not text.strip():
        raise SkillImportValidationError("文件内容为空", 422, "file")
    return text


def parse_metadata(text: str) -> tuple[str, str]:
    """解析 Markdown 开头的 YAML frontmatter，返回 (name, description)。"""
    body = text.lstrip("\ufeff")
    match = _FRONTMATTER_RE.match(body)
    if match is None:
        raise SkillImportValidationError("缺少 YAML 元数据（需包含 name 与 description）", 422, "metadata")
    try:
        meta = yaml.safe_load(match.group(1))
    except yaml.YAMLError as exc:
        raise SkillImportValidationError("YAML 元数据无法解析", 422, "metadata") from exc
    if not isinstance(meta, dict):
        raise SkillImportValidationError("YAML 元数据格式无效", 422, "metadata")

    name = meta.get("name")
    description = meta.get("description")
    if not isinstance(name, str) or not name.strip():
        raise SkillImportValidationError("元数据缺少有效的 name", 422, "metadata")
    if not isinstance(description, str) or not description.strip():
        raise SkillImportValidationError("元数据缺少有效的 description", 422, "metadata")
    name = name.strip()
    description = description.strip()
    if len(name) > MAX_NAME_LEN:
        raise SkillImportValidationError(f"name 不能超过 {MAX_NAME_LEN} 字符", 422, "metadata")
    if len(description) > MAX_DESCRIPTION_LEN:
        raise SkillImportValidationError(f"description 不能超过 {MAX_DESCRIPTION_LEN} 字符", 422, "metadata")
    return name, description


def digest_of(data: bytes) -> str:
    """内容摘要（sha256 十六进制），用于同账号去重。"""
    return hashlib.sha256(data).hexdigest()


def public_item(row: dict) -> dict:
    """投影为对外展示字段：id / name / description / original_filename。"""
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "original_filename": row["original_filename"],
    }