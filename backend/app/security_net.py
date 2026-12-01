"""M6a 出网安全：远程图片下载强制 https + 主机白名单 + 大小/超时上限（防 SSRF）。"""
from __future__ import annotations

import os
import socket
import urllib.error
import urllib.request
from typing import Optional
from urllib.parse import urlsplit

ALLOWLIST_ENV = "LLM_IMAGE_HOST_ALLOWLIST"
DEFAULT_MAX_BYTES = 20 * 1024 * 1024
DEFAULT_TIMEOUT = 30
_READ_CHUNK = 64 * 1024
_USER_AGENT = "SailCompass/6.0 (image fetch)"


class UnsafeDownloadError(RuntimeError):
    """下载目标不满足安全策略（非 https / 主机未放行 / 超限 / 网络失败）。"""


def _allowlist(allowlist: Optional[list[str]]) -> set[str]:
    """显式传入优先；否则读 LLM_IMAGE_HOST_ALLOWLIST（逗号分隔）。空集合表示一律拒绝。"""
    if allowlist is not None:
        values = allowlist
    else:
        values = str(os.getenv(ALLOWLIST_ENV, "") or "").split(",")
    return {str(item).strip().lower() for item in values if str(item).strip()}


def safe_download_image(
    url: str,
    allowlist: Optional[list[str]] = None,
    max_bytes: int = DEFAULT_MAX_BYTES,
    timeout: int = DEFAULT_TIMEOUT,
) -> bytes:
    """按安全策略下载远程图片；任何违规都 raise UnsafeDownloadError，绝不静默放行。"""
    parts = urlsplit(str(url or ""))
    if parts.scheme.lower() != "https":
        raise UnsafeDownloadError(f"只允许 https 下载：{parts.scheme or '空 scheme'}")
    host = (parts.hostname or "").lower()
    if not host:
        raise UnsafeDownloadError("URL 缺少主机名")
    allowed = _allowlist(allowlist)
    if host not in allowed:
        raise UnsafeDownloadError(f"主机不在 LLM_IMAGE_HOST_ALLOWLIST：{host}")

    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            declared = resp.headers.get("Content-Length")
            if declared and str(declared).isdigit() and int(declared) > max_bytes:
                raise UnsafeDownloadError(f"图片超过上限 {max_bytes} 字节")
            chunks: list[bytes] = []
            total = 0
            while True:
                chunk = resp.read(_READ_CHUNK)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise UnsafeDownloadError(f"图片超过上限 {max_bytes} 字节")
                chunks.append(chunk)
    except UnsafeDownloadError:
        raise
    except (urllib.error.URLError, socket.timeout, TimeoutError, OSError) as exc:
        raise UnsafeDownloadError(f"图片下载失败：{exc}") from exc
    return b"".join(chunks)