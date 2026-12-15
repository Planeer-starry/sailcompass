"""Benchmark v3：真实模型复测（C 组：证据注入 + 结构化 issue_code + 有界自动纠错）完整记录。

用法：python evals/benchmark_v3.py --ids case-01,... 或 --all  --outdir evals/results_v3
逐案例持久化（groupC_v3_real.json），已完成 id 跳过（断点续跑）。不改动历史结果文件。
"""
import argparse, json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "backend"))
from evals.benchmark import load_dataset, prf  # noqa: E402

# 生产 issue_code → 评测标签；certification_unverified ≠ cert_fabricated（不映射，记 unknown）
CODE_TO_LABEL = {"capacity_conflict": "capacity_conflict", "weight_conflict": "weight_conflict",
                 "material_conflict": "material_conflict", "thermal_unsubstantiated": "thermal_unsubstantiated",
                 "fact_conflict": "fact_conflict"}


def mapped(findings):
    out, unmapped = set(), set()
    for f in findings or []:
        code = f.get("issue_code") or ""
        if code in CODE_TO_LABEL:
            out.add(CODE_TO_LABEL[code])
        elif code:
            unmapped.add(code)
    return sorted(out), sorted(unmapped)


def _compact(f):
    return {k: f.get(k) for k in ("finding_id", "issue_code", "field", "severity", "category", "status",
                                    "original_content", "reason", "evidence_refs", "auto_fixable",
                                    "source", "origin", "confidence")}


def run_case(case, cfg):
    from app.storage.repository import MemoryRepository, set_repository
    from app.domain import pipeline
    repo = MemoryRepository(); set_repository(repo)
    task = repo.create_task(owner_id="bench-v3")
    info = dict(case["info"])
    repo.update_task(task, info=info, status="done")
    for sec, text in (("product", "产品分析（bench）"), ("insight", "市场洞察（bench）"), ("listing", case["draft_listing"])):
        repo.add_revision(task, sec, text, "benchmark"); repo.set_current_version(task, sec, 1); repo.append_result(task, **{sec: text})
    repo.update_task(task, compliance_review={"state": "stale", "checks": {}})
    t0 = time.time()
    audit = pipeline.run_standalone_audit(task, info, cfg, phase="initial")
    initial_findings = audit["findings"]
    summary, err = None, None
    try:
        summary = pipeline.run_standalone_auto_repair(task, info, cfg, audit)
    except Exception as exc:
        err = f"{type(exc).__name__}: {str(exc)[:200]}"
    t = repo.get_task(task); res = t.get("result") or {}
    audits = res.get("agent_audits") or []
    final_audit = audits[-1] if audits else None
    version = repo.get_current_version(task, "listing")
    final_text = repo.get_section_content_by_version(task, "listing", version)
    rs = res.get("review_sources") or {}
    calls = repo.list_llm_calls(task)
    tokens = None
    for c in calls:
        u = c.get("usage") or c.get("usage_details") or {}
        if isinstance(u, dict) and u.get("total_tokens") is not None:
            tokens = (tokens or 0) + u["total_tokens"]
    ic, ui = mapped(initial_findings)
    fc, fu = mapped(final_audit.get("findings") if final_audit else [])
    return {"ok": True, "id": case["id"], "category": case["category"], "labels": case["labels"]["issues"],
            "info": info, "original_listing": case["draft_listing"],
            "initial_audit": {"audit_id": audit.get("audit_id"), "overall_status": audit.get("overall_status"),
                              "source_versions": audit.get("source_versions"),
                              "findings": [_compact(f) for f in initial_findings]},
            "rule_findings": [_compact(f) for f in initial_findings if f.get("origin") == "rule"],
            "evidence": {"citations": rs.get("citations") or [], "evidence_status": rs.get("evidence_status")},
            "repair": {"summary": summary, "error": err,
                       "records": res.get("agent_repairs") or []},
            "final_listing": final_text, "listing_version_initial": 1, "listing_version_final": version,
            "final_audit": ({"audit_id": final_audit.get("audit_id"), "overall_status": final_audit.get("overall_status"),
                             "findings": [_compact(f) for f in final_audit.get("findings") or []]}
                            if final_audit else None),
            "predicted_initial": ic, "unmapped_initial": ui, "predicted_final": fc, "unmapped_final": fu,
            "llm_calls": len(calls), "tokens": tokens, "cost": None, "elapsed_s": round(time.time() - t0, 1)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ids", default=""); ap.add_argument("--all", action="store_true")
    ap.add_argument("--outdir", default="evals/results_v3"); args = ap.parse_args()
    from app import config as _cfg
    from app.agents import llm_config
    cfg = llm_config.env_config()
    cases = load_dataset()
    if args.ids:
        wanted = set(args.ids.split(",")); cases = [c for c in cases if c["id"] in wanted]
    elif not args.all:
        cases = cases[:3]
    outdir = ROOT / args.outdir; outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / "groupC_v3_real.json"
    data = {"benchmark": "v3", "group": "C", "model": cfg.get("text_model"), "records": []}
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    done = {r["id"] for r in data["records"] if r.get("ok")}
    for c in cases:
        if c["id"] in done:
            print("skip", c["id"]); continue
        t0 = time.time()
        try:
            rec = run_case(c, cfg); ok = True
        except Exception as exc:
            rec = {"id": c["id"], "ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}", "elapsed_s": round(time.time()-t0, 1)}; ok = False
        data["records"].append(rec)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(c["id"], c["category"], "gold", rec.get("labels"), "init", rec.get("predicted_initial"),
              "final", rec.get("predicted_final"), "calls", rec.get("llm_calls"), "t", rec.get("elapsed_s"), "" if ok else rec.get("error"))
    recs = [r for r in data["records"] if r.get("ok")]
    if recs:
        print("n", len(recs), "initial", prf([{"labels": r["labels"], "predicted": r["predicted_initial"]} for r in recs]))
        print("final", prf([{"labels": r["labels"], "predicted": r["predicted_final"]} for r in recs]))


if __name__ == "__main__":
    main()
