import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().with_name("finals_bundle.py")


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.root = self.base / "source"
        for name in (
            "frontend/src/data/reportWorkflow.ts", "backend/requirements.txt",
            "docs/finals/线下评分对照.md", ".env", ".env.example", "backend/data/live.db",
            "frontend/generated/private.png", "frontend/node_modules/nope.js",
            "docs/codearts-log/example.md",
        ):
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text("test input", encoding="utf-8")

    def invoke(self, *args: str):
        return subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPT), "--root", str(self.root), *args],
            check=False, capture_output=True, text=True, encoding="utf-8",
        )

    def test_missing_and_no_overwrite(self):
        out = self.base / "entry.zip"
        bad = self.invoke("--out", str(out))
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("缺少", bad.stderr)
        self.assertFalse(out.exists())
        out.write_bytes(b"previous handoff")
        bad = self.invoke("--out", str(out), "--draft")
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(out.read_bytes(), b"previous handoff")

    def test_draft_preserves_frontend_catalog_excludes_runtime(self):
        out = self.base / "draft.zip"
        result = self.invoke("--out", str(out), "--draft")
        self.assertEqual(result.returncode, 0, result.stderr)
        with ZipFile(out) as z:
            self.assertIsNone(z.testzip())
            self.assertIn("project/frontend/src/data/reportWorkflow.ts", z.namelist())
            self.assertIn("project/.env.example", z.namelist())
            self.assertFalse(any(x in name for name in z.namelist() for x in
                                 ("/live.db", "/generated/", "node_modules", "codearts-log")
                                 ))
            self.assertNotIn("project/.env", z.namelist())
            manifest = json.loads(z.read("readme/材料清单.json"))
            self.assertEqual(len(manifest["missing_materials"]), 3)
            self.assertTrue(all(len(e["sha256"]) == 64 for e in manifest["entries"]))

    def test_supplied_materials_are_included_and_remain_unchanged(self):
        ppt = self.base / "presentation.pdf"
        ppt.write_bytes(b"%PDF-1.7\nfixture")
        video = self.base / "recording.mp4"
        video.write_bytes(b"\x00\x00\x00\x18ftypisomfixture")
        proof = self.base / "redacted"
        proof.mkdir()
        artifact = proof / "process.txt"
        artifact.write_text("test fixture, not CodeArts evidence", encoding="utf-8")
        out = self.base / "assembled.zip"
        result = self.invoke("--out", str(out), "--ppt", str(ppt), "--video", str(video),
                             "--codearts-proof", str(proof))
        self.assertEqual(result.returncode, 0, result.stderr)
        with ZipFile(out) as z:
            self.assertEqual(z.read("ppt/presentation.pdf"), ppt.read_bytes())
            self.assertEqual(z.read("video/recording.mp4"), video.read_bytes())
            self.assertEqual(z.read("codearts_proof/process.txt"), artifact.read_bytes())
            self.assertEqual(json.loads(z.read("readme/材料清单.json"))["missing_materials"], [])

    def test_placeholders_do_not_count_as_codearts_evidence(self):
        ppt = self.base / "presentation.pdf"
        ppt.write_bytes(b"%PDF-1.7\nfixture")
        video = self.base / "recording.mp4"
        video.write_bytes(b"\x00\x00\x00\x18ftypisomfixture")
        proof = self.base / "empty-proof"
        proof.mkdir()
        (proof / "README.md").write_text("placeholder", encoding="utf-8")
        out = self.base / "missing-proof.zip"
        result = self.invoke("--out", str(out), "--ppt", str(ppt), "--video", str(video),
                             "--codearts-proof", str(proof))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("占位不算证据", result.stderr)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
