"""出网安全：远程图片下载与竞品页面抓取强制 https + 主机校验 + 大小/超时上限（防 SSRF）。"""
from __future__ import annotations

import http.client
import ipaddress
import os
import socket
import urllib.error
import urllib.request
from typing import Optional
from urllib.parse import urljoin, urlsplit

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


# ---- 竞品页面抓取：https + 内网拦截 + 主机白名单 + 重定向逐跳校验 ----

PAGE_MAX_BYTES = 5 * 1024 * 1024
PAGE_TIMEOUT = 10
PAGE_REDIRECT_LIMIT = 3
PAGE_ALLOWLIST_ENV = "COMPETITOR_HOST_ALLOWLIST"

_PAGE_READ_CHUNK = 64 * 1024
_PAGE_USER_AGENT = "SailCompass/6.0 (competitor fetch)"
_PAGE_CONTENT_TYPES = ("text/html", "application/xhtml+xml", "text/plain")
_REDIRECT_CODES = (301, 302, 303, 307, 308)
_LOCAL_HOSTS = ("localhost",)
_BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localhost")
_NETWORK_ERRORS = (
    urllib.error.URLError,
    socket.timeout,
    TimeoutError,
    OSError,
    http.client.HTTPException,
)


class UnsafePageError(RuntimeError):
    """页面目标或抓取过程不满足安全策略。"""


def _page_allowlist(allowlist: Optional[list[str]]) -> set[str]:
    """显式传入优先；否则读 COMPETITOR_HOST_ALLOWLIST（逗号分隔）。空集合表示不限制主机。"""
    if allowlist is not None:
        values = allowlist
    else:
        values = str(os.getenv(PAGE_ALLOWLIST_ENV, "") or "").split(",")
    return {str(item).strip().lower() for item in values if str(item).strip()}


def _resolve_host_ips(host: str, port: int) -> list:
    """解析主机全部地址；解析失败视为不安全，避免放过无法判定的目标。"""
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError, OSError) as exc:
        raise UnsafePageError(f"主机无法解析：{host}") from exc
    addresses = []
    for info in infos:
        try:
            addresses.append(ipaddress.ip_address(info[4][0]))
        except ValueError as exc:
            raise UnsafePageError(f"主机解析结果不可用：{host}") from exc
    if not addresses:
        raise UnsafePageError(f"主机无法解析：{host}")
    return addresses


def _validate_page_target(url: str, allowed: set[str]) -> str:
    """校验单跳目标（含重定向后的每跳），返回小写主机名。"""
    parts = urlsplit(str(url or ""))
    if parts.scheme.lower() != "https":
        raise UnsafePageError("只允许 https 链接")
    host = (parts.hostname or "").lower()
    if not host:
        raise UnsafePageError("URL 缺少主机名")
    if host in _LOCAL_HOSTS or host.endswith(_BLOCKED_HOST_SUFFIXES):
        raise UnsafePageError(f"禁止访问本地主机：{host}")
    try:
        port = parts.port or 443
    except ValueError as exc:
        raise UnsafePageError("URL 端口不合法") from exc
    for ip in _resolve_host_ips(host, port):
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_unspecified:
            raise UnsafePageError(f"禁止访问内网地址：{host}")
    if allowed and host not in allowed:
        raise UnsafePageError(f"主机不在 {PAGE_ALLOWLIST_ENV}：{host}")
    return host


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """不自动跟随重定向，交由 safe_fetch_page 逐跳重新校验。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _decode_page(data: bytes, charset: Optional[str]) -> str:
    for encoding in (charset, "utf-8"):
        if not encoding:
            continue
        try:
            return data.decode(encoding, errors="replace")
        except (LookupError, TypeError):
            continue
    return data.decode("utf-8", errors="replace")


def _fetch_page_once(url: str, max_bytes: int, timeout: int) -> tuple[str, str]:
    """抓取单跳；返回 ("redirect", location) 或 ("content", html_text)。"""
    opener = urllib.request.build_opener(_NoRedirectHandler())
    request = urllib.request.Request(url, headers={"User-Agent": _PAGE_USER_AGENT})
    try:
        resp = opener.open(request, timeout=timeout)
    except urllib.error.HTTPError as exc:
        location = exc.headers.get("Location") if exc.headers else None
        exc.close()
        if exc.code in _REDIRECT_CODES and location:
            return "redirect", location
        raise UnsafePageError(f"页面返回异常状态 {exc.code}") from exc
    except _NETWORK_ERRORS as exc:
        raise UnsafePageError(f"页面抓取失败：{exc}") from exc

    try:
        content_type = str(resp.headers.get("Content-Type") or "").lower()
        if not any(token in content_type for token in _PAGE_CONTENT_TYPES):
            raise UnsafePageError(f"页面类型不支持：{content_type or '未知'}")
        declared = resp.headers.get("Content-Length")
        if declared and str(declared).isdigit() and int(declared) > max_bytes:
            raise UnsafePageError(f"页面超过上限 {max_bytes} 字节")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = resp.read(_PAGE_READ_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise UnsafePageError(f"页面超过上限 {max_bytes} 字节")
            chunks.append(chunk)
        charset = resp.headers.get_content_charset()
    except UnsafePageError:
        raise
    except _NETWORK_ERRORS as exc:
        raise UnsafePageError(f"页面读取失败：{exc}") from exc
    finally:
        resp.close()
    return "content", _decode_page(b"".join(chunks), charset)


def safe_fetch_page(
    url: str,
    allowlist: Optional[list[str]] = None,
    max_bytes: int = PAGE_MAX_BYTES,
    timeout: int = PAGE_TIMEOUT,
) -> tuple[str, str]:
    """抓取竞品页面，返回 (最终 URL, HTML 文本)；任何不合规或失败都 raise UnsafePageError。"""
    allowed = _page_allowlist(allowlist)
    current = str(url or "")
    for _ in range(PAGE_REDIRECT_LIMIT + 1):
        _validate_page_target(current, allowed)
        kind, payload = _fetch_page_once(current, max_bytes, timeout)
        if kind != "redirect":
            return current, payload
        current = urljoin(current, payload)
    raise UnsafePageError(f"重定向超过 {PAGE_REDIRECT_LIMIT} 次")