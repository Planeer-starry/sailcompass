"""M6a 压测脚本：10 并发创建任务并轮询到 done，输出 P50/P95/成功率。

演示模式（默认，请求头 X-Force-Mode: demo，不调用模型）：
    python backend/scripts/loadtest.py
真实模式（需 .env 中模型凭据；关闭演示头）：
    LOADTEST_DEMO=0 python backend/scripts/loadtest.py
写入 docs/architecture.md「性能」小节：
    python backend/scripts/loadtest.py --write-doc

可用环境变量：LOADTEST_BASE_URL / LOADTEST_CONCURRENCY / LOADTEST_COUNT /
LOADTEST_DEMO / LOADTEST_APP_KEY / LOADTEST_TIMEOUT / LOADTEST_POLL_INTERVAL。
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
DEFAULT_DOC_PATH = REPO_ROOT / "docs" / "architecture.md"

# 六字段契约的最小可运行载荷：只关心流水线能否跑完，不校验报告内容质量
TASK_PAYLOAD = {
    "product": "压测样例产品",
    "selling_points": "轻量、耐用、便携",
    "params": "",
    "category": "家居",
    "platform": "亚马逊",
    "market": "美国",
    "languages": ["英语"],
}

TERMINAL_STATES = {"done", "failed"}


@dataclass
class LoadTestSettings:
    base_url: str
    concurrency: int
    count: int
    demo: bool
    app_key: str
    poll_interval: float
    timeout: float

    @property
    def mode(self) -> str:
        return "demo" if self.demo else "real"


@dataclass
class CaseResult:
    index: int
    ok: bool = False
    create_seconds: float = 0.0
    total_seconds: float = 0.0
    task_id: str = ""
    status: str = ""
    error: str = ""


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    return float(raw) if raw else default


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    return raw not in {"0", "false", "no", "off"}


def _headers(settings: LoadTestSettings) -> dict[str, str]:
    headers = {"Accept": "application/json"}
    if settings.demo:
        headers["X-Force-Mode"] = "demo"
    if settings.app_key:
        headers["X-App-Key"] = settings.app_key
    return headers


def _request_json(
    method: str,
    url: str,
    payload: dict | None,
    headers: dict[str, str],
    timeout: float,
) -> tuple[int, dict]:
    """返回 (HTTP 状态码, JSON 体)；4xx/5xx 不抛异常，交给调用方统一记为失败样本。"""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    for key, value in headers.items():
        request.add_header(key, value)
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8") or "{}"
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            body = json.loads(raw or "{}")
        except json.JSONDecodeError:
            body = {"raw": raw[:200]}
        return exc.code, body


def _brief(body: dict) -> str:
    text = json.dumps(body, ensure_ascii=False)
    return text if len(text) <= 200 else text[:200] + "…"


async def _run_case(index: int, settings: LoadTestSettings) -> CaseResult:
    result = CaseResult(index=index)
    headers = _headers(settings)
    started = time.perf_counter()
    try:
        status, body = await asyncio.to_thread(
            _request_json,
            "POST",
            f"{settings.base_url}/api/v1/tasks",
            TASK_PAYLOAD,
            headers,
            30.0,
        )
        result.create_seconds = time.perf_counter() - started
        if status != 200:
            result.error = f"创建失败 HTTP {status}: {_brief(body)}"
            return result

        task_id = (body.get("task") or {}).get("id") or body.get("task_id") or ""
        result.task_id = str(task_id)
        if not task_id:
            result.error = "创建响应缺少 task.id"
            return result

        deadline = time.perf_counter() + settings.timeout
        while time.perf_counter() < deadline:
            status, body = await asyncio.to_thread(
                _request_json,
                "GET",
                f"{settings.base_url}/api/v1/tasks/{task_id}",
                None,
                headers,
                30.0,
            )
            if status != 200:
                result.error = f"轮询失败 HTTP {status}: {_brief(body)}"
                return result
            task = body.get("task") or {}
            state = str(task.get("status") or "")
            if state in TERMINAL_STATES:
                result.status = state
                result.ok = state == "done"
                if not result.ok:
                    result.error = str(task.get("error") or "任务失败")
                result.total_seconds = time.perf_counter() - started
                return result
            await asyncio.sleep(settings.poll_interval)

        result.total_seconds = time.perf_counter() - started
        result.error = f"轮询超时（{settings.timeout:.0f}s 未到 done/failed）"
    except Exception as exc:  # 网络错误/超时统一记为失败样本，避免整轮压测中断
        result.total_seconds = time.perf_counter() - started
        result.error = f"{type(exc).__name__}: {exc}"
    return result


async def _run(settings: LoadTestSettings) -> list[CaseResult]:
    semaphore = asyncio.Semaphore(settings.concurrency)

    async def guarded(index: int) -> CaseResult:
        async with semaphore:
            return await _run_case(index, settings)

    tasks = [asyncio.create_task(guarded(i)) for i in range(settings.count)]
    results: list[CaseResult] = []
    for future in asyncio.as_completed(tasks):
        results.append(await future)
        print(f"进度 {len(results)}/{len(tasks)}", flush=True)
    return sorted(results, key=lambda item: item.index)


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(percentile / 100.0 * len(ordered)))
    return ordered[min(rank, len(ordered)) - 1]


def _summarize(results: list[CaseResult], settings: LoadTestSettings) -> dict:
    created = [item for item in results if item.task_id]
    done = [item for item in results if item.ok]
    create_latencies = [item.create_seconds for item in created]
    total_latencies = [item.total_seconds for item in done]
    return {
        "mode": settings.mode,
        "concurrency": settings.concurrency,
        "count": len(results),
        "success": len(done),
        "success_rate": (len(done) / len(results) * 100.0) if results else 0.0,
        "create_p50": _percentile(create_latencies, 50),
        "create_p95": _percentile(create_latencies, 95),
        "total_p50": _percentile(total_latencies, 50),
        "total_p95": _percentile(total_latencies, 95),
    }


def _table_row(summary: dict) -> str:
    return (
        f"| {summary['mode']} | {summary['concurrency']} | {summary['count']} "
        f"| {summary['success_rate']:.1f}% | {summary['create_p50']:.3f} "
        f"| {summary['create_p95']:.3f} | {summary['total_p50']:.3f} "
        f"| {summary['total_p95']:.3f} |"
    )


_ROW_RE = re.compile(r"^\|\s*(demo|real)\s*\|")


def _existing_rows(path: Path) -> dict[str, str]:
    """读取文档中已有的模式行，便于 demo / real 两次运行各留一行。"""
    if not path.exists():
        return {}
    rows: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        match = _ROW_RE.match(line.strip())
        if match:
            rows[match.group(1)] = line.strip()
    return rows


def _doc_section(summary: dict, settings: LoadTestSettings, rows: dict[str, str]) -> str:
    header = [
        "## 性能",
        "",
        f"> 数据来源：`backend/scripts/loadtest.py --write-doc` 自动生成（最近一次："
        f"{datetime.now().strftime('%Y-%m-%d %H:%M')}，目标 `{settings.base_url}`）。",
        "> 演示模式为本地示例流水线，不调用模型；真实模式耗时取决于模型供应商与网络。",
        "",
        "| 模式 | 并发 | 任务数 | 成功率 | 创建 P50 (s) | 创建 P95 (s) | 端到端 P50 (s) | 端到端 P95 (s) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    data = [rows[key] for key in ("demo", "real") if key in rows]
    return "\n".join(header + data) + "\n"


def _write_section(path: Path, section: str) -> None:
    """整节替换「## 性能」，缺失时追加到文档末尾。"""
    if path.exists():
        text = path.read_text(encoding="utf-8")
    else:
        text = "# SailCompass 架构\n\n> 本文件由部署/压测脚本维护，补充各阶段架构说明。\n"

    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.strip() == "## 性能"), None)
    if start is None:
        updated = text.rstrip() + "\n\n" + section.strip() + "\n"
    else:
        end = next(
            (i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")),
            len(lines),
        )
        head = "\n".join(lines[:start]).rstrip()
        tail = "\n".join(lines[end:]).strip()
        updated = head + "\n\n" + section.strip() + "\n"
        if tail:
            updated += "\n" + tail + "\n"

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(updated, encoding="utf-8")


def _print_report(summary: dict, results: list[CaseResult], settings: LoadTestSettings) -> None:
    mode_label = "demo（X-Force-Mode: demo）" if settings.demo else "real（调用真实模型）"
    print("")
    print(f"模式：{mode_label}  目标：{settings.base_url}")
    print(f"并发：{settings.concurrency}  任务数：{summary['count']}")
    print("")
    headers = ["指标", "数值"]
    print(f"{headers[0]:<12} {headers[1]:>12}")
    print("-" * 26)
    print(f"{'成功率':<12} {summary['success_rate']:>11.1f}%")
    print(f"{'创建 P50':<12} {summary['create_p50']:>11.3f}s")
    print(f"{'创建 P95':<12} {summary['create_p95']:>11.3f}s")
    print(f"{'端到端 P50':<12} {summary['total_p50']:>11.3f}s")
    print(f"{'端到端 P95':<12} {summary['total_p95']:>11.3f}s")

    failures = [item for item in results if not item.ok]
    if failures:
        print("")
        print(f"失败样本（最多 5 条，共 {len(failures)} 条）：")
        for item in failures[:5]:
            print(f"  #{item.index} status={item.status or '-'} task={item.task_id or '-'} {item.error}")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SailCompass 并发压测（创建任务并轮询到 done）")
    parser.add_argument("--base-url", default=os.getenv("LOADTEST_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--concurrency", type=int, default=_env_int("LOADTEST_CONCURRENCY", 10))
    parser.add_argument("--count", type=int, default=_env_int("LOADTEST_COUNT", 10))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--demo", dest="demo", action="store_true", help="强制演示模式")
    mode.add_argument("--real", dest="demo", action="store_false", help="真实模式（调用模型）")
    parser.set_defaults(demo=None)
    parser.add_argument("--timeout", type=float, default=_env_float("LOADTEST_TIMEOUT", 120.0))
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=_env_float("LOADTEST_POLL_INTERVAL", 0.25),
    )
    parser.add_argument("--write-doc", action="store_true", help="把结果写入 docs/architecture.md「性能」")
    parser.add_argument("--doc-path", default=str(DEFAULT_DOC_PATH))
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.concurrency < 1 or args.count < 1:
        print("--concurrency / --count 必须 >= 1", file=sys.stderr)
        return 2

    demo = args.demo if args.demo is not None else _env_flag("LOADTEST_DEMO", True)
    settings = LoadTestSettings(
        base_url=args.base_url.rstrip("/"),
        concurrency=args.concurrency,
        count=args.count,
        demo=demo,
        app_key=os.getenv("LOADTEST_APP_KEY", "").strip(),
        poll_interval=max(args.poll_interval, 0.05),
        timeout=max(args.timeout, 1.0),
    )

    started = time.perf_counter()
    results = asyncio.run(_run(settings))
    elapsed = time.perf_counter() - started
    summary = _summarize(results, settings)
    _print_report(summary, results, settings)
    print("")
    print(f"总耗时 {elapsed:.2f}s")

    if args.write_doc:
        doc_path = Path(args.doc_path)
        rows = _existing_rows(doc_path)
        rows[settings.mode] = _table_row(summary)
        _write_section(doc_path, _doc_section(summary, settings, rows))
        print(f"已写入 {doc_path}「性能」小节")

    return 0 if summary["success"] == summary["count"] else 1


if __name__ == "__main__":
    raise SystemExit(main())