"""校验 docs/api/openapi.json（C-OPENAPI@1 / R5），由 check_openapi.sh 在重导出后调用。

覆盖验收点：
- paths 数量与重导出前一致（M28 无新端点）
- paths 数量等于当前基线 80（M27 后基线；变化须人工对照契约判定）
- TaskDetailOut.properties.task $ref 指向 TaskDetailData（引用链不变）
- TaskDetailData.properties.sections.description 存在，且同时提及 v2 四段与 v1 quality
  （契约要求说明更新；具体措辞由 T3 交付，此处检查关键词齐备）

用法：python check_openapi_impl.py [openapi.json 路径] [重导出前 paths 数]。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VERIFY_DIR = Path(__file__).resolve().parent
ROOT = VERIFY_DIR.parents[3]

BASELINE_PATHS = 80  # M27 后当前分支基线；M28 契约要求保持不变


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
        print(f"CHECK C-OPENAPI@1 file-readable: FAIL — 无法读取 {path}: {exc}")
        print("check-openapi VERDICT: FAIL — 0 passed, 1 failed")
        return 1

    paths = schema.get("paths") or {}
    check(
        "C-OPENAPI@1",
        "paths-unchanged",
        len(paths) == base_paths,
        f"重导出后 paths={len(paths)}，重导出前={base_paths}（契约要求不变）",
    )
    check(
        "C-OPENAPI@1",
        "paths-baseline-80",
        len(paths) == BASELINE_PATHS,
        f"paths={len(paths)}（M27 后基线 {BASELINE_PATHS}；若不等须人工对照契约确认端点变化）",
    )

    schemas = (schema.get("components") or {}).get("schemas") or {}
    detail_out = schemas.get("TaskDetailOut") or {}
    # 引用链取 $ref：直接 $ref（本项目 FastAPI/Pydantic 实际输出）或 allOf[0].$ref 两种结构均兼容
    task_prop = (detail_out.get("properties") or {}).get("task") or {}
    ref = str(task_prop.get("$ref") or "")
    if not ref:
        all_of = task_prop.get("allOf") or []
        if all_of:
            ref = str((all_of[0] or {}).get("$ref") or "")
    check(
        "C-OPENAPI@1",
        "taskdetailout-ref-taskdetaildata",
        "TaskDetailData" in str(ref),
        f"TaskDetailOut.properties.task.$ref={ref!r}",
    )

    detail_data = schemas.get("TaskDetailData") or {}
    sections_prop = (detail_data.get("properties") or {}).get("sections") or {}
    desc = str(sections_prop.get("description") or "")
    keywords = ("product", "insight", "listing", "compliance", "quality")
    missing = [k for k in keywords if k not in desc]
    check(
        "C-OPENAPI@1",
        "sections-description-present",
        bool(desc.strip()),
        f"TaskDetailData.properties.sections.description 非空={bool(desc.strip())}"
        f"（M28 前该字段无 description，重导出后必须新增说明）",
    )
    check(
        "C-OPENAPI@1",
        "sections-description-covers-v2-and-v1",
        not missing,
        "说明同时提及 v2 四段与 v1 quality"
        if not missing
        else f"说明缺少关键词: {missing}，当前 description={desc!r}",
    )

    verdict = "PASS" if not failures else "FAIL"
    print(f"check-openapi VERDICT: {verdict} — {passes} passed, {len(failures)} failed")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())