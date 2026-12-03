#!/usr/bin/env bash
# M24a 验收脚本：OpenAPI 重导出与 schema 检查（R5「openapi 重导出」/ C-OPENAPI-SCHEMA@1）。
#
# 先按契约原样执行 python scripts/export_openapi.py（仓库根转发脚本，实现在
# backend/scripts/，重写 docs/api/openapi.json，禁止手动改 JSON），再校验产物。
set -u

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
VERIFY_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT" || exit 1

echo "== 重导出 OpenAPI：python scripts/export_openapi.py =="
if ! python scripts/export_openapi.py; then
  echo "CHECK C-OPENAPI-SCHEMA@1 export: FAIL — export_openapi.py 非零退出（导出失败即验收失败，不手动改 JSON）"
  echo "check-openapi VERDICT: FAIL — 0 passed, 1 failed"
  exit 1
fi

python "$VERIFY_DIR/check_openapi_impl.py" "$ROOT/docs/api/openapi.json"
exit $?