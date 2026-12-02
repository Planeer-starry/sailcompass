"""M8a 出网安全：竞品页面抓取的 https / 内网 / 白名单 / 类型 / 大小 / 重定向策略。

全部用例 monkeypatch 掉 DNS 解析与 opener，绝不访问真实网络。
"""
from __future__ import annotations

import ipaddress
import socket
import urllib.error

import pytest

from app import security_net
from app.security_net import (
    PAGE_ALLOWLIST_ENV,
    PAGE_MAX_BYTES,
    PAGE_REDIRECT_LIMIT,
    PAGE_TIMEOUT,
    UnsafePageError,
    safe_fetch_page,
)

PUBLIC_IP = "93.184.216.34"


class _FakeHeaders(dict):
    """最小响应头：支持 Content-Type / Content-Length 与 charset 读取。"""

    def get_content_charset(self):
        return self.get("charset")


class _FakeResponse:
    """最小 HTTP 响应：按块吐出 body，记录 close 调用。"""

    def __init__(self, body: bytes = b"", content_type: str = "text/html; charset=utf-8", declared=None, charset: str = "utf-8"):
        self._body = body
        self._offset = 0
        self.closed = False
        self.headers = _FakeHeaders({"Content-Type": content_type, "charset": charset})
        if declared is not None:
            self.headers["Content-Length"] = str(declared)

    def read(self, size: int = -1) -> bytes:
        end = len(self._body) if size is None or size < 0 else self._offset + size
        chunk = self._body[self._offset:end]
        self._offset += len(chunk)
        return chunk

    def close(self) -> None:
        self.closed = True


class _FakeOpener:
    """替身 opener：返回预设响应或抛出预设异常，并记录收到的请求。"""

    def __init__(self, response=None, error=None):
        self._response = response
        self._error = error
        self.requests: list = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        if self._error is not None:
            raise self._error
        return self._response


def _offline_resolve(host, port, *args, **kwargs):
    """域名一律解析为公网地址；IP 字面量按原值返回，保留内网拦截语义。"""
    try:
        address = ipaddress.ip_address(host)
        ip, family = str(address), (socket.AF_INET6 if address.version == 6 else socket.AF_INET)
    except ValueError:
        ip, family = PUBLIC_IP, socket.AF_INET
    return [(family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip, port))]


@pytest.fixture(autouse=True)
def _offline_dns(monkeypatch):
    """默认把域名解析为公网 IPv4，并清空白名单环境变量，保证用例不触网。"""
    monkeypatch.delenv(PAGE_ALLOWLIST_ENV, raising=False)
    monkeypatch.setattr(security_net.socket, "getaddrinfo", _offline_resolve)


def _install_opener(monkeypatch, response=None, error=None) -> _FakeOpener:
    opener = _FakeOpener(response=response, error=error)
    monkeypatch.setattr(security_net.urllib.request, "build_opener", lambda *args, **kwargs: opener)
    return opener


# ---------- 常量与 HTTPS / 主机策略 ----------

def test_page_policy_constants():
    assert PAGE_MAX_BYTES == 5 * 1024 * 1024
    assert PAGE_TIMEOUT == 10
    assert PAGE_REDIRECT_LIMIT == 3
    assert PAGE_ALLOWLIST_ENV == "COMPETITOR_HOST_ALLOWLIST"


def test_rejects_non_https_scheme_without_touching_network(monkeypatch):
    opener = _install_opener(monkeypatch, response=_FakeResponse(b"<html></html>"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("http://example.com/p/1")

    assert str(info.value) == "只允许 https 链接"
    assert opener.requests == []


def test_rejects_missing_host():
    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https:///p/1")

    assert str(info.value) == "URL 缺少主机名"


def test_rejects_localhost_hostname():
    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://localhost/p")

    assert "禁止访问本地主机" in str(info.value)


@pytest.mark.parametrize("host", ["shop.internal", "cart.local", "svc.localhost"])
def test_rejects_blocked_host_suffixes(host):
    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page(f"https://{host}/p")

    assert "禁止访问本地主机" in str(info.value)


@pytest.mark.parametrize(
    "url",
    [
        "https://127.0.0.1/admin",
        "https://192.168.1.10/p",
        "https://169.254.169.254/latest/meta-data",
        "https://[::1]/p",
    ],
)
def test_rejects_private_and_loopback_ip_literals(url):
    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page(url)

    assert "禁止访问内网地址" in str(info.value)


def test_rejects_host_that_cannot_be_resolved(monkeypatch):
    def _fail(*args, **kwargs):
        raise socket.gaierror("dns down")

    monkeypatch.setattr(security_net.socket, "getaddrinfo", _fail)

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://shop.example.com/p")

    assert "主机无法解析" in str(info.value)


def test_rejects_host_outside_explicit_allowlist():
    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p", allowlist=["shop.example.com"])

    assert str(info.value) == f"主机不在 {PAGE_ALLOWLIST_ENV}：example.com"


def test_allowlist_env_restricts_hosts(monkeypatch):
    monkeypatch.setenv(PAGE_ALLOWLIST_ENV, " shop.example.com , other.example.com ")
    _install_opener(monkeypatch, response=_FakeResponse(b"<html>ok</html>"))

    with pytest.raises(UnsafePageError):
        safe_fetch_page("https://example.com/p")

    final_url, html = safe_fetch_page("https://shop.example.com/p")
    assert final_url == "https://shop.example.com/p"
    assert html == "<html>ok</html>"


# ---------- 正常抓取与响应校验 ----------

def test_fetch_returns_final_url_and_decoded_html(monkeypatch):
    response = _FakeResponse("<html>保温杯 500ml</html>".encode("utf-8"))
    opener = _install_opener(monkeypatch, response=response)

    final_url, html = safe_fetch_page("https://example.com/p/1")

    assert final_url == "https://example.com/p/1"
    assert html == "<html>保温杯 500ml</html>"
    assert response.closed is True
    assert len(opener.requests) == 1
    assert any("competitor fetch" in str(value) for value in dict(opener.requests[0].headers).values())


@pytest.mark.parametrize("content_type", ["application/json", "image/png", ""])
def test_rejects_unsupported_content_type(monkeypatch, content_type):
    _install_opener(monkeypatch, response=_FakeResponse(b"{}", content_type=content_type))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert "页面类型不支持" in str(info.value)


def test_rejects_declared_content_length_over_limit(monkeypatch):
    _install_opener(monkeypatch, response=_FakeResponse(b"<html></html>", declared=PAGE_MAX_BYTES + 1))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert str(info.value) == f"页面超过上限 {PAGE_MAX_BYTES} 字节"


def test_rejects_streamed_body_over_limit(monkeypatch):
    _install_opener(monkeypatch, response=_FakeResponse(b"x" * 64))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p", max_bytes=10)

    assert str(info.value) == "页面超过上限 10 字节"


def test_wraps_network_error(monkeypatch):
    _install_opener(monkeypatch, error=urllib.error.URLError("connection refused"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert "页面抓取失败" in str(info.value)


def test_http_error_status_is_rejected(monkeypatch):
    error = urllib.error.HTTPError(
        "https://example.com/p", 404, "Not Found", _FakeHeaders(), None
    )
    _install_opener(monkeypatch, error=error)

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert str(info.value) == "页面返回异常状态 404"


# ---------- 重定向逐跳校验 ----------

def test_follows_redirect_to_public_host(monkeypatch):
    calls: list[str] = []

    def _fake_fetch(url, max_bytes, timeout):
        calls.append(url)
        if len(calls) == 1:
            return "redirect", "https://cdn.example.com/final"
        return "content", "<html>final</html>"

    monkeypatch.setattr(security_net, "_fetch_page_once", _fake_fetch)

    final_url, html = safe_fetch_page("https://example.com/p")

    assert calls == ["https://example.com/p", "https://cdn.example.com/final"]
    assert (final_url, html) == ("https://cdn.example.com/final", "<html>final</html>")


def test_redirect_to_internal_target_is_rejected(monkeypatch):
    def _fake_fetch(url, max_bytes, timeout):
        return "redirect", "https://127.0.0.1/admin"

    monkeypatch.setattr(security_net, "_fetch_page_once", _fake_fetch)

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert "禁止访问内网地址" in str(info.value)


def test_redirect_to_plain_http_target_is_rejected(monkeypatch):
    def _fake_fetch(url, max_bytes, timeout):
        return "redirect", "http://example.com/p"

    monkeypatch.setattr(security_net, "_fetch_page_once", _fake_fetch)

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert str(info.value) == "只允许 https 链接"


def test_redirect_limit_is_enforced(monkeypatch):
    calls: list[str] = []

    def _fake_fetch(url, max_bytes, timeout):
        calls.append(url)
        return "redirect", "https://example.com/next"

    monkeypatch.setattr(security_net, "_fetch_page_once", _fake_fetch)

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert str(info.value) == f"重定向超过 {PAGE_REDIRECT_LIMIT} 次"
    assert len(calls) == PAGE_REDIRECT_LIMIT + 1

def test_rejects_invalid_port():
    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com:abc/p")

    assert str(info.value) == "URL 端口不合法"

# ---------- M13：allow_http 与错误分类 ----------

def test_allow_http_accepts_plain_http_target(monkeypatch):
    response = _FakeResponse("http 商品页".encode("utf-8"))
    _install_opener(monkeypatch, response=response)

    final_url, html = safe_fetch_page("http://example.com/p/1", allow_http=True)

    assert final_url == "http://example.com/p/1"
    assert html == "http 商品页"


def test_allow_http_follows_http_redirect(monkeypatch):
    calls: list[str] = []

    def _fake_fetch(url, max_bytes, timeout):
        calls.append(url)
        if len(calls) == 1:
            return "redirect", "http://cdn.example.com/final"
        return "content", "<html>final</html>"

    monkeypatch.setattr(security_net, "_fetch_page_once", _fake_fetch)

    final_url, html = safe_fetch_page("https://example.com/p", allow_http=True)

    assert calls == ["https://example.com/p", "http://cdn.example.com/final"]
    assert (final_url, html) == ("http://cdn.example.com/final", "<html>final</html>")


def test_allow_http_still_blocks_internal_ip(monkeypatch):
    _install_opener(monkeypatch, response=_FakeResponse(b"<html></html>"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("http://127.0.0.1/admin", allow_http=True)

    assert info.value.kind == "unsafe_target"
    assert "禁止访问内网地址" in str(info.value)


def test_allow_http_rejects_non_http_scheme(monkeypatch):
    _install_opener(monkeypatch, response=_FakeResponse(b"<html></html>"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("ftp://example.com/p", allow_http=True)

    assert str(info.value) == "只允许 http 或 https 链接"
    assert info.value.kind == "unsafe_target"


def test_http_error_exposes_status_and_kind(monkeypatch):
    error = urllib.error.HTTPError("https://example.com/p", 404, "Not Found", _FakeHeaders(), None)
    _install_opener(monkeypatch, error=error)

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert info.value.status == 404
    assert info.value.kind == "http"


def test_timeout_error_is_classified(monkeypatch):
    _install_opener(monkeypatch, error=TimeoutError("slow upstream"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert info.value.kind == "timeout"


def test_network_error_is_classified(monkeypatch):
    _install_opener(monkeypatch, error=urllib.error.URLError("connection refused"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert info.value.kind == "network"


def test_unsupported_content_type_marks_policy(monkeypatch):
    _install_opener(monkeypatch, response=_FakeResponse(b"{}", content_type="application/json"))

    with pytest.raises(UnsafePageError) as info:
        safe_fetch_page("https://example.com/p")

    assert info.value.kind == "policy"