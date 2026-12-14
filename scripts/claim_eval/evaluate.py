#!/usr/bin/env python3
"""离线比较 SC-500 Listing 热性能复核；不启动服务、不发模型请求。"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from backend.app.domain import agent_audit, thermal_claims  # noqa: E402

GOLD = HERE / "gold.json"
FIXTURE = HERE / "model_fixture.json"
FIELDS = {"thermal_hot", "thermal_cold"}
METHODS = ("rules", "model", "parallel_or")
GROUPS = ("core", "boundary")
EXAMPLE = "synthetic_fixture"
EXTERNAL = "provided_outputs"
MAX_BYTES = 2 * 1024 * 1024


class InputError(ValueError):
    """仅使用受控消息，不把外部记录、凭据或模型文本写入终端。"""


def unique_keys(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise InputError("JSON 存在重复键。")
        data[key] = value
    return data


def read_json(path: Path):
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise InputError("请选择本地普通 JSON 文件，最大 2 MiB。")
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)


def digest(data) -> str:
    body = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def load_cases():
    cases = read_json(GOLD)
    if not isinstance(cases, list) or len(cases) < 20:
        raise InputError("金标集应包含至少 20 条。")
    ids = set()
    for case in cases:
        if (not isinstance(case, dict) or not all(
                isinstance(case.get(key), str) and case[key].strip()
                for key in ("id", "facts", "listing", "reason"))
                or case.get("group") not in GROUPS or type(case.get("review")) is not bool
                or case["id"] in ids):
            raise InputError("金标结构、分组、标签或唯一性错误。")
        ids.add(case["id"])
    for group in GROUPS:
        if {c["review"] for c in cases if c["group"] == group} != {True, False}:
            raise InputError("每个分组都必须包含正反例。")
    return cases


def blind_batch(cases):
    # 供独立复核的输入不包含金标、理由、分组或任何一路预测。
    rows = [{
        "id": c["id"],
        "info": {"product": "SC-500 保温杯", "market": "美国", "platform": "Amazon",
                 "params": "500 mL，316 不锈钢", "selling_points": c["facts"]},
        "bodies": {"product": c.get("generated_product", "保温杯，500 mL"),
                   "insight": "通勤场景。", "listing": c["listing"]},
    } for c in cases]
    return {"input_sha256": digest(rows), "rows": rows}


def check_outputs(payload, batch):
    if (not isinstance(payload, dict) or set(payload) != {"kind", "input_sha256", "rows"}
            or payload["kind"] not in (EXAMPLE, EXTERNAL)
            or payload["input_sha256"] != batch["input_sha256"]
            or not isinstance(payload["rows"], list)):
        raise InputError("输出格式或输入摘要不匹配，请检查 kind、input_sha256 与 rows。")
    expected_ids = {row["id"] for row in batch["rows"]}
    outputs = {}
    for row in payload["rows"]:
        if (not isinstance(row, dict) or set(row) != {"id", "findings"}
                or not isinstance(row["id"], str) or row["id"] not in expected_ids
                or row["id"] in outputs or not isinstance(row["findings"], list)):
            raise InputError("每条输出必须有唯一的已知 id 和明确的 findings 列表。")
        outputs[row["id"]] = row["findings"]
    if outputs.keys() != expected_ids:
        raise InputError("缺少样例输出；不得把缺失、超时或解析失败记为通过。")
    return outputs


def flag_fields(findings, origin):
    return sorted({item["field"] for item in findings
                   if item.get("origin") == origin and item["source"] == "listing"
                   and item["field"] in FIELDS and item["requires_human_review"]})


def run_rules(rows):
    predictions = {}
    elapsed = []
    for row in rows:
        start = perf_counter_ns()
        findings = agent_audit.independent_findings(row["info"], row["bodies"])
        elapsed.append((perf_counter_ns() - start) / 1_000_000)
        predictions[row["id"]] = flag_fields(findings, "rule")
    return predictions, {
        "n": len(elapsed), "p50_ms": round(median(elapsed), 6),
        "p95_ms": round(sorted(elapsed)[ceil(len(elapsed) * .95) - 1], 6),
    }


def replay_model(rows, outputs):
    predictions = {}
    for row in rows:
        key = row["id"]
        raw = json.dumps({"findings": outputs[key]}, ensure_ascii=False)
        # 使用业务校验器：不能伪造来源，必须逐字引用被审 Listing。
        findings = agent_audit.observation_findings(raw, row["bodies"])
        if any(item.get("origin") != "model" or item["source"] != "listing"
               or item["field"] not in FIELDS for item in findings):
            raise InputError(f"{key}：观察结构或引文不合法，或发现超出 Listing 热性能范围。")
        predictions[key] = flag_fields(findings, "model")
    return predictions


def score(rows, method):
    blocked = [r for r in rows if r["gold_review"]]
    clear = [r for r in rows if not r["gold_review"]]
    fp = [r["id"] for r in clear if r[method]]
    fn = [r["id"] for r in blocked if not r[method]]
    return {
        "tp": len(blocked) - len(fn), "tn": len(clear) - len(fp),
        "false_block": {"count": len(fp), "denominator": len(clear), "ids": fp},
        "miss": {"count": len(fn), "denominator": len(blocked), "ids": fn},
    }


def evaluate(cases, batch, payload):
    outputs = check_outputs(payload, batch)
    inputs = batch["rows"]
    # 两路只读相同匿名资料。模型路仅解析已存在的观察，不访问规则预测或金标。
    with ThreadPoolExecutor(max_workers=2) as pool:
        rule_future = pool.submit(run_rules, inputs)
        model_future = pool.submit(replay_model, inputs, outputs)
        rules, timing = rule_future.result()
        model = model_future.result()
    decisions = []
    for case in cases:
        key = case["id"]
        rule_hit, model_hit = bool(rules[key]), bool(model[key])
        decisions.append({
            "id": key, "group": case["group"], "gold_review": case["review"],
            "rules": rule_hit, "model": model_hit, "parallel_or": rule_hit or model_hit,
            "rule_fields": rules[key], "model_fields": model[key],
        })
    groups = {"all": decisions, **{g: [r for r in decisions if r["group"] == g] for g in GROUPS}}
    metrics = {group: {m: score(rows, m) for m in METHODS} for group, rows in groups.items()}
    # 故意不把读 JSON 当作推理。导入的脱敏模型输出也不证明调用成功或耗时。
    costs = {
        m: {"outbound_requests_this_run": 0,
            "live_model_calls": 0 if m == "rules" else None,
            "live_model_latency_ms": None,
            "rule_local_latency": timing if m == "rules" else None}
        for m in METHODS
    }
    is_fixture = payload["kind"] == EXAMPLE or outputs == check_outputs(read_json(FIXTURE), batch)
    label = "人工模拟模型输出，非真实模型成绩" if is_fixture else "外部脱敏输出回放，来源未经独立验证"
    return {
        "scope": "SC-500 合成样例，按 Listing 计是否需热性能时长人工复核，不是整篇放行判断",
        "mode": "offline", "model_origin": EXAMPLE if is_fixture else EXTERNAL,
        "notice": label + "；未请求模型，不代表线上准确率、真实耗时或合规结论。",
        "n": len(decisions), "input_sha256": batch["input_sha256"], "gold_sha256": digest(cases),
        "output_sha256": digest(outputs),
        "rule_sources_sha256": {Path(m.__file__).name: hashlib.sha256(Path(m.__file__).read_text(encoding="utf-8").encode()).hexdigest()
                                for m in (agent_audit, thermal_claims)},
        "metrics": metrics, "costs": costs, "decisions": decisions,
    }


def describe(report):
    print(report["scope"])
    print(report["notice"])
    print("判定：任一热性能发现需要人工复核即记为拦；并行组合取两路并集，每条只计一次。")
    for group, name in (("all", "全部"), ("core", "基础"), ("boundary", "边界")):
        print(f"\n{name} | 误拦 FP/无需复核 | 漏拦 FN/应复核 | 真实模型调用数 | 真实模型延迟")
        for method, label in zip(METHODS, ("规则实跑", "模型回放", "并行取并集")):
            result = report["metrics"][group][method]
            fp, fn = result["false_block"], result["miss"]
            print(f"{label} | {fp['count']}/{fp['denominator']} | {fn['count']}/{fn['denominator']} | "
                  + ("0 | 不适用" if method == "rules" else "未测 | 未测"))
    print("\n全部样例的差错定位：")
    for label, result in report["metrics"]["all"].items():
        print(f"{label}: 误拦 {', '.join(result['false_block']['ids']) or '无'}；"
              f"漏拦 {', '.join(result['miss']['ids']) or '无'}")
    local = report["costs"]["rules"]["rule_local_latency"]
    print(f"\n本次三路外部请求均为 0；仅本机规则实跑 n={local['n']}，"
          f"p50={local['p50_ms']} ms，p95={local['p95_ms']} ms。不是模型或端到端耗时。")
    print("匿名输入 SHA-256:", report["input_sha256"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-output", type=Path, default=FIXTURE, help="脱敏观察 JSON；默认使用人工模拟的模型输出")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--json", action="store_true", help="输出可复核的逐条归因与汇总 JSON")
    modes.add_argument("--inputs", action="store_true", help="仅输出去掉金标、理由的匿名输入 JSON")
    args = parser.parse_args()
    try:
        cases = load_cases()
        batch = blind_batch(cases)
        if args.inputs:
            print(json.dumps(batch, ensure_ascii=False, indent=2))
            return
        report = evaluate(cases, batch, read_json(args.model_output))
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            describe(report)
    except InputError as exc:
        parser.error(str(exc))
    except (ValueError, OSError, RecursionError):
        parser.error("无法读取或解析本地 UTF-8 JSON；未生成分数。")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
