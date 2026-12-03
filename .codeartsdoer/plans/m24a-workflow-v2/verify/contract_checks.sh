#!/usr/bin/env bash
# M24a 结构性契约检查（grep 扫描，依据 design.md §2.2 冻结契约，每条注明契约 ID）。
#
# 仅做低误报的结构性检查（文件存在、符号/键名存在、注释锚点存在）；
# 语义/行为契约一律标注 NEEDS_DYNAMIC_VERIFICATION，由行为脚本或 pytest 覆盖。
# 本脚本由 T6 在实现合入后执行；准备阶段不运行（实现未合入时必然大量 FAIL）。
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

# ---------- C-STORAGE-VERSION@1（T1: storage 层） ----------
chk C-STORAGE-VERSION@1 task-model-column backend/app/storage/models.py "workflow_version"
chk C-STORAGE-VERSION@1 init-db-add-column backend/app/storage/db.py "workflow_version"
chk C-STORAGE-VERSION@1 section-fields-product-first backend/app/storage/repository.py 'SECTION_FIELDS = ("product"'
chk C-STORAGE-VERSION@1 memory-new-task-v2 backend/app/storage/repository.py '"workflow_version": 2'
chk C-STORAGE-VERSION@1 sql-create-task-v2 backend/app/storage/repository.py 'workflow_version=2'
chk C-STORAGE-VERSION@1 memory-get-task-key backend/app/storage/repository.py 'int(task.get("workflow_version", 1))'
chk C-STORAGE-VERSION@1 sql-get-task-key backend/app/storage/repository.py 'int(task.workflow_version or 1)'

# ---------- C-PIPELINE-STAGES@1（T2: domain/pipeline.py） ----------
chk C-PIPELINE-STAGES@1 stages-v2 backend/app/domain/pipeline.py 'PIPELINE_STAGES_V2 = ("product", "insight", "listing", "compliance", "quality")'
chk C-PIPELINE-STAGES@1 prerequisites-v2 backend/app/domain/pipeline.py 'STAGE_PREREQUISITES_V2'
chk C-PIPELINE-STAGES@1 stages-for-fn backend/app/domain/pipeline.py 'def stages_for('
chk C-PIPELINE-STAGES@1 check-prereq-version-param backend/app/domain/pipeline.py 'def check_prerequisites(task: dict, start_stage: str, workflow_version: int = 1)'
chk C-PIPELINE-STAGES@1 v1-stages-kept backend/app/domain/pipeline.py 'PIPELINE_STAGES = ("insight", "listing", "compliance", "quality")'

# ---------- C-AGENT-PRODUCT@1（T2: agents + demo） ----------
PROMPT="backend/app/agents/prompts/product_analysis.md"
if [ -f "$PROMPT" ]; then
  echo "CHECK C-AGENT-PRODUCT@1 prompt-file: PASS — $PROMPT 存在"
  PASS=$((PASS + 1))
  MISS=""
  for h in '## 产品定位' '## 已确认规格' '## 可支持卖点' '## 待确认项'; do
    grep -qF -- "$h" "$PROMPT" || MISS="$MISS $h"
  done
  if [ -z "$MISS" ]; then
    echo "CHECK C-AGENT-PRODUCT@1 prompt-four-sections: PASS — 四节标题齐备"
    PASS=$((PASS + 1))
  else
    echo "CHECK C-AGENT-PRODUCT@1 prompt-four-sections: FAIL — 缺失节标题:$MISS"
    FAIL=$((FAIL + 1))
  fi
else
  echo "CHECK C-AGENT-PRODUCT@1 prompt-file: FAIL — $PROMPT 不存在（四节标题检查随之跳过）"
  FAIL=$((FAIL + 1))
fi
chk C-AGENT-PRODUCT@1 product-analysis-fn backend/app/agents/pipeline_agents.py 'def product_analysis('
chk C-AGENT-PRODUCT@1 market-insight-product-param backend/app/agents/pipeline_agents.py 'product: str = ""'
chk C-AGENT-PRODUCT@1 demo-builder-product backend/app/demo/builder.py '"product"'

# ---------- C-API-TASK-VERSION@1（T3: api/v1 + exporters） ----------
chk C-API-TASK-VERSION@1 brief-has-version backend/app/api/v1/tasks_v1.py 'workflow_version'
chk C-API-TASK-VERSION@1 retry-whitelist-stages-for backend/app/api/v1/tasks_v1.py 'stages_for('
chk C-API-TASK-VERSION@1 detail-sections-product backend/app/api/v1/tasks_v1.py '"product"'
for m in TaskBriefOut TaskCreateOut TaskRetryOut TaskListItemOut TaskListOut TaskDetailOut; do
  chk C-API-TASK-VERSION@1 "schema-$m" backend/app/api/v1/schemas.py "class $m"
done
chk C-API-TASK-VERSION@1 schemas-model-field backend/app/api/v1/schemas.py 'workflow_version: int'
chk C-API-TASK-VERSION@1 stream-uses-stages-for backend/app/api/v1/stream.py 'stages_for('
chk C-API-TASK-VERSION@1 exports-allow-product backend/app/api/v1/exports.py '"product"'
chk C-API-TASK-VERSION@1 exporter-md-product backend/app/exporters/markdown.py '产品分析'
chk C-API-TASK-VERSION@1 exporter-docx-product backend/app/exporters/docx.py '产品分析'
chk C-API-TASK-VERSION@1 exporter-pdf-product backend/app/exporters/pdf.py '产品分析'

# ---------- C-OPENAPI-SCHEMA@1：动态校验，grep 不可靠，由 check_openapi.sh 执行 ----------

# NEEDS_DYNAMIC_VERIFICATION: 以下语义/行为契约无法用 grep 可靠判定，覆盖方式如下：
# - C-PIPELINE-STAGES@1（stages_for 按 2→V2/其余→V1 选表；check_prerequisites 按版本选
#   前置表且 MissingPrerequisiteError 消息不变；run_demo_pipeline v2 steps 前插 product、
#   progress=len(steps)=5；run_pipeline v2 insight 传 product 正文、重试复用）
#   → demo_v2_flow.py / retry_v2_breakpoint.py / seed_v1_task.py + pytest（T4 用例）
# - C-AGENT-PRODUCT@1（market_insight product 非空时 user 追加「===== 产品分析 =====」、
#   为空串时输出与现状逐字符一致；builder 任意合法 info 下 product ≥300 字符、
#   缺失资料标「待确认」）→ pytest（T4 单测）+ demo_v2_flow.py 主路径
# - C-API-TASK-VERSION@1（response_model 过滤不丢字段；409 MISSING_PREREQUISITE /
#   RETRY_IN_PROGRESS 语义；导出最前渲染「产品分析」且内容缺失自动跳过）
#   → pytest（T4 用例）
# - C-STORAGE-VERSION@1（init_db 幂等补列重复执行不报错）→ pytest（T4 幂等补列测试）
# - C-TEST-ADAPT@1（种子降级纪律、行为断言不放松）→ pytest 全量 0 failed（run_pytest.sh）

echo "contract-checks SUMMARY: $PASS passed, $FAIL failed"
if [ "$FAIL" -eq 0 ]; then
  echo "contract-checks VERDICT: PASS"
  exit 0
else
  echo "contract-checks VERDICT: FAIL"
  exit 1
fi