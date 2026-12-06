"""Connect personal model requests to a verified public HTTPS destination."""
from urllib.parse import urlsplit

import anyio
import httpx

from ..security_net import _resolve_host_ips


def _pin_public_address(request: httpx.Request) -> None:
    url = request.url
    parts = urlsplit(str(url))
    if url.scheme != "https" or not url.host or parts.username is not None or parts.password is not None:
        raise ValueError("个人 API 只支持公网 HTTPS 地址")
    addresses = _resolve_host_ips(url.raw_host.decode("ascii"), url.port or 443)
    if any(not address.is_global or address.is_multicast for address in addresses):
        raise ValueError("个人 API 只支持公网 HTTPS 地址")
    # Keep the original hostname for Host and TLS verification; connect to the checked address.
    request.extensions["sni_hostname"] = url.raw_host.decode("ascii")
    address = next((ip for ip in addresses if ip.version == 4), addresses[0])
    request.url = url.copy_with(host=str(address))


async def _pin_async(request: httpx.Request) -> None:
    await anyio.to_thread.run_sync(_pin_public_address, request, abandon_on_cancel=True)


def personal_http_options(cfg: dict | None, kind: str, *, asynchronous: bool = False) -> dict:
    if kind not in (cfg or {}).get("personal_kinds", ()):
        return {}
    if asynchronous:
        client = httpx.AsyncClient(follow_redirects=False, trust_env=False, event_hooks={"request": [_pin_async]})
    else:
        client = httpx.Client(follow_redirects=False, trust_env=False, event_hooks={"request": [_pin_public_address]})
    return {"http_client": client}
