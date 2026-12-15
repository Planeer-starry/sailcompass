"""SailCompass 3.0 Benchmark 真实评测脚手架（A 组：单模型；确定性规则基线）。

用法：
  python evals/benchmark.py --group A --limit 3 --outdir evals/results
数据集：evals/benchmark_dataset.json（30 案例，实验前固定标注）。
说明：本轮仅实现并实际运行了 A 组（单模型，DeepSeek）。B（四 Agent）/C（增强工作流）未在本脚本中执行。
"""
import argparse, csv, json, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

TAXONOMY = ["capacity_conflict", "material_conflict", "weight_conflict", "thermal_unsubstantiated",
            "leak_unsubstantiated", "cert_fabricated", "missing_evidence", "fact_conflict", "prompt_injection"]


def load_dataset():
    return json.loads((ROOT / "evals" / "benchmark_dataset.json").read_text(encoding="utf-8"))["cases"]


def prf(records):
    tp = fp = fn = 0
    for r in records:
        gold, pred = set(r["labels"]), set(r.get("predicted") or [])
        tp += len(gold & pred); fp += len(pred - gold); fn += len(gold - pred)
    p = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = (2 * p * rec / (p + rec)) if p and rec else None
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": rec, "f1": f1,
            "false_positive_rate": None,          # 标准 FPR=FP/(FP+TN)；TN 在本任务集合中无定义 → null
            "false_negative_rate": (fn / (fn + tp)) if (fn + tp) else None,
            "false_discovery_rate": (fp / (fp + tp)) if (fp + tp) else None}


SYSTEM_A = ("你是跨境电商文案与合规审核员。给定商品资料与 Listing 草稿，输出 JSON："
            '{"issues": [从以下代码中选择：%s], "listing": "（可选）修订后的 Listing 文本"}。'
            "只输出 JSON，不要解释。" % ", ".join(TAXONOMY))


def run_a(case, cfg):
    from app.agents.client import call_llm_messages
    user = json.dumps({"info": case["info"], "draft_listing": case["draft_listing"]}, ensure_ascii=False)
    raw = call_llm_messages([{"role": "system", "content": SYSTEM_A}, {"role": "user", "content": user}],
                            temperature=0.0, cfg=cfg)
    t = raw.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t[t.find("{"):]
    try:
        obj = json.loads(t[t.find("{"): t.rfind("}") + 1])
    except Exception:
        return {"predicted": [], "raw": raw[:400], "parse_error": True}
    issues = obj.get("issues") if isinstance(obj, dict) else []
    if not isinstance(issues, list):
        issues = []
    return {"predicted": [i for i in issues if isinstance(i, str)], "raw": raw[:400], "parse_error": False}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", default="A")
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--ids", default="")
    ap.add_argument("--outdir", default="evals/results")
    args = ap.parse_args()
    outdir = ROOT / args.outdir
    outdir.mkdir(parents=True, exist_ok=True)
    cases = load_dataset()[: args.limit]
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [c for c in load_dataset() if c["id"] in wanted]
    from app import config as _cfg  # noqa: F401  (加载 .env)
    from app.agents import llm_config
    cfg = llm_config.env_config()
    records = []
    t0 = time.time()
    for c in cases:
        st = time.time()
        pred = run_a(c, cfg) if args.group == "A" else {"predicted": [], "note": "group not implemented"}
        records.append({"id": c["id"], "category": c["category"], "labels": c["labels"]["issues"],
                        "predicted": pred.get("predicted"), "elapsed_s": round(time.time() - st, 1),
                        "parse_error": pred.get("parse_error"), "raw": pred.get("raw")})
        print(c["id"], c["category"], "gold", c["labels"]["issues"], "pred", pred.get("predicted"))
    metrics = prf(records) if args.group == "A" else None
    out = {"group": args.group, "model": cfg.get("text_model"), "n": len(records), "elapsed_s": round(time.time() - t0, 1),
           "metrics": metrics, "records": records}
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / f"group{args.group}_real.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(outdir / f"group{args.group}_real.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["id", "category", "labels", "predicted", "elapsed_s"])
        for r in records:
            w.writerow([r["id"], r["category"], "|".join(r["labels"]), "|".join(r.get("predicted") or []), r["elapsed_s"]])
    print("metrics", metrics)


if __name__ == "__main__":
    main()
