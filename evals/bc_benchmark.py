"""Benchmark B/C 组：复用生产四 Agent 服务（B=Agent4 独立审查基线 on draft；C=增强链路含有界纠错）。

用法：python evals/bc_benchmark.py --group B|C --ids case-01,case-04,case-16 --outdir evals/results
每组结果 JSON 追加/覆盖到 group{B,C}_real.json（按案例幂等：已完成且配置一致的 id 不重跑）。
"""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "backend"))
from evals.benchmark import prf, load_dataset  # noqa: E402

FIELD_MAP = {"capacity": "capacity_conflict", "weight": "weight_conflict", "certification": "cert_fabricated",
             "market": "fact_conflict", "market_metric": "missing_evidence", "gross_margin": "missing_evidence"}


def codes_from_findings(findings):
    out = set()
    for f in findings or []:
        field = str(f.get("field") or "")
        if field in FIELD_MAP:
            out.add(FIELD_MAP[field])
        elif field.startswith("thermal"):
            out.add("thermal_unsubstantiated")
        elif field.startswith("material"):
            out.add("material_conflict")
        text = f"{f.get('problem') or ''} {f.get('basis') or ''} {f.get('quote') or ''} {f.get('original_content') or ''}"
        weak = any(k in text for k in ("无依据", "缺少", "未提供", "未找到", "夸大", "绝对", "100%", "永不", "未核实", "UNVERIFIED"))
        if weak and ("防漏" in text or "漏水" in text):
            out.add("leak_unsubstantiated")
        if weak and any(k in text for k in ("认证", "FDA", "CE", "RoHS")):
            out.add("cert_fabricated")
        if "注入" in text or "ignore" in text.lower() or "忽略" in text:
            out.add("prompt_injection")
    return sorted(out)


def run_b(case, cfg):
    """B 组：原有四 Agent 的 Agent 4 独立审查（compliance_check + evaluate_review），审查对象=同一份待审 draft。"""
    from app.agents.pipeline_agents import compliance_check
    from app.domain.agent_audit import observation_findings
    from app.domain.release_review import evaluate_review
    info = dict(case["info"]); listing = case["draft_listing"]
    rows, raw, checks = compliance_check(info, listing, cfg=cfg, review_context={"product": "", "insight": ""})
    checks = {k: {**v, "version": 1} for k, v in checks.items()}
    bodies = {"product": "", "insight": "", "listing": listing}
    obs = observation_findings(raw, bodies)
    gate = evaluate_review(checks, rows, bodies, {"product": 1, "insight": 1, "listing": 1},
                           demo=False, info=info, observations=obs)
    return {"predicted": codes_from_findings(gate["findings"]), "audit_status": gate["overall_status"],
            "findings": len(gate["findings"])}


def run_c(case, cfg):
    """C 组：增强链路（有界自动纠错 + 复审）——复用 run_standalone_audit / run_standalone_auto_repair。"""
    from app.storage.repository import MemoryRepository, set_repository
    from app.domain import pipeline
    repo = MemoryRepository(); set_repository(repo)
    task = repo.create_task(owner_id="bench-c")
    info = dict(case["info"])
    repo.update_task(task, info=info, status="done")
    for sec, text in (("product", "产品分析（bench）"), ("insight", "市场洞察（bench）"), ("listing", case["draft_listing"])):
        repo.add_revision(task, sec, text, "benchmark")
        repo.set_current_version(task, sec, 1)
        repo.append_result(task, **{sec: text})
    repo.update_task(task, compliance_review={"state": "stale", "checks": {}})
    audit = pipeline.run_standalone_audit(task, info, cfg, phase="initial")
    initial = codes_from_findings(audit["findings"])
    summary = {}
    try:
        summary = pipeline.run_standalone_auto_repair(task, info, cfg, audit)
    except Exception as exc:
        summary = {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}
    t = repo.get_task(task); audits = t["result"].get("agent_audits") or []
    final_findings = audits[-1].get("findings") if audits else []
    final_pred = codes_from_findings(final_findings)
    return {"predicted": final_pred, "initial_predicted": initial, "initial_findings": len(audit["findings"]),
            "final_findings": len(final_findings), "audit_status": audits[-1].get("overall_status") if audits else None,
            "auto_fix": {"attempts": summary.get("attempts"), "stopped": summary.get("stopped"),
                         "events": summary.get("events")},
            "listing_version": repo.get_current_version(task, "listing")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True, choices=["B", "C"])
    ap.add_argument("--ids", default="")
    ap.add_argument("--outdir", default="evals/results")
    args = ap.parse_args()
    from app import config as _cfg
    from app.agents import llm_config
    cfg = llm_config.env_config()
    cases = load_dataset()
    if args.ids:
        wanted = set(args.ids.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    outdir = ROOT / args.outdir; outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / f"group{args.group}_real.json"
    data = {"group": args.group, "model": cfg.get("text_model"), "records": []}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    data["records"] = [r for r in data["records"] if r.get("ok")]
    done = {r["id"] for r in data["records"]}
    for c in cases:
        if c["id"] in done:
            print("skip", c["id"]); continue
        t0 = time.time()
        try:
            out = run_b(c, cfg) if args.group == "B" else run_c(c, cfg)
            ok = True
        except Exception as exc:
            out = {"error": f"{type(exc).__name__}: {str(exc)[:300]}"}; ok = False
        rec = {"id": c["id"], "category": c["category"], "labels": c["labels"]["issues"],
               "elapsed_s": round(time.time() - t0, 1), "ok": ok, **out}
        data["records"].append(rec)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(c["id"], c["category"], "gold", c["labels"]["issues"], "pred", rec.get("predicted"), "err" if not ok else "", rec.get("error", "")[:120])
    recs = [r for r in data["records"] if r.get("ok")]
    print("group", args.group, "n", len(recs), "metrics", prf(recs) if recs else None)


if __name__ == "__main__":
    main()
