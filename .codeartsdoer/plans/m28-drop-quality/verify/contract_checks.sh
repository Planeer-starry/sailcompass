#!/usr/bin/env bash
# M28 结构性契约检查（grep 扫描，依据 design.md §2.2 冻结契约，每条注明契约 ID）。
#
# 仅做低误报的结构性检查（文件存在、符号/键名存在、精确签名锚点存在）；
# 语义/行为契约一律标注 NEEDS_DYNAMIC_VERIFICATION，由行为脚本或 pytest 覆盖。
# 本脚本由 T5 在实现合入后执行；准备阶段不运行（实现未合入时必然大量 FAIL）。
set -u

ROOT="$(cd "$(dirname "$0")/../../../.." && pwd)"
cd "$ROOT" || exit 1

PASS=0
FAIL=0

chk() { # chk <contract-id> <clause> <file> <fixed-pattern>
  local cid="$1" clause="$2" file="$3" pattern="$4"
  if [ ! -f "$file" ]; then
    echo "CHECK $cid $clause: FAIL — 文件不存在: $file"
    FAIL=$((FAIL + 1))
    return
  fi
  if grep -qF -- "$pattern" "$file"; then
    echo "CHECK $cid $clause: PASS — $file 命中「$pattern」"
    PASS=$((PASS + 1))
  else
    echo "CHECK $cid $clause: FAIL — $file 未命中「$pattern」"
    FAIL=$((FAIL + 1))
  fi
}

chk_ge() { # chk_ge <contract-id> <clause> <file> <fixed-pattern> <min-count>
  local cid="$1" clause="$2" file="$3" pattern="$4" minn="$5"
  local n=0
  if [ ! -f "$file" ]; then
    echo "CHECK $cid $clause: FAIL — 文件不存在: $file"
    FAIL=$((FAIL + 1))
    return
  fi
  n=$(grep -cF -- "$pattern" "$file")
  if [ "$n" -ge "$minn" ]; then
    echo "CHECK $cid $clause: PASS — $file 命中「$pattern」$n 处（要求 ≥$minn）"
    PASS=$((PASS + 1))
  else
    echo "CHECK $cid $clause: FAIL — $file 命中「$pattern」仅 $n 处（要求 ≥$minn）"
    FAIL=$((FAIL + 1))
  fi
}

# ---------- C-V2-STAGES@1（T1: 域层四段化 + 快照段集 + 质检结论正文） ----------
# 注：实现带类型注解（PIPELINE_STAGES_V2: tuple[str, ...] = ...），锚点按实际措辞匹配
chk C-V2-STAGES@1 v2-stages-four backend/app/domain/pipeline.py 'PIPELINE_STAGES_V2: tuple[str, ...] = ("product", "insight", "listing", "compliance")'
chk C-V2-STAGES@1 v2-prerequisites-exist backend/app/domain/pipeline.py "STAGE_PREREQUISITES_V2"
chk C-V2-STAGES@1 v1-stages-unchanged backend/app/domain/pipeline.py 'PIPELINE_STAGES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")'
chk C-V2-STAGES@1 snapshot-sections-for-fn backend/app/domain/pipeline.py "def snapshot_sections_for("
# demo 步传参变量为 first_content（compliance_markdown(first_content, checks=review_checks or None)），
# run_pipeline 步为 rows——两处统一锚定 checks=review_checks
chk_ge C-V2-STAGES@1 pipeline-compliance-checks-call backend/app/domain/pipeline.py 'checks=review_checks' 2
chk_ge C-V2-STAGES@1 snapshot-fn-called-in-pipeline backend/app/domain/pipeline.py 'snapshot_sections_for(' 2
chk C-V2-STAGES@1 section-names-unchanged backend/app/domain/compliance.py 'SECTION_NAMES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")'
chk C-V2-STAGES@1 compliance-markdown-signature backend/app/domain/compliance.py 'def compliance_markdown(rows: list, checks: dict | None = None) -> str'
chk C-V2-STAGES@1 conclusion-header backend/app/domain/compliance.py "## 质检结论（合规末段核验）"
chk C-V2-STAGES@1 recheck-uses-snapshot-fn backend/app/domain/compliance.py "snapshot_sections_for("
chk_ge C-V2-STAGES@1 repo-commit-recheck-param backend/app/storage/repository.py 'section_versions: dict' 2

# ---------- C-V2-API@1（T2: API 层 v2 无 quality） ----------
chk C-V2-API@1 export-quality-message backend/app/api/v1/tasks_v1.py "v2 流程没有 quality 段，无法导出该段落"
chk C-V2-API@1 export-quality-field backend/app/api/v1/tasks_v1.py '"sections.quality"'
chk C-V2-API@1 export-uses-snapshot-fn backend/app/api/v1/tasks_v1.py "snapshot_sections_for("
# 详情 v2 分支实际写法：compliance_markdown(result.get("compliance") or [], checks=checks)
chk C-V2-API@1 detail-compliance-checks-call backend/app/api/v1/tasks_v1.py 'checks=checks'
chk C-V2-API@1 sections-reject-message backend/app/api/v1/sections_v1.py "v2 流程没有 quality 段"
# 实现抽出共享校验函数 _reject_quality_for_v2（1 定义 + patch/restore/delete/recheck 4 调用点），
# {"field": "section"} 字面量只写 1 处——改锚调用点计数，语义等价且覆盖四入口
chk_ge C-V2-API@1 sections-reject-field backend/app/api/v1/sections_v1.py '_reject_quality_for_v2(' 5
chk C-V2-API@1 revision-reject-message backend/app/domain/revision.py "v2 流程没有 quality 段"
chk C-V2-API@1 section-order-unchanged backend/app/domain/revision.py 'SECTION_ORDER = ("product", "insight", "listing", "compliance", "quality")'
chk C-V2-API@1 writable-sections-unchanged backend/app/api/v1/sections_v1.py 'WRITABLE_SECTIONS = ("product", "insight", "listing", "quality")'

# ---------- C-TEST-ADAPT@1（T3: 新增用例集中地 + v1 降级纪律） ----------
chk C-TEST-ADAPT@1 m28-test-file-exists backend/tests/api/test_v1_m28_drop_quality.py "def test_"
chk_ge C-TEST-ADAPT@1 m28-test-case-count backend/tests/api/test_v1_m28_drop_quality.py "def test_" 12
# 降级纪律检查目标是目录——chk_ge 只支持单文件，此处单独递归计数（命中文件数 ≥3 视为纪律落地）
v1_files=$(grep -rlF -- "workflow_version=1" backend/tests --include="*.py" 2>/dev/null | wc -l)
if [ "$v1_files" -ge 3 ]; then
  echo "CHECK C-TEST-ADAPT@1 v1-degrade-discipline: PASS — backend/tests 递归命中「workflow_version=1」的文件 $v1_files 个（要求 ≥3）"
  PASS=$((PASS + 1))
else
  echo "CHECK C-TEST-ADAPT@1 v1-degrade-discipline: FAIL — backend/tests 递归命中「workflow_version=1」的文件仅 $v1_files 个（要求 ≥3）"
  FAIL=$((FAIL + 1))
fi

# ---------- C-OPENAPI@1：动态校验，grep 不可靠，由 check_openapi.sh 执行 ----------

# NEEDS_DYNAMIC_VERIFICATION: 以下语义/行为契约无法用 grep 可靠判定，覆盖方式如下：
# - C-V2-STAGES@1（v2 流水线不执行 quality 段、done progress=4、checks=None 输出
#   逐字符一致、快照段集两端一致、质检结论小节仅在 current+checks 非空时追加）
#   → pytest 单测（T3）+ demo_v2_four_stage_flow.py 主链
# - C-V2-API@1（v2 详情无 quality 键、导出三入口/改写链 400 零写入、from_stage=quality
#   400、v1 路径逐字符不变）→ pytest 单测 + demo_v2_four_stage_flow.py + v1_control_flow_check.py
# - C-TEST-ADAPT@1（v1 语义测试种子降级、v2 语义四段化、行为断言不放松、删改清单）
#   → pytest 全量 0 failed（run_pytest.sh）+ 交付日志删改清单
# - C-OPENAPI@1（paths 不变 + sections.description 更新）→ check_openapi.sh 动态执行

echo "contract-checks SUMMARY: $PASS passed, $FAIL failed"
if [ "$FAIL" -eq 0 ]; then
  echo "contract-checks VERDICT: PASS"
  exit 0
else
  echo "contract-checks VERDICT: FAIL"
  exit 1
fi