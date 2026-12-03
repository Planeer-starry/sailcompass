#!/usr/bin/env bash
# M24a 验收脚本：全量 pytest（R5：现有全量测试通过，基线 824 passed，须 0 failed）。
#
# pytest 必须在 backend 目录下执行——pythonpath=["."] 配置在 backend/pyproject.toml。
# 日志落盘 verify/pytest_last_run.log 供交付日志引用。
set -u

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
LOG="$ROOT/.codeartsdoer/plans/m24a-workflow-v2/verify/pytest_last_run.log"

cd "$ROOT/backend" || { echo "BUILD: FAILURE — backend 目录不存在"; exit 1; }

echo "== 全量 pytest：cd backend && python -m pytest tests -q =="
python -m pytest tests -q 2>&1 | tee "$LOG"

python - "$LOG" <<'PYEOF'
import re
import sys

text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
passed = sum(int(x) for x in re.findall(r"(\d+) passed", text))
failed = sum(int(x) for x in re.findall(r"(\d+) failed", text))
errors = sum(int(x) for x in re.findall(r"(\d+) error", text))
ok = failed == 0 and errors == 0 and passed > 0
print(f"PYTEST: {'OK' if ok else 'FAILED'} — passed={passed} failed={failed} errors={errors}")
print(f"BUILD: {'SUCCESS' if ok else 'FAILURE — pytest 全量未全绿'}")
sys.exit(0 if ok else 1)
PYEOF
exit $?