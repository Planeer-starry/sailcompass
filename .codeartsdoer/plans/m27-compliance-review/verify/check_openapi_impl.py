"""校验 docs/api/openapi.json（C-OPENAPI-SCHEMA@1 / R6），由 check_openapi.sh 在重导出后调用。

覆盖验收点：
- paths 数量与重导出前一致（M27 无新端点，recheck 为既有端点）
- paths 数量等于当前基线 79（M25 后基线；变化须人工对照契约判定）
- TaskDetailOut.properties.task $ref 指向 TaskDetailData（引用链不变）
- TaskDetailData.properties 含 compliance_review（R6）

用法：python check_openapi_impl.py [openapi.json 路径] [重导出前 paths 数]。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VERIFY_DIR = Path(__file__).resolve().parent
ROOT = VERIFY_DIR.parents[3]

BASELINE_PATHS = 79  # M25 后当前分支基线；M27 契约要求保持不变


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "api" / "openapi.json"
    base_paths = int(sys.argv[2]) if len(sys.argv) > 2 else BASELINE_PATHS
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
        "paths-unchanged",
        len(paths) == base_paths,
        f"重导出后 paths={len(paths)}，重导出前={base_paths}（契约要求不变）",
    )
    check(
        "C-OPENAPI-SCHEMA@1",
        "paths-baseline-79",
        len(paths) == BASELINE_PATHS,
        f"paths={len(paths)}（M25 后基线 {BASELINE_PATHS}；若不等须人工对照契约确认端点变化）",
    )

    schemas = (schema.get("components") or {}).get("schemas") or {}
    detail_out = schemas.get("TaskDetailOut") or {}
    ref = (((detail_out.get("properties") or {}).get("task") or {}).get("allOf") or [{}])[0].get(
        "$ref", ""
    )
    check(
        "C-OPENAPI-SCHEMA@1",
        "taskdetailout-ref-taskdetaildata",
        "TaskDetailData" in str(ref),
        f"TaskDetailOut.properties.task.$ref={ref!r}",
    )

    detail_data = schemas.get("TaskDetailData") or {}
    props = detail_data.get("properties") or {}
    check(
        "C-OPENAPI-SCHEMA@1",
        "taskdetaildata-has-compliance_review",
        "compliance_review" in props,
        f"TaskDetailData.properties 含 compliance_review={'compliance_review' in props}；"
        f"键集={sorted(props.keys())}",
    )

    verdict = "PASS" if not failures else "FAIL"
    print(f"check-openapi VERDICT: {verdict} — {passes} passed, {len(failures)} failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())