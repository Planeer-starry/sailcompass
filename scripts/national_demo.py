"""SC-500 本机排练：两份全新合成样例，或只读复验上次结果。详见 national_demo.md。"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
import time
from datetime import datetime, timezone
from http.client import HTTPConnection, HTTPException
from pathlib import Path

PRODUCT = {
    "product": "SC-500 316 不锈钢保温杯",
    "selling_points": "316 不锈钢内胆、便于携带",
    "params": "容量 500 mL，重量 280 g",
    "category": "家居生活", "platform": "Amazon", "market": "美国", "languages": ["English"],
}
SECTIONS = ["product", "insight", "listing", "compliance"]
FORMATS = {"md": "text/markdown", "pdf": "application/pdf"}
NOTICE = "仅本机合成演示。B 的确认由脚本模拟；WARNING 不是合规证明、人工审核或 Amazon 审批。"
MAX_BYTES = 8 * 1024 * 1024


class DemoError(Exception):
    """Only fixed local messages may be displayed; never include a server payload."""


def require(ok, message):
    if not ok:
        raise DemoError(message)


def port(value: str) -> int:
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("端口必须在 1–65535 之间")
    return number


def local_dir(value: str) -> Path:
    # Reject UNC paths before any filesystem access (including on Windows).
    if value.replace("\\", "/").startswith("//"):
        raise argparse.ArgumentTypeError("请使用本机目录，不支持网络共享路径")
    return Path(value)


class LocalAPI:
    """Fixed IPv4 loopback; http.client never follows redirects, proxies or cookies."""

    def __init__(self, api_port: int, ui_port: int):
        self.port = api_port
        self.ui_port = ui_port
        self.ready = False

    def request(self, path, method="GET", data=None, *, expected=200, fmt=None, force=True):
        require(method == "GET" or self.ready, "尚未确认本机演示环境，未提交。")
        headers = {"Origin": f"http://127.0.0.1:{self.port}"}
        if force:
            headers["X-Force-Mode"] = "demo"
        body = None
        if data is not None:
            body = json.dumps(data).encode("utf-8")
            headers["Content-Type"] = "application/json"
        connection = HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            connection.request(method, "/api/v1/" + path, body, headers)
            response = connection.getresponse()
            status = response.status
            require(not 300 <= status < 400, "本机接口要求跳转，已停止，未跟随。")
            require(status not in (401, 403), "服务要求授权。请另用允许匿名访问的隔离演示实例。")
            require(status != 429, "服务限流，请稍后再试。")
            require(status == expected, f"{method} {path} 预期 HTTP {expected}，实际 {status}。")
            mime = response.headers.get_content_type()
            require(mime == (FORMATS[fmt] if fmt else "application/json"), "接口返回的文件类型不符。")
            payload = response.read(MAX_BYTES + 1)
            require(0 < len(payload) <= MAX_BYTES, "接口内容为空或超过演示大小限制。")
            return payload if fmt else json.loads(payload)
        except (OSError, HTTPException) as exc:
            raise DemoError(f"无法读取本机接口，请确认 127.0.0.1:{self.port} 的后端正在运行。") from exc
        finally:
            connection.close()

    def preflight(self, *, read_only=False):
        self.ready = False
        # Check unforced mode first: do not use a request header to mask a live server.
        health = self.request("health", force=False)
        require(health["ok"] is True and health["mode"]["demo"] is True
                and all(health["models"][k]["configured"] is False for k in ("text", "vision", "image")),
                "不是无模型配置的演示实例，未提交。请使用独立的本机演示环境。")
        session = self.request("auth/session", force=False)
        require(session["user"] is None and all(session["ai"][k] is False for k in ("text", "vision", "image")),
                "不是匿名演示会话，未提交。")
        mode = self.request("health")["mode"]
        require(mode["demo"] is True and mode["source"] == "forced", "服务未确认演示模式，未提交。")
        self.ready = not read_only

    def inspect(self, task_id, *, wait=False):
        require(re.fullmatch("[0-9a-f]{32}", task_id), "样例任务编号不合法。")
        path = f"tasks/{task_id}"
        deadline = time.monotonic() + 45
        while True:
            task = self.request(path)["task"]
            require(task["id"] == task_id and task["workflow_version"] == 2 and task["info"] == PRODUCT,
                    "不是本次 SC-500 四段样例，已停止。")
            if task["status"] == "done":
                break
            require(wait and task["status"] == "running", "样例未完成或已失败，请在本机查看任务。")
            require(time.monotonic() < deadline, "等待样例生成超时，请检查本机服务。")
            time.sleep(0.5)
        review = task["compliance_review"]
        require(task["demo"] is True and review["state"] == "current" and not task["needs_review"]
                and all(task["sections"][s].strip() for s in SECTIONS), "样例不是完整的当前演示版。")
        execution = self.request(path + "/execution")
        gate = execution["review"]
        require(execution["calls"] == [] and gate["demo"] is True and gate["overall_status"] == "WARNING",
                "样例并非零模型调用的 WARNING 演示报告。")
        require([(r["section"], r["state"]) for r in execution["runs"]] == [(s, "completed") for s in SECTIONS],
                "四段执行记录不完整。")
        checks = review["checks"]
        versions = {s: checks[s]["version"] for s in SECTIONS[:3]}
        require(versions == gate["versions"] == dict.fromkeys(SECTIONS[:3], 1), "样例正文与核验版本不匹配。")
        findings = {s: checks[s]["status"] for s in SECTIONS[:3]}
        require(all(v in ("pass", "manual_review", "risk") for v in findings.values()), "未知的核验状态。")
        rows = [r for r in task["compliance_rows"] if r["risk_level"] in ("红", "黄")]
        require({r["risk_level"] for r in rows} == {"红", "黄"}
                and all(re.fullmatch("[0-9a-f]{40}", r["row_key"]) for r in rows)
                and len({r["row_key"] for r in rows}) == len(rows), "红黄风险项缺失或重复。")
        pending = [r for r in rows if r["action_status"] == "待处理"]
        require(gate["pending_count"] == len(pending), "红黄待处理数与服务端不一致。")
        summary = {
            "task_id": task_id, "url": f"http://127.0.0.1:{self.ui_port}/#/report/{task_id}/compliance",
            "pending": len(pending), "red": sum(r["risk_level"] == "红" for r in pending),
            "yellow": sum(r["risk_level"] == "黄" for r in pending),
            "versions": versions, "checks": findings, "review": gate["overall_status"],
            "stages_completed": len(execution["runs"]), "model_calls": len(execution["calls"]),
            "fingerprint": hashlib.sha256(json.dumps([task["sections"], rows, checks],
                                                    sort_keys=True).encode()).hexdigest(),
        }
        return summary, rows

    def create(self):
        task_id = self.request("tasks", "POST", PRODUCT)["task"]["id"]
        summary, rows = self.inspect(task_id, wait=True)
        require(summary["pending"] == len(rows), "新样例中已有处理记录，未修改。")
        return summary, [r["row_key"] for r in rows]

    def expect_block(self, path, count, *, explicit=False):
        body = {"format": "pdf", "sections": SECTIONS}
        if explicit:
            body["versions"] = {"listing": 1}
        error = self.request(path + "/export", "POST", body, expected=422)["error"]
        require(error["code"] == "COMPLIANCE_PENDING" and error["details"]["pending"] == count,
                "收到 422，但不是与风险数相符的待处理拦截。")
        return {"http": 422, "code": error["code"], "pending": count}

    def simulate(self, first, second, keys):
        # Never accept task IDs from the CLI here. Only mutate the second fresh, identical sample.
        require(first["task_id"] != second["task_id"] and first["fingerprint"] == second["fingerprint"],
                "两份样例不独立或内容不同，未确认任何风险。")
        path = "tasks/" + second["task_id"]

        def mark(key, status, remaining):
            result = self.request(f"{path}/compliance/{key}", "PATCH", {"status": status})
            require(result["row"]["row_key"] == key and result["row"]["action_status"] == status
                    and result["pending_count"] == remaining, "模拟确认结果不一致，停止后续操作。")

        for index, key in enumerate(keys, 1):
            mark(key, "已确认", len(keys) - index)
        self.request(path + "/compliance/recheck", "POST")
        self.reviewed(second["task_id"])
        mark(keys[0], "待处理", 1)
        reopened = self.expect_block(path, 1, explicit=True)
        mark(keys[0], "已确认", 0)
        return self.reviewed(second["task_id"]), reopened

    def reviewed(self, task_id):
        summary, rows = self.inspect(task_id)
        require(summary["pending"] == 0 and all(row["action_status"] == "已确认" for row in rows),
                "样例 B 仍有未确认风险。")
        return summary

    def export(self, task_id, fmt):
        raw = self.request(f"tasks/{task_id}/export", "POST", {"format": fmt, "sections": SECTIONS}, fmt=fmt)
        if fmt == "md":
            text = raw.decode("utf-8")
            headings = ["## 产品分析", "## 一、市场洞察", "## 二、上架文案", "## 三、合规体检"]
            positions = [text.find(title) for title in headings]
            require(positions[0] >= 0 and positions == sorted(positions)
                    and all(s in text for s in ("SC-500", "316", "500 mL", "280 g", "演示资料", "信风队")),
                    "Markdown 缺少四段正文、样例事实或演示标识。")
        else:
            require(raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF") and b"startxref" in raw,
                    "PDF 不是完整下载。")
        return raw


def receipt(raw):
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def generate(api, output):
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output, prefix=".sc500-") as tmp:
        stage = Path(tmp) / "run"
        stage.mkdir()
        first, _ = api.create()
        blocked = api.expect_block("tasks/" + first["task_id"], first["pending"])
        second, keys = api.create()
        reviewed, reopened = api.simulate(first, second, keys)
        exports = {}
        for fmt in FORMATS:
            raw = api.export(reviewed["task_id"], fmt)
            name = "SC-500-demo." + fmt
            (stage / name).write_bytes(raw)
            exports[name] = {"http": 200, **receipt(raw)}
        require(api.inspect(first["task_id"])[0] == first and api.reviewed(reviewed["task_id"]) == reviewed,
                "排练期间样例已变化，未生成成功凭据。")
        now = datetime.now(timezone.utc)
        evidence = {"checked_utc": now.isoformat(timespec="seconds"), "notice": NOTICE,
                    "pending": first, "simulated": reviewed, "blocked": blocked,
                    "reopened_current_listing_v1": reopened, "exports": exports}
        (stage / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
        guide = f"""# SC-500 · 美国 Amazon · 本机排练

{NOTICE}

1. [A 待处理]({first['url']})：红 {first['red']}、黄 {first['yellow']}，PDF 导出被拦截（422 COMPLIANCE_PENDING）。
2. [B 模拟确认]({reviewed['url']})：红黄待处理 0。重开 1 条时指定当前 Listing v1 仍被拦截（422），已恢复。
3. B 的四段备份：[PDF](SC-500-demo.pdf) · [Markdown](SC-500-demo.md)。两份任务均跑完四段，执行记录中无模型调用。

请用本机未登录的浏览器打开，保持同一数据库。前三段的核验版本均为 v1，市场判断与文案承诺仍需人工核实。服务不可用时展示备份，并说明是预生成演示资料。
"""
        (stage / "README.md").write_text(guide, encoding="utf-8")
        folder = output / (now.strftime("%Y%m%d-%H%M%SZ-") + first["task_id"][:8])
        stage.rename(folder)
    return folder, first, reviewed


def verify(api, folder):
    # Never follow URLs, filenames or method names from a saved receipt.
    def read(name):
        with (folder / name).open("rb") as f:
            content = f.read(MAX_BYTES + 1)
        require(0 < len(content) <= MAX_BYTES, "备份为空或超过演示大小限制。")
        return content

    record = json.loads(read("evidence.json"))
    for fmt in FORMATS:
        name = "SC-500-demo." + fmt
        require({"http": 200, **receipt(read(name))} == record["exports"][name], "备份大小或 SHA-256 已变化。")
    first, rows = api.inspect(record["pending"]["task_id"])
    second = api.reviewed(record["simulated"]["task_id"])
    require(first["task_id"] != second["task_id"] and first["pending"] == len(rows)
            and first == record["pending"] and second == record["simulated"],
            "任务、风险状态或前端端口与记录不符，请核对本机实例和 --ui-port。")
    return folder, first, second


def main(argv=None):
    parser = argparse.ArgumentParser(description="为独立的本机演示实例创建两份 SC-500 样例。仅连接 127.0.0.1。")
    parser.add_argument("--port", type=port, default=8000, help="本机后端端口（默认 8000）")
    parser.add_argument("--ui-port", type=port, help="报告链接端口（默认同后端；Vite 通常为 5173）")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--out", type=local_dir, default=Path("data/national-demo"), help="本机输出父目录")
    group.add_argument("--verify", type=local_dir, help="只读核对上次结果目录，不新建、不更新、不重复导出")
    args = parser.parse_args(argv)
    api = LocalAPI(args.port, args.ui_port or args.port)
    try:
        api.preflight(read_only=args.verify is not None)
        if args.verify:
            folder, first, second = verify(api, args.verify)
            print("只读复验通过：备份哈希与两份任务状态、正文及版本均一致。")
        else:
            folder, first, second = generate(api, args.out)
            print("排练通过：首次拦截 422，重开当前版再拦截 422，恢复后已导出 Markdown、PDF。")
        print(f"A 待处理（红 {first['red']}、黄 {first['yellow']}）：{first['url']}")
        print(f"B 模拟确认（红黄待处理 0）：{second['url']}")
        print(NOTICE)
        print(f"本机目录：{folder}")
        return 0
    except DemoError as exc:
        print(f"排练停止：{exc}", file=sys.stderr)
    except OSError:
        print("排练停止：请检查本机输出目录、权限或备份是否齐全。", file=sys.stderr)
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError):
        print("排练停止：接口数据或本地记录格式不符合当前版本。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
