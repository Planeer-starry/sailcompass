#!/usr/bin/env bash
# M28 验收一键编排（T5 执行）：按 R5 验收顺序运行全部脚本并汇总判定。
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

run "1/4 全量 pytest（R5：基线 1003 全绿 + 适配与新增 ≥12，须 0 failed）" bash "$VERIFY_DIR/run_pytest.sh"
run "2/4 演示模式 v2 四段链（R5：创建→done→sections 四段→progress=4→compliance 含质检结论→导出选 quality 400）" python "$VERIFY_DIR/demo_v2_four_stage_flow.py"
run "3/4 v1 对照链（R5：quality 段正常、progress=4、导出/重试正常）" python "$VERIFY_DIR/v1_control_flow_check.py"
run "4/4 OpenAPI 重导出与 schema 检查（R5：sections 说明更新、paths 不变）" bash "$VERIFY_DIR/check_openapi.sh"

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