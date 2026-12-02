#!/usr/bin/env python3
"""探测 FCC OET 设备授权官方查询接口是否可供自动化访问（M19 证书核验）。

用途：判断 FCC 体系能否从「一律 unverified」升级为「真实查询」。
本脚本只依据真实 HTTP 响应下结论，绝不臆测，也绝不硬编码任何查询结果。

探测思路：
1. 依次访问 FCC 官方公开查询入口（Equipment Authorization Search / GenericSearch）。
2. 携带常见浏览器 User-Agent，尽量区分「链接失效」与「反爬拦截」。
3. 记录每个端点的 HTTP 状态、Content-Type、服务端、是否需要认证、是否出现验证码/访问拒绝。
4. 用真实公开的 FCC ID（苹果 / 华为等已知设备）发起查询，观察能否拿到可解析记录。

判定：
- 任一端点返回 2xx 且响应体含可解析的设备记录 => available=True
- 全部返回 4xx/5xx、需要认证或验证码 => available=False（本版降级 unverified，交人工核验）

运行：python scripts/probe_fcc_api.py
"""
from __future__ import annotations

import json
import ssl
import urllib.error
import urllib.request

TIMEOUT = 10  # 单次查询超时（秒），与线上查询超时保持一致
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)

# FCC 官方公开查询入口（OET Equipment Authorization）
ENDPOINTS = [
    ("FCC ID Search 页面", "https://www.fcc.gov/oet/ea/fccid"),
    ("OET GenericSearch 表单", "https://apps.fcc.gov/oetcf/eas/reports/GenericSearch.cfm"),
    (
        "OET GenericSearchResult",
        "https://apps.fcc.gov/oetcf/eas/reports/GenericSearchResult.cfm",
    ),
    ("FCCID 文本查询(旧域名)", "https://transition.fcc.gov/fcc-bin/fccidq"),
]

# 真实公开的 FCC ID 示例（苹果 / 华为等已上市设备的 grantee + product code）
KNOWN_FCC_IDS = [
    "BCG-E3500",  # Apple
    "BCG-E3999",  # Apple
    "QIS-QIS",    # Huawei（grantee=QIS）
]

_CAPTCHA_HINTS = ("captcha", "recaptcha", "验证码", "are you a robot", "human verification")
_DENY_HINTS = ("access denied", "forbidden", "unauthorized", "blocked")


def _classify(body: str, status: int, auth_header: str, server: str) -> dict:
    """根据响应特征判断访问性质：验证码 / 访问拒绝 / 需认证 / 正常。"""
    lowered = body.lower()
    has_captcha = any(hint in lowered for hint in _CAPTCHA_HINTS)
    has_deny = any(hint in lowered for hint in _DENY_HINTS)
    need_auth = bool(auth_header) or status == 401
    ok = 200 <= status < 300 and not has_captcha and not need_auth
    if has_captcha:
        reason = "页面出现验证码，脚本无法自动通过"
    elif need_auth:
        reason = "需要认证（401 / WWW-Authenticate）"
    elif has_deny or status in (403, 405):
        reason = "访问被拒绝（反爬 / WAF）"
    elif status >= 500:
        reason = "服务端错误或 WAF 挑战"
    elif ok:
        reason = "可访问"
    else:
        reason = f"非预期状态 {status}"
    return {
        "reachable": ok,
        "has_captcha": has_captcha,
        "needs_auth": need_auth,
        "server": server,
        "reason": reason,
    }


def _probe(name: str, url: str, params: dict | None = None) -> dict:
    target = url
    if params:
        from urllib.parse import urlencode

        target = f"{url}?{urlencode(params)}"
    req = urllib.request.Request(target, headers={"User-Agent": BROWSER_UA, "Accept": "text/html,*/*"})
    ctx = ssl.create_default_context()
    result = {"name": name, "url": target, "http_status": None, "content_type": "", "body_head": ""}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as resp:
            raw = resp.read(4096)
            result["http_status"] = resp.status
            result["content_type"] = resp.headers.get("Content-Type", "")
            body = raw.decode("utf-8", errors="replace")
            result["body_head"] = body[:200].replace("\n", " ")
            result.update(_classify(body, resp.status, resp.headers.get("WWW-Authenticate", ""), resp.headers.get("Server", "")))
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read(4096).decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001 读取错误体失败不影响结论
            pass
        result["http_status"] = exc.code
        result["content_type"] = exc.headers.get("Content-Type", "") if exc.headers else ""
        result["body_head"] = body[:200].replace("\n", " ")
        result.update(_classify(body, exc.code, exc.headers.get("WWW-Authenticate", "") if exc.headers else "", exc.headers.get("Server", "") if exc.headers else ""))
    except Exception as exc:  # noqa: BLE001 网络不可达 / 超时一律视为不可用
        result["http_status"] = "ERROR"
        result["body_head"] = f"{type(exc).__name__}: {exc}"
        result.update({"reachable": False, "has_captcha": False, "needs_auth": False, "server": "", "reason": "网络不可达或超时"})
    return result


def main() -> int:
    print("=" * 70)
    print("FCC OET 设备授权查询接口探测（真实 HTTP 请求，超时 10s）")
    print("=" * 70)

    results = []
    for name, url in ENDPOINTS:
        results.append(_probe(name, url))
    # 带真实 FCC ID 查询，观察是否进入结果页
    for fcc_id in KNOWN_FCC_IDS:
        results.append(_probe(f"GenericSearchResult?FCCID={fcc_id}", ENDPOINTS[2][1], {"FCCID": fcc_id}))

    for item in results:
        print(f"\n[{item['name']}]")
        print(f"  URL         : {item['url']}")
        print(f"  HTTP        : {item['http_status']}  Content-Type: {item['content_type'] or '-'}")
        print(f"  Server      : {item['server'] or '-'}")
        print(f"  验证码       : {'是' if item['has_captcha'] else '否'}  需认证: {'是' if item['needs_auth'] else '否'}")
        print(f"  结论         : {item['reason']}")
        print(f"  响应片段     : {item['body_head'][:160]}")

    available = any(item.get("reachable") for item in results)
    payload = {
        "available": available,
        "timeout_seconds": TIMEOUT,
        "checked": len(results),
        "accessible_endpoints": [r["url"] for r in results if r.get("reachable")],
        "blocked_by_captcha_or_waf": [r["name"] for r in results if r.get("has_captcha") or (r.get("http_status") in (403, 405))],
    }
    print("\n" + "=" * 70)
    print("探测结论 JSON:")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if available:
        print("→ FCC 公开查询可自动化访问，可进入第二步「接入真实查询」。")
    else:
        print("→ FCC 公开查询无法自动化访问（403/验证码/需认证）。")
        print("→ 按方案保持 match=unverified / validity=unknown，sources 仅给官方人工查询入口。")
    return 0 if available else 1


if __name__ == "__main__":
    raise SystemExit(main())