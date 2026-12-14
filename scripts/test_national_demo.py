"""Hermetic CLI regression tests. No backend, sockets or third-party packages needed."""
import argparse
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

if __package__:
    from . import national_demo as demo
else:
    import national_demo as demo


def response(data, status=200, mime="application/json"):
    res = Mock(status=status)
    res.headers.get_content_type.return_value = mime
    res.read.return_value = data if isinstance(data, bytes) else json.dumps(data).encode()
    return res


def preflight():
    ai = dict.fromkeys(("text", "image", "vision"), False)
    models = {k: {"configured": False, "provider": "private-fixture"} for k in ai}
    return [
        {"ok": True, "mode": {"demo": True, "source": "auto"}, "models": models},
        {"user": None, "ai": ai},
        {"mode": {"demo": True, "source": "forced"}},
    ]


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.api = demo.LocalAPI(8123, 5173)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "含空格 备份"
        fake = patch.object(demo, "HTTPConnection")
        self.connect = fake.start()
        self.addCleanup(fake.stop)
        self.conn = self.connect.return_value

    def test_no_hosts_external_paths_or_invalid_ports(self):
        for value in ("http://example.invalid", "localhost", "0", "65536"):
            with self.subTest(value=value), self.assertRaises((ValueError, argparse.ArgumentTypeError)):
                demo.port(value)
        for name in (r"\\server\share", "//server/share"):
            with self.assertRaises(argparse.ArgumentTypeError):
                demo.local_dir(name)
        self.assertEqual(demo.port("8090"), 8090)

    def test_no_post_on_unsafe_or_missing_preflight(self):
        for idx, key, value in [
            (0, "mode", {"demo": False}), (0, "mode", {"demo": "true"}),
            (0, "models", {"text": {"configured": True}}),
            (1, "user", {"role": "user"}), (1, "ai", {"text": True}),
            (2, "mode", {"demo": True, "source": "auto"}),
        ]:
            checks = preflight()
            checks[idx][key] = value
            self.conn.getresponse.side_effect = list(map(response, checks))
            with self.subTest(key=key, value=value), self.assertRaises(demo.DemoError):
                self.api.preflight()
            with self.assertRaises(demo.DemoError):
                self.api.create()
        self.assertTrue(all(call.args[0] == "GET" for call in self.conn.request.call_args_list))

    def test_probe_unforced_then_force_anonymous_and_no_401_retry(self):
        self.conn.getresponse.side_effect = [*map(response, preflight()), response({}, 401)]
        self.api.preflight()
        with self.assertRaisesRegex(demo.DemoError, "授权"):
            self.api.create()
        self.assertEqual(self.conn.request.call_count, 4)
        for index, call in enumerate(self.conn.request.call_args_list):
            method, path, _, headers = call.args
            self.assertEqual(headers.get("X-Force-Mode"), None if index < 2 else "demo")
            self.assertFalse({"Authorization", "Cookie", "X-App-Key"} & headers.keys())
            self.assertEqual(method, "POST" if index == 3 else "GET")
            self.assertTrue(path.startswith("/api/v1/"))
        self.connect.assert_called_with("127.0.0.1", 8123, timeout=15)

    def test_read_only_mode_cannot_write(self):
        self.conn.getresponse.side_effect = list(map(response, preflight()))
        self.api.preflight(read_only=True)
        for method in ("PATCH", "POST", "DELETE"):
            with self.assertRaises(demo.DemoError):
                self.api.request("tasks", method)
        self.assertEqual(self.conn.request.call_count, 3)

    def test_redirect_not_followed_and_server_data_not_printed(self):
        self.conn.getresponse.return_value = response({"private-fixture": True}, 307)
        output = io.StringIO()
        with redirect_stderr(output), redirect_stdout(output):
            self.assertEqual(demo.main(["--out", str(self.root)]), 1)
        self.assertIn("跳转", output.getvalue())
        self.assertNotIn("private-fixture", output.getvalue())
        self.assertFalse(self.root.exists())
        self.assertEqual(self.conn.request.call_count, 1)

    def test_saved_task_id_is_a_hex_identifier_only(self):
        with self.assertRaises(demo.DemoError):
            self.api.inspect("unexpected/id")
        self.connect.assert_not_called()

    def test_422_must_be_the_matching_gate(self):
        self.api.ready = True
        for code, count in (("VALIDATION_ERROR", 5), ("COMPLIANCE_PENDING", 4)):
            self.conn.getresponse.return_value = response({"error": {"code": code, "details": {"pending": count}}}, 422)
            with self.assertRaises(demo.DemoError):
                self.api.expect_block("tasks/test", 5)
        self.conn.getresponse.return_value = response({"error": {"code": "COMPLIANCE_PENDING", "details": {"pending": 1}}}, 422)
        self.assertEqual(self.api.expect_block("tasks/test", 1, explicit=True)["pending"], 1)
        self.assertEqual(json.loads(self.conn.request.call_args.args[2])["versions"], {"listing": 1})

    def test_duplicate_or_different_sample_never_modified(self):
        original = {"task_id": "a" * 32, "fingerprint": "same"}
        for second in (original, {"task_id": "b" * 32, "fingerprint": "changed"}):
            with self.assertRaises(demo.DemoError):
                self.api.simulate(original, second, ["key"])
        self.connect.assert_not_called()

    def test_wrong_mime_incomplete_pdf_or_markdown_rejected(self):
        self.api.ready = True
        for fmt, body, mime in [("pdf", b"not PDF", "text/html"), ("pdf", b"%PDF-1.7", "application/pdf"),
                                ("md", b"# SC-500", "text/markdown")]:
            self.conn.getresponse.return_value = response(body, mime=mime)
            with self.assertRaises(demo.DemoError):
                self.api.export("a" * 32, fmt)
            self.assertEqual(json.loads(self.conn.request.call_args.args[2])["sections"], demo.SECTIONS)

    def test_no_success_directory_if_second_download_fails(self):
        api = Mock()
        first = {"task_id": "a" * 32, "pending": 5}
        second = {"task_id": "b" * 32}
        api.create.side_effect = [(first, []), (second, [])]
        api.simulate.return_value = (second, {})
        api.export.side_effect = [b"unit-test", demo.DemoError("stop")]
        with self.assertRaises(demo.DemoError):
            demo.generate(api, self.root)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_changed_backup_stops_before_reading_tasks(self):
        self.root.mkdir()
        content = b"unit-test"
        record = {"exports": {"SC-500-demo.md": {"http": 200, **demo.receipt(content)}}}
        (self.root / "evidence.json").write_text(json.dumps(record), encoding="utf-8")
        (self.root / "SC-500-demo.md").write_bytes(content.upper())
        with self.assertRaisesRegex(demo.DemoError, "SHA-256"):
            demo.verify(self.api, self.root)
        self.connect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
