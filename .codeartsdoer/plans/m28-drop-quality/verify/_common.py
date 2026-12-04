"""M28 验收脚本共享骨架：仓库路径定位、环境隔离、TestClient、判定收集器。

隔离逻辑复制自 backend/tests/conftest.py（顺序不可变）：
先 load_dotenv(项目根/.env)（让 .env 值先注入），再清空外部配置键，
固定 REPOSITORY_BACKEND=memory，之后才 import app —— 否则 app.config 的
load_dotenv 会在 import 时机注入 .env 值，pop 就晚了。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

VERIFY_DIR = Path(__file__).resolve().parent
# verify -> m28-drop-quality -> plans -> .codeartsdoer -> 仓库根
ROOT = VERIFY_DIR.parents[3]
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

_EXTERNAL_ENV_KEYS = (
    "SAILCOMPASS_ADMIN_PASSWORD",
    "SAILCOMPASS_ADMIN_USERNAME",
    "SAILCOMPASS_SESSION_TTL_SECONDS",
    "SAILCOMPASS_COOKIE_SECURE",
    "SAILCOMPASS_LOGIN_MAX_ATTEMPTS",
    "SECURITY_APP_KEY",
    "SECURITY_CORS_ORIGINS",
    "SECURITY_RATE_LIMIT",
    "SECURITY_ALLOW_BROWSER_LLM_CONFIG",
    "COMPLIANCE_RULES_READONLY",
    "API_BASE_URL",
    "API_KEY",
    "MODEL",
    "VISION_BASE_URL",
    "VISION_API_KEY",
    "VISION_MODEL",
    "IMAGE_BASE_URL",
    "IMAGE_API_KEY",
    "IMAGE_MODEL",
    "LLM_IMAGE_HOST_ALLOWLIST",
    "COMPETITOR_HOST_ALLOWLIST",
    "DATABASE_URL",
)
for _key in _EXTERNAL_ENV_KEYS:
    os.environ.pop(_key, None)
os.environ["REPOSITORY_BACKEND"] = "memory"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.storage.repository import (  # noqa: E402
    MemoryRepository,
    get_repository,
    reset_repository,
    set_repository,
)

DEMO_HEADERS = {"X-Force-Mode": "demo"}

# 与 backend/tests/api/test_v1_m8b.py 的 CREATE_BODY 一致：覆盖 builder 所需全部资料键
CREATE_BODY = {
    "product": "316 不锈钢保温杯",
    "selling_points": "保温 12 小时、316 不锈钢内胆",
    "params": "500ml",
    "category": "家居生活",
    "platform": "Amazon",
    "market": "美国",
    "languages": ["English"],
}

# M28 冻结段集（design.md §2.2 C-V2-STAGES@1）
V2_STAGES = ("product", "insight", "listing", "compliance")
V1_SNAPSHOT_SECTIONS = ("insight", "listing", "compliance", "quality")  # = SECTION_NAMES

# R2：demo 规则生成的三检查 status（product=pass、其余 manual_review，不编造 pass）
DEMO_CHECK_STATUS = {
    "product": "pass",
    "insight": "manual_review",
    "listing": "manual_review",
}

REVIEW_SECTIONS = ("product", "insight", "listing")

# C-V2-API@1 冻结的 v2 quality 拒绝文案
EXPORT_QUALITY_MSG = "v2 流程没有 quality 段，无法导出该段落"
SECTION_QUALITY_MSG = "v2 流程没有 quality 段"
# R2/C-V2-STAGES@1 冻结的质检结论小节标题
CONCLUSION_HEADER = "## 质检结论（合规末段核验）"


class Checker:
    """收集 CHECK 判定行并输出 VERDICT；退出码 0=PASS / 1=FAIL，供脚本编排解析。"""

    def __init__(self, label: str):
        self.label = label
        self.passes = 0
        self.failures: list[str] = []

    def check(self, contract_id: str, clause: str, ok: bool, evidence: str) -> None:
        mark = "PASS" if ok else "FAIL"
        print(f"CHECK {contract_id} {clause}: {mark} — {evidence}", flush=True)
        if ok:
            self.passes += 1
        else:
            self.failures.append(f"{contract_id} {clause}")

    def finish(self) -> int:
        verdict = "PASS" if not self.failures else "FAIL"
        print(
            f"{self.label} VERDICT: {verdict} — {self.passes} passed, {len(self.failures)} failed",
            flush=True,
        )
        return 0 if not self.failures else 1


def review_checks_summary(review: dict | None) -> dict:
    """从 compliance_review 提取三段 (status, summary, version) 摘要，供对比。"""
    checks = (review or {}).get("checks") or {}
    return {
        name: {
            "status": (checks.get(name) or {}).get("status"),
            "summary": (checks.get(name) or {}).get("summary"),
            "version": (checks.get(name) or {}).get("version"),
        }
        for name in REVIEW_SECTIONS
    }


def settle_red_yellow_rows(client: TestClient, task_id: str) -> int | None:
    """把详情里全部红/黄合规行置「已确认」，返回最后一次 PATCH 响应的 pending_count。"""
    rows = (client.get(f"/api/v1/tasks/{task_id}").json().get("task") or {}).get(
        "compliance_rows"
    ) or []
    pending = None
    for row in rows:
        if row.get("risk_level") in ("红", "黄"):
            resp = client.patch(
                f"/api/v1/tasks/{task_id}/compliance/{row.get('row_key')}",
                json={"status": "已确认"},
            )
            pending = (resp.json() or {}).get("pending_count")
    return pending