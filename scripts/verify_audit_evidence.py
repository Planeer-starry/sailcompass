"""Read-only verifier for a controlled local A/B Listing recheck; does not call a model."""
from __future__ import annotations

import argparse
import json
import re
from http.client import HTTPConnection, HTTPException

TASK_ID = re.compile(r"[0-9a-f]{32}")
DEFAULT_CLAIM = "保冷 18 小时"
MAX_BYTES = 8 * 1024 * 1024


def read_json(port: int, path: str) -> dict:
    conn = HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", "/api/v1/" + path)
        resp = conn.getresponse()
        if resp.status != 200 or resp.headers.get_content_type() != "application/json":
            raise ValueError(f"只能读取本机 JSON 接口；HTTP {resp.status}。不跟随跳转或登录。")
        content = resp.read(MAX_BYTES + 1)
        if not content or len(content) > MAX_BYTES:
            raise ValueError("响应为空或过大。")
        return json.loads(content)
    finally:
        conn.close()


def _matched(audit: dict, claim: str) -> list:
    return [
        finding for finding in audit.get("findings", [])
        if finding.get("source") == "listing" and claim in (finding.get("quote") or "")
    ]


def compare(detail: dict, evidence: dict, revisions: dict, claim: str) -> dict:
    """Reject demo, stale, incomplete and unverifiable A/B transitions."""
    if detail.get("demo") is not False or detail.get("workflow_version") != 2 or detail.get("status") != "done":
        raise ValueError("不是已完成的非演示 v2 任务。")
    task_review = detail.get("compliance_review") or {}
    release = evidence.get("review") or {}
    audits = evidence.get("audits") or []
    if release.get("demo") is not False or task_review.get("state") != "current" or len(audits) < 2:
        raise ValueError("需要同一任务中已核验的基线 A 和修改版 B。")
    before, after = audits[-2:]
    if after.get("phase") != "human-recheck" or after.get("audit_id") != release.get("audit_id"):
        raise ValueError("B 必须是最新的人工发起复审，且匹配当前门禁快照。")
    a, b = before.get("source_versions") or {}, after.get("source_versions") or {}
    if (not isinstance(a.get("listing"), int) or b.get("listing") != a["listing"] + 1
            or any(not a.get(section) or a[section] != b.get(section) for section in ("product", "insight"))):
        raise ValueError("A/B 必须只修改一次 Listing；产品分析与市场洞察版本必须相同。")
    current = (detail.get("sections") or {}).get("listing", "")
    baseline = next((rev.get("content") for rev in revisions.get("history", [])
                     if rev.get("version") == a["listing"]), None)
    if (not isinstance(baseline, str) or claim in baseline or _matched(before, claim)
            or revisions.get("current_version") != b["listing"] or revisions.get("current") != current
            or current.strip() != (baseline.rstrip() + "\n" + claim).strip()):
        raise ValueError("B 只能在 A 末尾加一行测试声明；若版本或原文对不上，请重跑。")
    matching = _matched(after, claim)
    # A provider log is independent of finding provenance; cached executions may not make a new request.
    calls = [call for call in evidence.get("calls", []) if call.get("section") == "compliance"
             and call.get("status") == "success" and isinstance(call.get("created_at"), (float, int))
             and before.get("reviewed_at", float("inf")) < call["created_at"] <= after.get("reviewed_at", 0)]
    return {
        "kind": "local_versioned_ab_receipt",
        "listing_versions": [a["listing"], b["listing"]],
        "audit_ids": [before.get("audit_id"), after.get("audit_id")],
        "rule_matched": any(item.get("origin") == "rule" and item.get("requires_human_review") for item in matching),
        "model_quoted_claim": any(item.get("origin") == "model" for item in matching),
        "same_interval_successful_provider_calls": len(calls),
        "provider_call_scope": "该次复审时间窗口内的任务级合规记录；不是逐条模型归因",
        "review_status": release.get("overall_status"),
        "limits": "只核对审查记录，未请求导出，未验证平台合规；实际导出需另行核对。",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True)
    parser.add_argument("--port", default=8000, type=int)
    parser.add_argument("--claim", default=DEFAULT_CLAIM)
    args = parser.parse_args()
    if not TASK_ID.fullmatch(args.task):
        parser.error("任务 ID 不合法。")
    if not 1 <= args.port <= 65535 or not 1 <= len(args.claim.strip()) <= 120 or len(args.claim.splitlines()) != 1:
        parser.error("端口或声明长度不合法。")
    root = f"tasks/{args.task}"
    try:
        detail = read_json(args.port, root)["task"]
        result = compare(detail, read_json(args.port, root + "/execution"),
                         read_json(args.port, root + "/sections/listing/revisions"), args.claim.strip())
    except (ValueError, KeyError, TypeError, OSError, HTTPException) as exc:
        print("未取得 A/B 证据：" + str(exc))
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["rule_matched"] and result["review_status"] in ("NEEDS_REVIEW", "BLOCKED") else 1


if __name__ == "__main__":
    raise SystemExit(main())
