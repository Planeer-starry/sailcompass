#!/usr/bin/env bash
# M27 验收脚本：OpenAPI 重导出与 schema 检查（R6「task 详情 schema 含 compliance_review」/
# C-OPENAPI-SCHEMA@1）。
#
# 先按契约原样执行 python scripts/export_openapi.py（仓库根转发脚本，实现在
# backend/scripts/，重写 docs/api/openapi.json，禁止手动改 JSON），再校验产物：
# paths 数量与重导出前一致（M27 无新端点）且 TaskDetailData 含 compliance_review。
set -u

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
VERIFY_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT" || exit 1

OPENAPI="$ROOT/docs/api/openapi.json"
BASE_PATHS=$(python -c "
import json, sys
try:
    d = json.load(open(r'$OPENAPI', encoding='utf-8'))
    print(len(d.get('paths') or {}))
except Exception as exc:
    print('ERR', exc)
")
if [ "${BASE_PATHS%% *}" = "ERR" ]; then
  echo "CHECK C-OPENAPI-SCHEMA@1 baseline-readable: FAIL — 无法读取现有 openapi.json: $BASE_PATHS"
  echo "check-openapi VERDICT: FAIL — 0 passed, 1 failed"
  exit 1
fi
echo "== 重导出前基线：paths=$BASE_PATHS =="

echo "== 重导出 OpenAPI：python scripts/export_openapi.py =="
if ! python scripts/export_openapi.py; then
  echo "CHECK C-OPENAPI-SCHEMA@1 export: FAIL — export_openapi.py 非零退出（导出失败即验收失败，不手动改 JSON）"
  echo "check-openapi VERDICT: FAIL — 0 passed, 1 failed"
  exit 1
fi

python "$VERIFY_DIR/check_openapi_impl.py" "$OPENAPI" "$BASE_PATHS"
exit $?