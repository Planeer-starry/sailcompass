#!/usr/bin/env bash
# M27 结构性契约检查（grep 扫描，依据 design.md §2.2 冻结契约，每条注明契约 ID）。
#
# 仅做低误报的结构性检查（文件存在、符号/键名存在、精确签名锚点存在）；
# 语义/行为契约一律标注 NEEDS_DYNAMIC_VERIFICATION，由行为脚本或 pytest 覆盖。
# 本脚本由 T8 在实现合入后执行；准备阶段不运行（实现未合入时必然大量 FAIL）。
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
    echo "CHECK $cid $clause: PASS — $file 命中「$pattern」$n 处（要求 ≥$minn，双仓储同形状）"
    PASS=$((PASS + 1))
  else
    echo "CHECK $cid $clause: FAIL — $file 命中「$pattern」仅 $n 处（要求 ≥$minn）"
    FAIL=$((FAIL + 1))
  fi
}

# ---------- C-REVIEW-STORE@1（T1: storage 层 review 列与快照 checks） ----------
chk C-REVIEW-STORE@1 task-model-column backend/app/storage/models.py "compliance_review_json"
chk C-REVIEW-STORE@1 snapshot-model-column backend/app/storage/models.py "checks_json"
chk C-REVIEW-STORE@1 init-db-review-column backend/app/storage/db.py "compliance_review_json"
chk C-REVIEW-STORE@1 init-db-checks-column backend/app/storage/db.py "checks_json"
chk_ge C-REVIEW-STORE@1 repo-get-task-review-key backend/app/storage/repository.py '"compliance_review"' 2
chk_ge C-REVIEW-STORE@1 repo-commit-recheck-fn backend/app/storage/repository.py 'def commit_compliance_recheck(' 2
chk_ge C-REVIEW-STORE@1 repo-snapshot-checks backend/app/storage/repository.py 'checks_json' 3
chk C-REVIEW-STORE@1 repo-snapshot-checks-param backend/app/storage/repository.py 'checks: dict | None = None'

# ---------- C-REVIEW-GEN@1（T2: 核验生成流水线 + 提示词 + 演示） ----------
chk C-REVIEW-GEN@1 agents-review-context backend/app/agents/pipeline_agents.py "review_context"
chk C-REVIEW-GEN@1 agents-triple-return backend/app/agents/pipeline_agents.py 'tuple[list, str] | tuple[list, str, dict]'
chk C-REVIEW-GEN@1 prompt-v1-array-kept backend/app/agents/prompts/compliance.md "只输出一个 JSON 数组"
chk C-REVIEW-GEN@1 prompt-v2-section backend/app/agents/prompts/compliance.md "v2 逐段核验"
chk C-REVIEW-GEN@1 demo-review-fn backend/app/demo/builder.py "def demo_compliance_review("
chk C-REVIEW-GEN@1 demo-result-key backend/app/demo/builder.py '"compliance_review"'
chk_ge C-REVIEW-GEN@1 pipeline-review-write backend/app/domain/pipeline.py "compliance_review" 2
chk C-REVIEW-GEN@1 pipeline-snapshot-checks-param backend/app/domain/pipeline.py 'checks: dict | None = None'

# ---------- C-REVIEW-RECHECK@1（T3: recheck 409 + 同事务提交） ----------
chk C-REVIEW-RECHECK@1 conflict-code backend/app/domain/compliance.py "COMPLIANCE_RECHECK_CONFLICT"
chk C-REVIEW-RECHECK@1 version-compare backend/app/domain/compliance.py "v_before"
chk C-REVIEW-RECHECK@1 api-conflict-map backend/app/api/v1/compliance_v1.py "COMPLIANCE_RECHECK_CONFLICT"

# ---------- C-REVIEW-STALE@1（T4: 改写/回退置 stale + product 放开） ----------
chk C-REVIEW-STALE@1 writable-with-product backend/app/api/v1/sections_v1.py 'WRITABLE_SECTIONS = ("product", "insight", "listing", "quality")'
chk C-REVIEW-STALE@1 section-order-product-first backend/app/domain/revision.py 'SECTION_ORDER = ("product", "insight", "listing", "compliance", "quality")'
chk_ge C-REVIEW-STALE@1 revision-stale-writes backend/app/domain/revision.py '"stale"' 2

# ---------- C-REVIEW-API@1（T5: 详情返回 + 导出门槛） ----------
chk C-REVIEW-API@1 export-pending-gate backend/app/api/v1/tasks_v1.py "COMPLIANCE_REVIEW_PENDING"
chk C-REVIEW-API@1 export-stale-gate backend/app/api/v1/tasks_v1.py "COMPLIANCE_REVIEW_STALE"
chk C-REVIEW-API@1 detail-review-key backend/app/api/v1/tasks_v1.py '"compliance_review"'
chk C-REVIEW-API@1 schema-optional-field backend/app/api/v1/schemas.py 'compliance_review: dict | None = None'

# ---------- C-OPENAPI-SCHEMA@1：动态校验，grep 不可靠，由 check_openapi.sh 执行 ----------

# NEEDS_DYNAMIC_VERIFICATION: 以下语义/行为契约无法用 grep 可靠判定，覆盖方式如下：
# - C-REVIEW-STORE@1（get_task 列空默认 pending 结构 / v1 None / 脏 JSON 按 pending 回退；
#   update_task 传 None 置 NULL；commit_compliance_recheck 任一步失败整体回滚）
#   → pytest 单测（T6 用例）+ v1_task_review_check.py（v1 None / 快照 checks 缺省）
# - C-REVIEW-GEN@1（review_context=None 旧行为二元组、解析失败降级 manual_review 不编造
#   pass、重试 stale 单次调用、v1 路径逐字符不变）→ pytest 单测 + demo_v2_review_flow.py
#   主链（demo 规则三检查初次 current / version=1）
# - C-REVIEW-RECHECK@1（409 版本变化零写入、成功路径 commit 原子性、前三段缺失 400、
#   row_key 稳定保留处理状态、跨段矛盾入风险明细）→ pytest 单测（409/矛盾需
#   mock 版本变化或模型输出，验收脚本单线程无法自然制造竞态）
# - C-REVIEW-STALE@1（回退 restore_business 置 stale、delete_revisions 不触发、
#   pending/stale 幂等）→ pytest 单测 + demo_v2_review_flow.py（改写幂等主链）
# - C-REVIEW-API@1（versions 历史版分支不加 state 校验、MISSING_COMPLIANCE_SNAPSHOT
#   保持）→ pytest 单测 + demo_v2_review_flow.py（pending/stale 422 与 current 200 主链）
# - C-TEST-ADAPT@1（v2 默认任务适配纪律、行为断言不放松）→ pytest 全量 0 failed（run_pytest.sh）

echo "contract-checks SUMMARY: $PASS passed, $FAIL failed"
if [ "$FAIL" -eq 0 ]; then
  echo "contract-checks VERDICT: PASS"
  exit 0
else
  echo "contract-checks VERDICT: FAIL"
  exit 1
fi