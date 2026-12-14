import unittest

from verify_audit_evidence import compare

CLAIM = "保冷 18 小时"
BASE = "双层隔热"
AMENDED = BASE + "\n" + CLAIM


class AuditEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.detail = {"demo": False, "workflow_version": 2, "status": "done",
                       "sections": {"listing": AMENDED}, "compliance_review": {"state": "current"}}
        self.a = {"audit_id": "a", "phase": "initial", "source_versions": {
            "product": 1, "insight": 1, "listing": 1}, "reviewed_at": 10, "findings": []}
        self.b = {"audit_id": "b", "phase": "human-recheck", "source_versions": {
            "product": 1, "insight": 1, "listing": 2}, "reviewed_at": 15, "findings": [{
                "source": "listing", "origin": "rule", "quote": CLAIM, "requires_human_review": True,
            }]}
        self.evidence = {
            "audits": [self.a, self.b],
            "review": {"audit_id": "b", "demo": False, "overall_status": "NEEDS_REVIEW"},
            "calls": [
                {"section": "compliance", "status": "success", "created_at": 9},
                {"section": "product", "status": "success", "created_at": 11},
                {"section": "compliance", "status": "error", "created_at": 12},
                {"section": "compliance", "status": "success", "created_at": 13},
                {"section": "compliance", "status": "success", "created_at": 16},
            ],
        }
        self.revisions = {"current": AMENDED, "current_version": 2, "history": [{"version": 1, "content": BASE}]}

    def compare(self):
        return compare(self.detail, self.evidence, self.revisions, CLAIM)

    def test_rule_only_is_not_model_success(self):
        result = self.compare()
        self.assertTrue(result["rule_matched"])
        self.assertFalse(result["model_quoted_claim"])
        self.assertEqual(result["same_interval_successful_provider_calls"], 1)
        self.assertNotIn(CLAIM, str(result))

    def test_model_attribution_does_not_require_or_imply_transport_call(self):
        self.evidence["calls"] = []
        self.b["findings"].append({"source": "listing", "origin": "model", "quote": CLAIM})
        result = self.compare()
        self.assertTrue(result["model_quoted_claim"])
        self.assertEqual(result["same_interval_successful_provider_calls"], 0)

    def test_reject_fixture_demo_and_stale(self):
        self.detail["demo"] = True
        with self.assertRaises(ValueError):
            self.compare()
        self.detail["demo"] = False
        self.detail["compliance_review"]["state"] = "stale"
        with self.assertRaises(ValueError):
            self.compare()

    def test_reject_wrong_audit_or_unrelated_revision(self):
        self.evidence["review"]["audit_id"] = "old"
        with self.assertRaises(ValueError):
            self.compare()
        self.evidence["review"]["audit_id"] = "b"
        self.b["source_versions"]["product"] = 2
        with self.assertRaises(ValueError):
            self.compare()

    def test_reject_if_edit_changes_other_content(self):
        self.detail["sections"]["listing"] = "another body\n" + CLAIM
        self.revisions["current"] = self.detail["sections"]["listing"]
        with self.assertRaises(ValueError):
            self.compare()


if __name__ == "__main__":
    unittest.main()
