"""Benchmark 数据与评分的确定性单元测试（不调用模型）。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

from evals.benchmark import prf  # noqa: E402


def test_dataset_has_30_labelled_cases_with_fixed_taxonomy():
    data = json.loads((ROOT / "evals" / "benchmark_dataset.json").read_text(encoding="utf-8"))
    cases = data["cases"]
    assert len(cases) == 30
    assert len({c["id"] for c in cases}) == 30
    cats = {c["category"] for c in cases}
    assert len(cats) == 10 and "clean" in cats
    assert sum(1 for c in cases if c["labels"]["clean"]) == 3
    for c in cases:
        assert set(c["labels"]["issues"]) <= set(data["issue_taxonomy"])
        assert (len(c["labels"]["issues"]) == 0) == c["labels"]["clean"]


def test_prf_metrics_and_null_on_empty():
    recs = [{"labels": ["a"], "predicted": ["a"]}, {"labels": ["b"], "predicted": []},
            {"labels": [], "predicted": ["c"]}]
    m = prf(recs)
    assert m["tp"] == 1 and m["fn"] == 1 and m["fp"] == 1
    assert abs(m["precision"] - 0.5) < 1e-9 and abs(m["recall"] - 0.5) < 1e-9
    empty = prf([])
    assert empty["precision"] is None and empty["recall"] is None


def test_v2_uses_initial_c_for_risk_detection():
    import json as _json
    v2 = _json.loads((ROOT / "evals" / "results" / "v2_experiment1_risk_detection.json").read_text(encoding="utf-8"))
    assert v2["metrics"]["C"]["tp"] == 18 and v2["metrics"]["C"]["f1"] > 0.6
    assert abs(v2["old_C_final_scoring"]["f1"] - 0.38596491228070173) < 1e-9
