"""校验 docs/api/openapi.json（C-OPENAPI-SCHEMA@1），由 check_openapi.sh 在重导出后调用。

覆盖验收点：
- paths 数量保持 68 不变
- components/schemas 新增六个响应模型
- TaskBriefOut.properties 含 workflow_version（R1：task 响应 schema 包含 workflow_version）

用法：python check_openapi_impl.py [openapi.json 路径]（缺省为仓库内 docs/api/openapi.json）。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VERIFY_DIR = Path(__file__).resolve().parent
ROOT = VERIFY_DIR.parents[3]

EXPECTED_MODELS = (
    "TaskBriefOut",
    "TaskCreateOut",
    "TaskRetryOut",
    "TaskListItemOut",
    "TaskListOut",
    "TaskDetailOut",
)


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "api" / "openapi.json"
    passes = 0
    failures: list[str] = []

    def check(cid: str, clause: str, ok: bool, evidence: str) -> None:
        nonlocal passes
        mark = "PASS" if ok else "FAIL"
        print(f"CHECK {cid} {clause}: {mark} — {evidence}", flush=True)
        if ok:
            passes += 1
        else:
            failures.append(f"{cid} {clause}")

    try:
        schema = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"CHECK C-OPENAPI-SCHEMA@1 file-readable: FAIL — 无法读取 {path}: {exc}")
        print("check-openapi VERDICT: FAIL — 0 passed, 1 failed")
        return 1

    paths = schema.get("paths") or {}
    check(
        "C-OPENAPI-SCHEMA@1",
        "paths-count-68",
        len(paths) == 68,
        f"paths={len(paths)}（契约要求保持 68）",
    )

    schemas = (schema.get("components") or {}).get("schemas") or {}
    missing = [name for name in EXPECTED_MODELS if name not in schemas]
    check(
        "C-OPENAPI-SCHEMA@1",
        "six-new-schemas",
        not missing,
        "六个响应模型齐备" if not missing else f"缺失模型: {missing}",
    )

    brief = schemas.get("TaskBriefOut") or {}
    properties = brief.get("properties") or {}
    check(
        "C-OPENAPI-SCHEMA@1",
        "taskbriefout-has-workflow_version",
        "workflow_version" in properties,
        f"TaskBriefOut.properties 键: {sorted(properties.keys())}",
    )

    verdict = "PASS" if not failures else "FAIL"
    print(f"check-openapi VERDICT: {verdict} — {passes} passed, {len(failures)} failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())