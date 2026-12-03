#!/usr/bin/env bash
# M24a 验收一键编排（T6 执行）：按 R5 验收顺序运行全部脚本并汇总判定。
#
# 任何一步 VERDICT: FAIL 都会使总判定为 FAIL；结构检查（contract_checks.sh）
# 放最后，其 FAIL 需对照 design.md §2.2 判定是实现缺失还是 grep 误报。
set -u

VERIFY_DIR="$(cd "$(dirname "$0")" && pwd)"
overall=0

run() { # run <步骤描述> <命令...>
  echo ""
  echo "===== $1 ====="
  shift
  "$@"
  rc=$?
  if [ "$rc" -ne 0 ]; then
    overall=1
    echo "----- 步骤失败（退出码 $rc）-----"
  fi
  return 0
}

run "1/5 全量 pytest（R5：基线 824 + 新增 ≥15，须 0 failed）" bash "$VERIFY_DIR/run_pytest.sh"
run "2/5 演示模式 v2 全流程（R5：workflow_version=2、五段有内容、product ≥300 字符）" python "$VERIFY_DIR/demo_v2_flow.py"
run "3/5 旧任务降级构造（R5：v1 任务四段旧流程正常读）" python "$VERIFY_DIR/seed_v1_task.py"
run "4/5 v2 断点重试（R5：从 listing 重试后 product/insight 保留）" python "$VERIFY_DIR/retry_v2_breakpoint.py"
run "5/5 OpenAPI 重导出与 schema 检查（C-OPENAPI-SCHEMA@1）" bash "$VERIFY_DIR/check_openapi.sh"

echo ""
echo "===== 结构性契约检查 contract_checks.sh ====="
bash "$VERIFY_DIR/contract_checks.sh"
if [ $? -ne 0 ]; then
  overall=1
fi

if [ "$overall" -eq 0 ]; then
  echo ""
  echo "run-all VERDICT: PASS — 全部验收步骤通过"
else
  echo ""
  echo "run-all VERDICT: FAIL — 存在失败步骤，详见上方各步骤 VERDICT 与 CHECK 行"
fi
exit "$overall"