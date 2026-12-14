"""Exercise the packaged CLI without credentials, databases or model providers."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CLI = "scripts/claim_eval/evaluate.py"
SPEC = importlib.util.spec_from_file_location("claim_eval_cli", HERE / "evaluate.py")
evaluation = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(evaluation)


class OfflineComparisonTests(unittest.TestCase):
    def command(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", CLI, *map(str, args)], cwd=ROOT,
            capture_output=True, encoding="utf-8", timeout=30,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        self.assertEqual(result.returncode, 0 if ok else 2, result.stderr)
        return result

    def test_cli_explains_fixture_and_separates_local_timing(self):
        out = self.command().stdout
        self.assertIn("人工模拟模型输出，非真实模型成绩", out)
        self.assertIn("未测 | 未测", out)
        self.assertIn("本次三路外部请求均为 0", out)
        report = json.loads(self.command("--json").stdout)
        self.assertEqual(report["model_origin"], "synthetic_fixture")
        self.assertEqual(report["n"], 32)
        self.assertEqual(report["costs"]["rules"]["rule_local_latency"]["n"], 32)
        for method in ("model", "parallel_or"):
            self.assertIsNone(report["costs"][method]["live_model_calls"])
            self.assertIsNone(report["costs"][method]["live_model_latency_ms"])
            self.assertEqual(report["costs"][method]["outbound_requests_this_run"], 0)

    def test_recompute_counts_and_or_per_listing(self):
        result = json.loads(self.command("--json").stdout)
        rows = result["decisions"]
        self.assertEqual(len({r["id"] for r in rows}), 32)
        for row in rows:
            self.assertEqual(row["parallel_or"], row["rules"] or row["model"])
        for group, denominator in (("all", 16), ("core", 12), ("boundary", 4)):
            subset = [r for r in rows if group == "all" or r["group"] == group]
            for method in ("rules", "model", "parallel_or"):
                counts = result["metrics"][group][method]
                false_blocks = [r["id"] for r in subset if not r["gold_review"] and r[method]]
                misses = [r["id"] for r in subset if r["gold_review"] and not r[method]]
                self.assertEqual(counts["false_block"],
                                 {"count": len(false_blocks), "denominator": denominator, "ids": false_blocks})
                self.assertEqual(counts["miss"],
                                 {"count": len(misses), "denominator": denominator, "ids": misses})
                self.assertEqual(counts["tn"] + counts["tp"] + len(false_blocks) + len(misses), len(subset))

    def test_real_domain_invoked_and_model_does_not_inherit_rule_hits(self):
        cases = evaluation.load_cases()
        domain = evaluation.agent_audit
        with (patch.object(domain, "independent_findings", wraps=domain.independent_findings) as rule,
              patch.object(domain, "observation_findings", wraps=domain.observation_findings) as model,
              patch("socket.socket.connect", side_effect=AssertionError("No network allowed"))):
            result = evaluation.evaluate(cases, evaluation.blind_batch(cases), evaluation.read_json(evaluation.FIXTURE))
        self.assertEqual(rule.call_count, len(cases))
        self.assertEqual(model.call_count, len(cases))
        rows = {r["id"]: r for r in result["decisions"]}
        self.assertTrue(rows["T01"]["rules"])
        self.assertFalse(rows["T01"]["model"])
        self.assertFalse(rows["T02"]["rules"])
        self.assertTrue(rows["T19"]["rules"])  # Generated prose is not proof.

    def test_external_batch_join_by_id_and_independent_outputs(self):
        blind = json.loads(self.command("--inputs").stdout)
        self.assertTrue(all(set(row) == {"id", "info", "bodies"} for row in blind["rows"]))
        payload = {
            "kind": "provided_outputs", "input_sha256": blind["input_sha256"],
            "rows": [{"id": row["id"], "findings": []} for row in reversed(blind["rows"])],
        }
        observation = {
            "source": "listing", "field": "thermal_cold", "category": "FACTUAL",
            "severity": "HIGH", "original_content": "保冷 18 小时",
            "problem": "PRIVATE_SENTINEL", "recommended_fix": "复核来源",
        }
        next(row for row in payload["rows"] if row["id"] == "T01")["findings"] = [observation, observation]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "output.json"
            path.write_text(json.dumps(payload), encoding="utf-8-sig")
            raw = self.command("--model-output", path, "--json").stdout
            self.assertNotIn("PRIVATE_SENTINEL", raw)
            result = json.loads(raw)
            self.assertEqual(result["model_origin"], "provided_outputs")
            self.assertEqual(result["metrics"]["all"]["model"]["tp"], 1)
            self.assertEqual(result["metrics"]["all"]["model"]["miss"]["count"], 15)
            self.assertIsNone(result["costs"]["model"]["live_model_calls"])
            observation["original_content"] = "PRIVATE_SENTINEL 不存在的引文"
            path.write_text(json.dumps(payload), encoding="utf-8")
            rejected = self.command("--model-output", path, ok=False)
            self.assertIn("T01", rejected.stderr)
            self.assertEqual(rejected.stdout, "")
            self.assertNotIn("PRIVATE_SENTINEL", rejected.stderr)

    def test_fail_closed_on_missing_duplicate_unknown_or_mismatched_inputs(self):
        batch = evaluation.blind_batch(evaluation.load_cases())
        payload = evaluation.read_json(evaluation.FIXTURE)
        rows = payload["rows"]
        bad_inputs = [
            {**payload, "rows": rows[:-1]},
            {**payload, "rows": rows + [rows[0]]},
            {**payload, "rows": [*rows[:-1], {"id": "other", "findings": []}]},
            {**payload, "rows": [*rows[:-1], {"id": rows[-1]["id"]}]},
            {**payload, "input_sha256": "stale"},
            {**payload, "kind": "unverified_live_result"},
        ]
        for invalid in bad_inputs:
            with self.assertRaises(evaluation.InputError):
                evaluation.check_outputs(invalid, batch)
        with self.assertRaises(evaluation.InputError):
            json.loads('{"rows": [], "rows": []}', object_pairs_hook=evaluation.unique_keys)

    def test_unrelated_fields_or_injected_origin_are_not_success(self):
        rows = evaluation.blind_batch(evaluation.load_cases())["rows"][:1]
        first = {"source": "listing", "field": "thermal_cold", "category": "QUALITY",
                 "severity": "LOW", "original_content": "保冷 18 小时", "problem": "提示", "recommended_fix": "核对"}
        self.assertEqual(evaluation.replay_model(rows, {"T01": [first]}), {"T01": []})
        for edit in ({"field": "weight"}, {"origin": "rule"}, {"source": "insight"}, {"severity": "OTHER"}):
            with self.assertRaises(evaluation.InputError):
                evaluation.replay_model(rows, {"T01": [{**first, **edit}]})


if __name__ == "__main__":
    unittest.main()
