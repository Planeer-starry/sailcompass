#!/usr/bin/env bash
# M24c 验证准备（T6）：contract_checks.sh —— 结构性合同检查
# 派生来源：design.md §2.2 五合同 + §1 R5 验收标准（clause 名与同目录 check_items.json 一一对应）。
# 任务定义的三个核心：openapi paths=76 断言、新模块导入冒烟、pytest 定向文件收集数统计；
# 另含合同派生的结构性 grep 检查（仅文件/类/方法/字段/路由/错误码存在性，低误报）。
# 语义与行为项标注 NEEDS_DYNAMIC_VERIFICATION（脚本尾部列出），不在本脚本判定。
# 每项输出：CHECK <contract-id> <clause>: PASS | FAIL — <evidence>；末尾汇总 CHECKS: N passed, M failed
set -u

VERIFY_DIR="$(cd "$(dirname "$0")" && pwd)"
# verify → m24c-compliance-watch → plans → .codeartsdoer → 项目根（4 层）
PROJECT_ROOT="$(cd "$VERIFY_DIR/../../../.." && pwd)"
cd "$PROJECT_ROOT" || { echo "CHECKS: FAILURE — cannot locate project root"; exit 1; }

MODELS="backend/app/storage/models.py"
REPO="backend/app/storage/repository.py"
SOURCES="backend/app/compliance_sources.py"
WATCH="backend/app/domain/compliance_watch.py"
LIFE="backend/app/domain/skills_lifecycle.py"
GEN="scripts/gen_skills_manifest.py"
MANIFEST="backend/app/skills_manifest.json"
API_INIT="backend/app/api/v1/__init__.py"
API_WATCH="backend/app/api/v1/compliance_watch_v1.py"
API_LIFE="backend/app/api/v1/skill_lifecycle.py"
API_SKILLS="backend/app/api/v1/skills.py"
API_IMPORTS="backend/app/api/v1/skill_imports.py"
OPENAPI="docs/api/openapi.json"
T_WATCH="backend/tests/api/test_v1_m24c_watch.py"
T_LIFE="backend/tests/api/test_v1_m24c_lifecycle.py"

PASS=0
FAIL=0
ok() { echo "CHECK $1 $2: PASS"; PASS=$((PASS + 1)); }
bad() { echo "CHECK $1 $2: FAIL — $3"; FAIL=$((FAIL + 1)); }
grep_q() { grep -Eq "$1" "$2" >/dev/null 2>&1; }
# grep -c 无匹配时退出码为 1 但仍输出 0，|| true 保证在 set -u 下安全
count_q() { grep -Ec "$1" "$2" 2>/dev/null || true; }

# ---------- C-STORAGE@1（T1：backend/app/storage/models.py + repository.py） ----------
if [ -f "$MODELS" ] && [ -f "$REPO" ]; then
  # C-STORAGE@1 表 1–6：6 张新表类 + __tablename__（特征字段抽查合并进 clause）
  for pair in "ST-01-table-compliance_scan:ComplianceScan:compliance_scan:" \
              "ST-02-table-compliance_change:ComplianceChange:compliance_change:sources_json" \
              "ST-03-table-skill_update_candidate:SkillUpdateCandidate:skill_update_candidate:proposed_patch" \
              "ST-05-table-skill_source_snapshot:SkillSourceSnapshot:skill_source_snapshot:body_hash" \
              "ST-06-table-skill_update_audit:SkillUpdateAudit:skill_update_audit:old_content"; do
    clause="${pair%%:*}"; rest="${pair#*:}"
    cls="${rest%%:*}"; rest2="${rest#*:}"
    tbl="${rest2%%:*}"; extra="${rest2#*:}"
    miss=""
    grep_q "class ${cls}[(]" "$MODELS" || miss="$miss class-def"
    grep_q "__tablename__.*\"$tbl\"" "$MODELS" || miss="$miss tablename"
    if [ -n "$extra" ] && [ "$extra" != "$tbl" ]; then grep_q "$extra" "$MODELS" || miss="$miss field:$extra"; fi
    if [ -z "$miss" ]; then ok "C-STORAGE@1" "$clause"; else bad "C-STORAGE@1" "$clause" "models.py 缺失:$miss"; fi
  done
  # ST-04 单独：含 UniqueConstraint("skill_id","scope")
  st04_miss=""
  grep_q "class SkillLifecycle[(]" "$MODELS" || st04_miss="$st04_miss class-def"
  grep_q '__tablename__.*"skill_lifecycle"' "$MODELS" || st04_miss="$st04_miss tablename"
  grep_q 'UniqueConstraint[(]"skill_id", *"scope"[)]' "$MODELS" || st04_miss="$st04_miss unique-constraint"
  if [ -z "$st04_miss" ]; then ok "C-STORAGE@1" "ST-04-table-skill_lifecycle"; else bad "C-STORAGE@1" "ST-04-table-skill_lifecycle" "models.py 缺失:$st04_miss"; fi
  # ST-07：18 个合同方法在 Protocol/Memory/Sql 三处 def（repository.py 内三实现类，M23 布局已确认）
  st07_fail=""
  for m in create_compliance_scan get_compliance_scan list_compliance_scans update_compliance_scan \
           create_compliance_change list_compliance_changes \
           create_skill_update_candidate get_skill_update_candidate list_skill_update_candidates update_skill_update_candidate \
           get_skill_lifecycle upsert_skill_lifecycle list_skill_lifecycles \
           upsert_skill_source_snapshot get_skill_source_snapshot \
           create_skill_update_audit list_skill_update_audits \
           update_skill_import_content; do
    n=$(count_q "def ${m}[(]" "$REPO")
    [ "$n" -ge 3 ] || st07_fail="$st07_fail $m(x$n)"
  done
  if [ -z "$st07_fail" ]; then ok "C-STORAGE@1" "ST-07-repo-18-methods-x3"; else bad "C-STORAGE@1" "ST-07-repo-18-methods-x3" "以下方法未在 Protocol/Memory/Sql 三处 def:$st07_fail"; fi
  # ST-08：SkillImportNotFoundError 于 repository.py 定义
  grep_q "class SkillImportNotFoundError" "$REPO" && ok "C-STORAGE@1" "ST-08-skill-import-not-found-error" || bad "C-STORAGE@1" "ST-08-skill-import-not-found-error" "repository.py 未定义 SkillImportNotFoundError"
else
  bad "C-STORAGE@1" "ST-01..ST-08" "models.py 或 repository.py 不存在"
fi

# ---------- C-WATCH-DOMAIN@1（T2：compliance_sources.py + domain/compliance_watch.py） ----------
if [ -f "$SOURCES" ] && [ -f "$WATCH" ]; then
  grep_q "COMPLIANCE_SOURCES" "$SOURCES" && ok "C-WATCH-DOMAIN@1" "WD-01-compliance-sources-exposed" || bad "C-WATCH-DOMAIN@1" "WD-01-compliance-sources-exposed" "compliance_sources.py 未暴露 COMPLIANCE_SOURCES"
  wd02_miss=""
  for d in "eur-lex.europa.eu" "fcc.gov" "cnca.gov.cn" "commission.europa.eu"; do
    grep_q "$d" "$SOURCES" || wd02_miss="$wd02_miss $d"
  done
  if [ -z "$wd02_miss" ]; then ok "C-WATCH-DOMAIN@1" "WD-02-four-official-domains"; else bad "C-WATCH-DOMAIN@1" "WD-02-four-official-domains" "缺少官方源:$wd02_miss"; fi
  n_https=$(count_q '"url"\s*:\s*"https://' "$SOURCES")
  n_http=$(count_q '"url"\s*:\s*"http://' "$SOURCES")
  if [ "$n_https" -ge 4 ] && [ "$n_http" -eq 0 ]; then ok "C-WATCH-DOMAIN@1" "WD-03-source-urls-https-only"; else bad "C-WATCH-DOMAIN@1" "WD-03-source-urls-https-only" "https url 数=$n_https（需≥4），http url 数=$n_http（需=0）"; fi
  wd04_miss=""
  grep_q "def get_scan_manager[(]" "$WATCH" || wd04_miss="$wd04_miss get_scan_manager"
  grep_q "def reset_scan_manager[(]" "$WATCH" || wd04_miss="$wd04_miss reset_scan_manager"
  grep_q "class ScanManager" "$WATCH" || wd04_miss="$wd04_miss ScanManager"
  if [ -z "$wd04_miss" ]; then ok "C-WATCH-DOMAIN@1" "WD-04-manager-singleton-entry"; else bad "C-WATCH-DOMAIN@1" "WD-04-manager-singleton-entry" "compliance_watch.py 缺失:$wd04_miss"; fi
  wd05_miss=""
  for m in "def start_scan[(]" "def _execute[(]" "def set_injectables[(]" "def apply_updates[(]"; do
    grep_q "$m" "$WATCH" || wd05_miss="$wd05_miss ${m#def }"
  done
  if [ -z "$wd05_miss" ]; then ok "C-WATCH-DOMAIN@1" "WD-05-scan-manager-methods"; else bad "C-WATCH-DOMAIN@1" "WD-05-scan-manager-methods" "ScanManager 方法缺失:$wd05_miss"; fi
  wd06_miss=""
  for m in "def build_check_payload[(]" "def default_fetch[(]" "def default_extract[(]"; do
    grep_q "$m" "$WATCH" || wd06_miss="$wd06_miss ${m#def }"
  done
  if [ -z "$wd06_miss" ]; then ok "C-WATCH-DOMAIN@1" "WD-06-projection-and-injectables"; else bad "C-WATCH-DOMAIN@1" "WD-06-projection-and-injectables" "缺失:$wd06_miss"; fi
  grep_q "safe_fetch_page" "$WATCH" && ok "C-WATCH-DOMAIN@1" "WD-07-default-fetch-uses-safe-fetch" || bad "C-WATCH-DOMAIN@1" "WD-07-default-fetch-uses-safe-fetch" "default_fetch 未复用 security_net.safe_fetch_page"
  wd08_miss=""
  for c in ComplianceWatchError ScanNotFoundError ScanNotCompletedError ApplyValidationError CandidateNotFoundError CandidateNotReadyError LifecycleRevisionConflictError SkillDisabledError; do
    grep_q "class ${c}[(]" "$WATCH" || wd08_miss="$wd08_miss $c"
  done
  if [ -z "$wd08_miss" ]; then ok "C-WATCH-DOMAIN@1" "WD-08-error-hierarchy"; else bad "C-WATCH-DOMAIN@1" "WD-08-error-hierarchy" "错误类缺失:$wd08_miss"; fi
  grep_q "fetch failed" "$WATCH" && ok "C-WATCH-DOMAIN@1" "WD-09-fetch-failed-warning" || bad "C-WATCH-DOMAIN@1" "WD-09-fetch-failed-warning" "缺少抓取失败 warning 文案（红线实现痕迹）"
  grep_q "llm unavailable" "$WATCH" && ok "C-WATCH-DOMAIN@1" "WD-10-llm-unavailable-warning" || bad "C-WATCH-DOMAIN@1" "WD-10-llm-unavailable-warning" "缺少 LLM 降级 warning 文案"
else
  bad "C-WATCH-DOMAIN@1" "WD-01..WD-10" "compliance_sources.py 或 compliance_watch.py 不存在"
fi

# ---------- C-LIFECYCLE-DOMAIN@1（T3：domain/skills_lifecycle.py + gen_skills_manifest.py + skills_manifest.json） ----------
if [ -f "$LIFE" ]; then
  lc01_miss=""
  grep_q "DEFAULT_ENABLED.*True" "$LIFE" || lc01_miss="$lc01_miss DEFAULT_ENABLED"
  grep_q "DEFAULT_REVISION.*= *1" "$LIFE" || lc01_miss="$lc01_miss DEFAULT_REVISION"
  if [ -z "$lc01_miss" ]; then ok "C-LIFECYCLE-DOMAIN@1" "LC-01-default-constants"; else bad "C-LIFECYCLE-DOMAIN@1" "LC-01-default-constants" "常量缺失:$lc01_miss"; fi
  lc02_miss=""
  for m in "def current_lifecycle[(]" "def set_enabled[(]" "def runtime_skill_view[(]"; do
    grep_q "$m" "$LIFE" || lc02_miss="$lc02_miss ${m#def }"
  done
  if [ -z "$lc02_miss" ]; then ok "C-LIFECYCLE-DOMAIN@1" "LC-02-three-functions"; else bad "C-LIFECYCLE-DOMAIN@1" "LC-02-three-functions" "函数缺失:$lc02_miss"; fi
  lc03_miss=""
  for c in SkillLifecycleError LifecycleNotFoundError LifecycleOwnershipError LifecycleRevisionConflictError LifecycleValidationError; do
    grep_q "class ${c}[(]" "$LIFE" || lc03_miss="$lc03_miss $c"
  done
  if [ -z "$lc03_miss" ]; then ok "C-LIFECYCLE-DOMAIN@1" "LC-03-error-hierarchy"; else bad "C-LIFECYCLE-DOMAIN@1" "LC-03-error-hierarchy" "错误类缺失:$lc03_miss"; fi
else
  bad "C-LIFECYCLE-DOMAIN@1" "LC-01..LC-03" "skills_lifecycle.py 不存在"
fi
# LC-04：manifest 每条目含 id 键（结构断言，python 内联）
if [ -f "$MANIFEST" ]; then
  LC04_OUT=$(python - "$MANIFEST" <<'PY'
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    skills = d.get("skills", [])
    missing = [s.get("name", "?") for s in skills if not s.get("id")]
    print("OK" if not missing else "MISSING:" + ",".join(missing))
except Exception as exc:
    print("ERR:" + str(exc))
PY
)
  if [ "$LC04_OUT" = "OK" ]; then ok "C-LIFECYCLE-DOMAIN@1" "LC-04-manifest-entries-have-id"; else bad "C-LIFECYCLE-DOMAIN@1" "LC-04-manifest-entries-have-id" "$LC04_OUT"; fi
else
  bad "C-LIFECYCLE-DOMAIN@1" "LC-04-manifest-entries-have-id" "skills_manifest.json 不存在"
fi
# LC-05：gen_skills_manifest.py --check 幂等（退出码 0；脚本以 __file__ 定位项目根，cwd 无关）
if [ -f "$GEN" ]; then
  if python "$GEN" --check >/dev/null 2>&1; then ok "C-LIFECYCLE-DOMAIN@1" "LC-05-manifest-check-idempotent"; else bad "C-LIFECYCLE-DOMAIN@1" "LC-05-manifest-check-idempotent" "gen_skills_manifest.py --check 退出码非 0（manifest 过期或缺 id）"; fi
else
  bad "C-LIFECYCLE-DOMAIN@1" "LC-05-manifest-check-idempotent" "scripts/gen_skills_manifest.py 不存在"
fi

# ---------- C-API-LIFECYCLE@1（T4：skill_lifecycle.py + skills.py + skill_imports.py + __init__.py） ----------
if [ -f "$API_LIFE" ]; then
  ok "C-API-LIFECYCLE@1" "AL-01-new-module-exists"
  grep_q '"(/api/v1/)?skills/project/[^"]*/lifecycle"' "$API_LIFE" && ok "C-API-LIFECYCLE@1" "AL-02-patch-project-lifecycle-route" || bad "C-API-LIFECYCLE@1" "AL-02-patch-project-lifecycle-route" "缺少 PATCH /skills/project/{id}/lifecycle 路由声明"
  grep_q '"(/api/v1/)?skills/imports/[^"]*/lifecycle"' "$API_LIFE" && ok "C-API-LIFECYCLE@1" "AL-03-patch-imports-lifecycle-route" || bad "C-API-LIFECYCLE@1" "AL-03-patch-imports-lifecycle-route" "缺少 PATCH /skills/imports/{id}/lifecycle 路由声明"
else
  bad "C-API-LIFECYCLE@1" "AL-01..AL-03" "skill_lifecycle.py 不存在"
fi
if [ -f "$API_SKILLS" ]; then
  al04_miss=""
  grep_q "can_manage" "$API_SKILLS" || al04_miss="$al04_miss can_manage"
  grep_q "lifecycle" "$API_SKILLS" || al04_miss="$al04_miss lifecycle"
  if [ -z "$al04_miss" ]; then ok "C-API-LIFECYCLE@1" "AL-04-skills-projection-keys"; else bad "C-API-LIFECYCLE@1" "AL-04-skills-projection-keys" "skills.py 缺失:$al04_miss"; fi
else
  bad "C-API-LIFECYCLE@1" "AL-04-skills-projection-keys" "skills.py 不存在"
fi
if [ -f "$API_IMPORTS" ]; then
  al05_miss=""
  grep_q "can_manage" "$API_IMPORTS" || al05_miss="$al05_miss can_manage"
  grep_q "lifecycle" "$API_IMPORTS" || al05_miss="$al05_miss lifecycle"
  if [ -z "$al05_miss" ]; then ok "C-API-LIFECYCLE@1" "AL-05-imports-projection-keys"; else bad "C-API-LIFECYCLE@1" "AL-05-imports-projection-keys" "skill_imports.py 缺失:$al05_miss"; fi
else
  bad "C-API-LIFECYCLE@1" "AL-05-imports-projection-keys" "skill_imports.py 不存在"
fi
if [ -f "$API_INIT" ]; then
  al06_miss=""
  grep_q "compliance_watch_v1" "$API_INIT" || al06_miss="$al06_miss compliance_watch_v1"
  grep_q "skill_lifecycle" "$API_INIT" || al06_miss="$al06_miss skill_lifecycle"
  grep_q "include_router" "$API_INIT" || al06_miss="$al06_miss include_router"
  if [ -z "$al06_miss" ]; then ok "C-API-LIFECYCLE@1" "AL-06-router-registration"; else bad "C-API-LIFECYCLE@1" "AL-06-router-registration" "__init__.py 缺失:$al06_miss"; fi
else
  bad "C-API-LIFECYCLE@1" "AL-06-router-registration" "api/v1/__init__.py 不存在"
fi

# ---------- C-API-WATCH@1（T4：compliance_watch_v1.py + __init__.py） ----------
if [ -f "$API_WATCH" ]; then
  ok "C-API-WATCH@1" "AW-01-new-module-exists"
  grep_q '"(/api/v1/)?compliance/watch"' "$API_WATCH" && ok "C-API-WATCH@1" "AW-02-get-watch-route" || bad "C-API-WATCH@1" "AW-02-get-watch-route" "缺少 GET /compliance/watch 路由声明"
  grep_q '"(/api/v1/)?compliance/watch/scans"' "$API_WATCH" && ok "C-API-WATCH@1" "AW-03-post-scans-route" || bad "C-API-WATCH@1" "AW-03-post-scans-route" "缺少 POST /compliance/watch/scans 路由声明"
  grep_q '"(/api/v1/)?compliance/watch/scans/[^"]*"' "$API_WATCH" && ok "C-API-WATCH@1" "AW-04-get-scan-route" || bad "C-API-WATCH@1" "AW-04-get-scan-route" "缺少 GET /compliance/watch/scans/{id} 路由声明"
  grep_q '"(/api/v1/)?compliance/watch/scans/[^"]*/apply"' "$API_WATCH" && ok "C-API-WATCH@1" "AW-05-post-apply-route" || bad "C-API-WATCH@1" "AW-05-post-apply-route" "缺少 POST /compliance/watch/scans/{id}/apply 路由声明"
  aw06_miss=""
  for code in SCAN_NOT_FOUND SCAN_NOT_COMPLETED VALIDATION_ERROR CANDIDATE_NOT_FOUND CANDIDATE_NOT_READY LIFECYCLE_REVISION_CONFLICT SKILL_DISABLED; do
    grep_q "$code" "$API_WATCH" || aw06_miss="$aw06_miss $code"
  done
  if [ -z "$aw06_miss" ]; then ok "C-API-WATCH@1" "AW-06-error-code-mappings"; else bad "C-API-WATCH@1" "AW-06-error-code-mappings" "错误映射缺失:$aw06_miss"; fi
  aw07_miss=""
  grep_q "get_scan_manager" "$API_WATCH" || aw07_miss="$aw07_miss get_scan_manager"
  grep_q "start_scan" "$API_WATCH" || aw07_miss="$aw07_miss start_scan"
  grep_q "apply_updates" "$API_WATCH" || aw07_miss="$aw07_miss apply_updates"
  if [ -z "$aw07_miss" ]; then ok "C-API-WATCH@1" "AW-07-domain-manager-invocation"; else bad "C-API-WATCH@1" "AW-07-domain-manager-invocation" "域层调用缺失:$aw07_miss"; fi
  aw08_miss=""
  for code in AUTH_REQUIRED SESSION_EXPIRED FORBIDDEN; do
    grep_q "$code" "$API_WATCH" || aw08_miss="$aw08_miss $code"
  done
  if [ -z "$aw08_miss" ]; then ok "C-API-WATCH@1" "AW-08-auth-mode-strings"; else bad "C-API-WATCH@1" "AW-08-auth-mode-strings" "鉴权文案缺失:$aw08_miss"; fi
else
  bad "C-API-WATCH@1" "AW-01..AW-08" "compliance_watch_v1.py 不存在"
fi

# ---------- R5 验收标准（结构部分） ----------
# R5-01/R5-02：openapi paths==77 且 6 新路径存在（路径参数名通配匹配，避免 {id}/{skill_id} 命名差异误报）
# 口径修订（2026-12-03 批复）：76→77——M24c 新增 6 路径 + 基线漂移补导出 M23 /api/v1/admin/usage 1 路径
if [ -f "$OPENAPI" ]; then
  OPENAPI_OUT=$(python - "$OPENAPI" <<'PY'
import json, re, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
    paths = set(d.get("paths", {}))
    def pat(p):
        return "^" + re.sub(r"\{[^}]+\}", "[^/]+", p) + "$"
    targets = [
        "/api/v1/compliance/watch",
        "/api/v1/compliance/watch/scans",
        "/api/v1/compliance/watch/scans/{id}",
        "/api/v1/compliance/watch/scans/{id}/apply",
        "/api/v1/skills/project/{id}/lifecycle",
        "/api/v1/skills/imports/{id}/lifecycle",
    ]
    missing = [t for t in targets if not any(re.match(pat(t), p) for p in paths)]
    print(len(paths), "|", ",".join(missing) if missing else "OK")
except Exception as exc:
    print("ERR", "|", str(exc))
PY
)
  n_paths="${OPENAPI_OUT%%|*}"
  missing_paths="${OPENAPI_OUT##*|}"
  if [ "$n_paths" = "77" ]; then ok "R5" "R5-01-openapi-paths-77"; else bad "R5" "R5-01-openapi-paths-77" "openapi paths=$n_paths（期望 77）"; fi
  if [ "$missing_paths" = "OK" ]; then ok "R5" "R5-02-six-new-paths-present"; else bad "R5" "R5-02-six-new-paths-present" "openapi 缺少新路径: $missing_paths"; fi
else
  bad "R5" "R5-01-openapi-paths-77" "docs/api/openapi.json 不存在"
  bad "R5" "R5-02-six-new-paths-present" "docs/api/openapi.json 不存在"
fi
# R5-03：两个新测试文件存在
r5_miss=""
[ -f "$T_WATCH" ] || r5_miss="$r5_miss $T_WATCH"
[ -f "$T_LIFE" ] || r5_miss="$r5_miss $T_LIFE"
if [ -z "$r5_miss" ]; then ok "R5" "R5-03-new-test-files-exist"; else bad "R5" "R5-03-new-test-files-exist" "缺失:$r5_miss"; fi
# R5-04：pytest 定向收集统计（--collect-only，不执行测试；日志落 verify/pytest_collect.log 供 T7 取证）
COLLECT_LOG="$VERIFY_DIR/pytest_collect.log"
if [ -f "$T_WATCH" ] && [ -f "$T_LIFE" ]; then
  if ( cd "$PROJECT_ROOT/backend" && python -m pytest --collect-only -q tests/api/test_v1_m24c_watch.py tests/api/test_v1_m24c_lifecycle.py ) >"$COLLECT_LOG" 2>&1; then
    COLLECTED=$(grep -c "::" "$COLLECT_LOG" || true)
    if [ "$COLLECTED" -ge 35 ]; then ok "R5" "R5-04-collected-tests-ge-35"; else bad "R5" "R5-04-collected-tests-ge-35" "收集用例数=$COLLECTED（期望 ≥35），详见 pytest_collect.log"; fi
  else
    bad "R5" "R5-04-collected-tests-ge-35" "pytest --collect-only 失败（导入/收集错误），详见 pytest_collect.log"
  fi
else
  bad "R5" "R5-04-collected-tests-ge-35" "新测试文件缺失，无法收集"
fi
# R5-05：watch 测试含 set_injectables（抓取/LLM mock 注入弱信号）
if [ -f "$T_WATCH" ]; then
  grep_q "set_injectables" "$T_WATCH" && ok "R5" "R5-05-watch-tests-mock-injection" || bad "R5" "R5-05-watch-tests-mock-injection" "test_v1_m24c_watch.py 未引用 set_injectables（可能联网或未走注入点）"
else
  bad "R5" "R5-05-watch-tests-mock-injection" "test_v1_m24c_watch.py 不存在"
fi

# ---------- 导入冒烟（任务定义核心检查之一）：五新模块 + 源数量 + 完整应用导入链 ----------
SMOKE_OUT=$(cd "$PROJECT_ROOT/backend" && python - <<'PY' 2>&1
from app import config  # noqa: F401 触发 load_dotenv
from app.compliance_sources import COMPLIANCE_SOURCES
import app.domain.compliance_watch  # noqa: F401
import app.domain.skills_lifecycle  # noqa: F401
from app.api.v1 import skill_lifecycle  # noqa: F401
from app.api.v1 import compliance_watch_v1  # noqa: F401
from app.main import app  # noqa: F401 完整路由注册链
assert len(COMPLIANCE_SOURCES) == 4, f"COMPLIANCE_SOURCES 数量={len(COMPLIANCE_SOURCES)}"
print("SMOKE-OK")
PY
)
if printf '%s' "$SMOKE_OUT" | grep -q "SMOKE-OK"; then ok "R5" "R5-10-import-smoke"; else bad "R5" "R5-10-import-smoke" "导入冒烟失败: $SMOKE_OUT"; fi

# ---------- 汇总 ----------
echo "CHECKS: $PASS passed, $FAIL failed"
echo ""
echo "# NEEDS_DYNAMIC_VERIFICATION（本脚本不判定，由 T5 测试与 T7 执行覆盖）："
echo "# - C-STORAGE@1: 双仓储行为逐字段一致 / list 确定性排序 / Sql 事务回滚"
echo "# - C-WATCH-DOMAIN@1: start_scan 幂等 / 状态机 / 哈希建基线 / 候选匹配 / apply 先校验后写入 / 幂等键 / stale 投影 / 抓取失败红线动态语义"
echo "# - C-LIFECYCLE-DOMAIN@1: current_lifecycle 读不写库 / set_enabled 乐观锁与归属校验 / runtime_skill_view 过滤停用"
echo "# - C-API-LIFECYCLE@1: 四态鉴权 / 跨账号 404 隔离 / 409 / 400 / 校验顺序 / 停用仍在清单"
echo "# - C-API-WATCH@1: 202 幂等 / latest 投影 / 错误码分派正确性 / Origin 覆盖"
echo "# - R5-06 全量 pytest 全绿（baseline 867，仅 T7 执行）"
echo "# - R5-07 日志文件（T8 职责，T7 缺失仅移交提示）"
echo "# - R5-08 真实抓取至少 1 个官方源（仅 T7，抓不到如实记录 warnings）"
echo "# - R5-09 测试不联网语义审查（R5-05 弱信号 + 全量套件通过为佐证）"

if [ "$FAIL" -gt 0 ]; then
  exit 1
fi
exit 0