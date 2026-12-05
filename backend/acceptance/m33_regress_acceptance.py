"""M33 图片持久资产 真实流程验收脚本（uvicorn 子进程 + 真实 HTTP + 真实重启）。

验收项（对应任务书第六节）：
  1. 演示模式生成 3 张 → 返回 3 个同源 URL（{id, url} 条目，demo:true）
  2. 浏览器打开 URL → 200 原图字节（Content-Type / inline / 缓存头 / nosniff）
  3. 刷新页面（重新 GET /api/v1/images）→ 图集 url 与生成响应一致
  4. 重启服务 → 旧 URL 仍能访问（sqlite + 私有资产目录持久化）
  5. 保存原图 → 下载文件的扩展名与字节魔数匹配（PNG/JPG 各一）
  6. 跨账号：账号 A 的图 URL，未登录访客访问 → 404
  7. 删除：batch-delete 后旧 URL → 404

运行（项目根目录）：python backend/acceptance/m33_regress_acceptance.py
隔离：临时目录放数据库与资产；环境变量显式覆盖 .env 的模型配置（演示模式），
不影响仓库真实数据。全部通过输出 ALL PASS，任一失败输出 FAIL 并以非零码退出。
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PORT = 8289
BASE = f"http://127.0.0.1:{PORT}"
PNG_URL = "https://image.example.com"  # 占位，实际置空强制演示模式

_results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    _results.append((name, ok, detail))
    print(("PASS " if ok else "FAIL ") + name + ((" | " + detail) if detail else ""))


def _env(workspace: Path) -> dict:
    env = dict(os.environ)
    env.update({
        "REPOSITORY_BACKEND": "sql",
        "DATABASE_URL": f"sqlite:///{(workspace / 'app.db').as_posix()}",
        "ASSET_STORAGE_DIR": str(workspace / "assets"),
        # 显式置空模型配置（优先级高于 .env，load_dotenv 不覆盖已有变量）：保证演示模式
        "IMAGE_BASE_URL": "", "IMAGE_API_KEY": "", "IMAGE_MODEL": "",
        "API_BASE_URL": "", "API_KEY": "", "MODEL": "",
        "VISION_BASE_URL": "", "VISION_API_KEY": "", "VISION_MODEL": "",
        "SECURITY_APP_KEY": "", "SECURITY_RATE_LIMIT": "",
        "SAILCOMPASS_ADMIN_USERNAME": "admin",
        "SAILCOMPASS_ADMIN_PASSWORD": "m33-secret",
        "SAILCOMPASS_ADMIN_NOTE": "",
    })
    return env


def _start(workspace: Path) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(PORT), "--log-level", "warning"],
        cwd=str(BACKEND_DIR), env=_env(workspace),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )


def _wait_health(timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{BASE}/api/v1/health", timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(0.4)
    return False


def _lower_headers(headers) -> dict:
    """HTTP 头键统一小写（urllib 返回的键大小写依实现而定）。"""
    return {str(k).lower(): v for k, v in (headers or {}).items()}


def _request(method: str, path: str, body: dict | None = None, headers: dict | None = None):
    """返回 (status, headers, bytes)；4xx/5xx 也返回响应而非抛错。"""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, _lower_headers(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, _lower_headers(exc.headers), exc.read()


def _json_body(raw: bytes) -> dict:
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        return {}


def main() -> int:
    workspace = Path(tempfile.mkdtemp(prefix="m33acc-"))
    proc = _start(workspace)
    try:
        if not _wait_health():
            check("服务启动", False, "health 超时")
            return _summary()
        check("服务启动", True)

        # ---- 1. 演示模式生成 3 张（未登录访客）----
        status, _headers, raw = _request("POST", "/api/v1/images/generate", {
            "product": "316 不锈钢保温杯", "scene": "outdoor", "image_kind": "main", "count": 3,
        })
        body = _json_body(raw)
        images = body.get("images", [])
        ok = (
            status == 200 and body.get("demo") is True
            and len(images) == 3
            and all(set(it) == {"id", "url"} for it in images)
            and all(it["url"] == f"/api/v1/images/{it['id']}/content/original.png" for it in images)
        )
        check("1. 演示生成 3 张返回同源 URL", ok, f"status={status} demo={body.get('demo')} n={len(images)}")
        urls = [it["url"] for it in images]
        ids = [it["id"] for it in images]

        # ---- 2. 打开 URL：200 + 原图 + 头 ----
        for i, url in enumerate(urls):
            status, headers, payload = _request("GET", url)
            ok = (
                status == 200
                and headers.get("content-type") == "image/png"
                and headers.get("content-disposition") == "inline"
                and headers.get("cache-control") == "private, no-store"
                and headers.get("x-content-type-options") == "nosniff"
                and payload[:8] == b"\x89PNG\r\n\x1a\n"
            )
            check(f"2.{i + 1} 打开 URL 原图可达", ok,
                  f"status={status} type={headers.get('Content-Type')} magic={payload[:4]!r}")

        # ---- 3. 刷新页面：图集 url 与生成响应一致 ----
        status, _headers, raw = _request("GET", "/api/v1/images?limit=60")
        gallery = _json_body(raw).get("images", [])
        gallery_urls = [it["url"] for it in gallery]
        ok = status == 200 and set(gallery_urls) >= set(urls)
        check("3. 刷新后图集 URL 一致", ok, f"gallery={len(gallery_urls)} urls_match={set(urls) <= set(gallery_urls)}")

        # ---- 5. 保存原图：扩展名与字节匹配 ----
        # 演示图统一 PNG 合成（长图也是 PNG）；JPG 扩展名与字节匹配由单测
        # test_jpg_extension_matches_bytes 覆盖（真实模式 JPEG 字节来源）。
        # 此处校验两张 PNG（main + detail 长图）下载后字节魔数与扩展名一致。
        status, _headers, raw = _request("POST", "/api/v1/images/generate", {
            "product": "不锈钢咖啡杯", "scene": "home", "image_kind": "detail", "count": 1,
        })
        detail_url = _json_body(raw).get("images", [{}])[0].get("url", "")
        downloads = []
        for idx, url in enumerate((urls[0], detail_url)):
            status, headers, payload = _request("GET", url)
            ok = (
                status == 200
                and headers.get("content-type") == "image/png"
                and payload[:8] == b"\x89PNG\r\n\x1a\n"
                and url.endswith("original.png")
            )
            fname = workspace / f"downloaded-{idx}.png"
            fname.write_bytes(payload)
            ok = ok and fname.stat().st_size > 0
            downloads.append(ok)
        check("5. 保存原图扩展名与字节类型匹配", all(downloads), f"main={downloads[0]} detail={downloads[1]}")

        # ---- 6. 跨账号：admin 生成，未登录访客访问 → 404 ----
        status, headers, raw = _request("POST", "/api/v1/auth/session",
                                        {"username": "admin", "password": "m33-secret"},
                                        headers={"Origin": BASE})
        cookie = (headers.get("set-cookie") or "").split(";")[0]
        check("6.0 admin 登录", status == 200 and bool(cookie), f"status={status}")
        status, _headers, raw = _request("POST", "/api/v1/images/generate", {
            "product": "admin 的图", "scene": "gift", "image_kind": "main", "count": 1,
        }, headers={"Cookie": cookie, "Origin": BASE})
        admin_url = _json_body(raw).get("images", [{}])[0].get("url", "")
        status, _headers, _payload = _request("GET", admin_url, headers={"Cookie": cookie})
        check("6.1 账号 A 打开自己的图", status == 200, f"status={status}")
        status, _headers, raw = _request("GET", admin_url)
        check("6.2 未登录访客访问账号 A 的图 → 404", status == 404, f"status={status}")

        # ---- 7. 删除后旧 URL 404 ----
        asset_id = int(admin_url.split("/")[4])  # /api/v1/images/{id}/content/...
        status, _headers, raw = _request("POST", "/api/v1/images/batch-delete",
                                         {"ids": [asset_id]},
                                         headers={"Cookie": cookie, "Origin": BASE})
        deleted = _json_body(raw).get("deleted_ids", [])
        status, _headers, _payload = _request("GET", admin_url)
        check("7. batch-delete 后旧 URL → 404", status == 404 and deleted == [asset_id],
              f"status={status} deleted={deleted}")

        # ---- 4. 重启服务：旧 URL 仍可访问 ----
        proc.terminate()
        proc.wait(timeout=15)
        proc = _start(workspace)
        if not _wait_health():
            check("4. 服务重启", False, "重启后 health 超时")
            return _summary()
        ok_list = []
        for i, url in enumerate(urls):
            status, headers, payload = _request("GET", url)
            ok_list.append(status == 200 and payload[:8] == b"\x89PNG\r\n\x1a\n")
        check("4. 重启服务后演示图 URL 仍可访问", all(ok_list), f"ok={sum(ok_list)}/3")
        status, _headers, raw = _request("GET", "/api/v1/images?limit=60")
        gallery = _json_body(raw).get("images", [])
        gallery_urls = [it["url"] for it in gallery]
        check("4.1 重启后图集 URL 不变", set(urls) <= set(gallery_urls), f"n={len(gallery_urls)}")
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=15)
        shutil.rmtree(workspace, ignore_errors=True)
    return _summary()


def _summary() -> int:
    passed = sum(1 for _, ok, _ in _results if ok)
    total = len(_results)
    print(f"\n=== M33 验收：{passed}/{total} PASS ===")
    for name, ok, detail in _results:
        if not ok:
            print(f"  FAIL {name} {detail}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())