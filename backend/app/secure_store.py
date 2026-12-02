"""个人 API 密钥加密存储（M15）。

设计要点：
- 使用 Fernet（AEAD）加密密钥后落库；明文密钥只在写入与测试连通时短暂存在于内存。
- 密钥派生：优先 ``SECURITY_APP_KEY``；未配置时按机器信息（主机名 + 用户名 + 固定盐）
  派生，保证同一部署机器可稳定解密，换机后旧密文不可解（安全上可接受，重新录入即可）。
- 本模块只做加解密，不负责校验、权限与落库。
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import os
import socket

from cryptography.fernet import Fernet, InvalidToken

APP_KEY_ENV = "SECURITY_APP_KEY"
_DERIVE_SALT = "sailcompass-personal-model-v1"


def _machine_identity() -> str:
    """机器身份兜底：主机名 + 用户名；任一项不可得就退化为空串。"""
    try:
        host = socket.gethostname()
    except OSError:
        host = ""
    try:
        user = getpass.getuser()
    except (KeyError, OSError):
        user = ""
    return f"{host}::{user}"


def _derive_key_material() -> bytes:
    """取 SECURITY_APP_KEY 或机器身份，加上固定盐后 sha256 派生 32 字节密钥。"""
    raw = (os.getenv(APP_KEY_ENV, "") or "").strip() or _machine_identity()
    digest = hashlib.sha256(f"{_DERIVE_SALT}::{raw}".encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def _fernet() -> Fernet:
    return Fernet(_derive_key_material())


def encrypt_secret(plain: str) -> str:
    """明文字符串 → Fernet token（str）。空串返回空串，表示未配置。"""
    if not plain:
        return ""
    return _fernet().encrypt(plain.encode("utf-8")).decode("ascii")


def decrypt_secret(token: str) -> str | None:
    """Fernet token → 明文字符串；空或无法解密（换机/篡改）返回 None。"""
    if not token:
        return None
    try:
        return _fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None