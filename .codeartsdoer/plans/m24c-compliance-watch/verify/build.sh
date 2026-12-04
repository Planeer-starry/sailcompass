#!/usr/bin/env bash
# M24c 验证准备（T6）：build.sh —— 轻量编译检查（编译门）
# 范围：py_compile 编译 T1–T5 全部后端改动文件（task.md write_set 逐一列举）。
# 不改源码、不跑测试套件。输出机器可读判定行：BUILD: SUCCESS / BUILD: FAILURE — <error-summary>
set -u

VERIFY_DIR="$(cd "$(dirname "$0")" && pwd)"
# verify → m24c-compliance-watch → plans → .codeartsdoer → 项目根（4 层）
PROJECT_ROOT="$(cd "$VERIFY_DIR/../../../.." && pwd)"
cd "$PROJECT_ROOT" || { echo "BUILD: FAILURE — cannot locate project root from $VERIFY_DIR"; exit 1; }

# T1–T5 write_set 全量清单（task.md 各任务 Write_set 逐项汇总）
FILES=(
  "backend/app/storage/models.py"
  "backend/app/storage/repository.py"
  "backend/app/compliance_sources.py"
  "backend/app/domain/compliance_watch.py"
  "backend/app/domain/skills_lifecycle.py"
  "scripts/gen_skills_manifest.py"
  "backend/app/api/v1/compliance_watch_v1.py"
  "backend/app/api/v1/skill_lifecycle.py"
  "backend/app/api/v1/skills.py"
  "backend/app/api/v1/skill_imports.py"
  "backend/app/api/v1/__init__.py"
  "backend/tests/api/test_v1_m24c_watch.py"
  "backend/tests/api/test_v1_m24c_lifecycle.py"
  "backend/tests/api/test_v1_m17_skills.py"
  "backend/tests/api/test_v1_m18_skill_imports.py"
)

MISSING=()
FAILED=()
for f in "${FILES[@]}"; do
  if [ ! -f "$f" ]; then
    MISSING+=("$f")
    echo "COMPILE SKIP (missing): $f"
    continue
  fi
  if python -m py_compile "$f"; then
    echo "COMPILE OK: $f"
  else
    FAILED+=("$f")
    echo "COMPILE FAIL: $f"
  fi
done

if [ "${#MISSING[@]}" -gt 0 ]; then
  echo "BUILD: FAILURE — missing files: ${MISSING[*]}"
  exit 1
fi
if [ "${#FAILED[@]}" -gt 0 ]; then
  echo "BUILD: FAILURE — py_compile errors in: ${FAILED[*]}"
  exit 1
fi
echo "BUILD: SUCCESS"
exit 0