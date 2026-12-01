"""Throttled report preview snapshots shared by API workers through the repository."""
import json
import re
import time
from contextlib import contextmanager

from ..agents.pipeline_agents import _fix_row
from ..storage.llm_trace import llm_scope
from .compliance import compliance_markdown

PREVIEW_KEY = "_report_preview"
PREVIEW_LIMIT = 64_000
FLUSH_SECONDS = 0.20
_ARRAY_PREFIX = re.compile(r"\s*(?:```(?:json)?\s*)?\[", re.IGNORECASE)


class ReportPreview:
    def __init__(self, repository, task_id: str, run_id: str, section: str):
        self.repository = repository
        self.task_id = task_id
        self.run_id = run_id
        self.section = section
        self.text = ""
        self.sent = 0
        self.last = 0.0
        self.pending = ""
        self.array_started = False
        self.array_finished = False
        self.rows: list[dict] = []
        self.decoder = json.JSONDecoder()

    def append(self, text: str) -> None:
        if self.section == "compliance":
            self._append_compliance(text)
        else:
            self.text = (self.text + text)[:PREVIEW_LIMIT]
        if time.monotonic() - self.last >= FLUSH_SECONDS:
            self.flush()

    def _append_compliance(self, text: str) -> None:
        if self.array_finished or len(self.text) >= PREVIEW_LIMIT:
            return
        self.pending += text
        if not self.array_started:
            prefix = _ARRAY_PREFIX.match(self.pending)
            if not prefix:
                if len(self.pending) > PREVIEW_LIMIT:
                    self.array_finished = True
                    self.pending = ""
                return
            self.pending = self.pending[prefix.end():]
            self.array_started = True
        while self.pending:
            self.pending = self.pending.lstrip(" \r\n\t,")
            if self.pending.startswith("]"):
                self.array_finished = True
                self.pending = ""
                break
            try:
                item, end = self.decoder.raw_decode(self.pending)
            except ValueError:
                if len(self.pending) > PREVIEW_LIMIT:
                    self.array_finished = True
                    self.pending = ""
                break
            self.pending = self.pending[end:]
            if isinstance(item, dict):
                self.rows.append(dict(_fix_row(item), action_status="待处理"))
        if self.rows:
            self.text = compliance_markdown(self.rows)[:PREVIEW_LIMIT]

    def flush(self) -> None:
        if self.sent == len(self.text):
            return
        self.repository.append_result(self.task_id, **{PREVIEW_KEY: {
            "run_id": self.run_id, "section": self.section, "text": self.text,
        }})
        self.sent = len(self.text)
        self.last = time.monotonic()

    @contextmanager
    def capture(self):
        with llm_scope(self.task_id, self.section, self.append):
            try:
                yield
            finally:
                self.flush()
