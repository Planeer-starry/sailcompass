# SailCompass 3.0 · 最终后端交接（GPT 集成用）

> 日期 2026-12-15 · 分支 `feat/v6-baseline` · 最新提交见 `git log -1`（在 2ce0704 之后：本轮 SQLite 并发修复）
> 详细字段级契约见 `SailCompass_3.0_Frontend_API.md`（§1–16）与 `SailCompass_Tool_Registry.md`、`SailCompass_Planner_Architecture.md`。
> 本文是索引 + 最新状态，不重复大量字段。（后端已实现的能力，前端不要假设不存在的接口）

## 1. 最新 Git / 续跑
- 起点 2ce0704（Phase 6b）。本轮新增：`tests/api/test_sqlite_concurrency.py` + `call_ledger` 同进程串行锁（见 §11 限制）。
- 续跑记录：`UPGRADE_PROGRESS.md`（Phase 1 → 6b 每轮）。

## 2. 已实现（后端）
- 确定性 Planner（preview → confirmation → execute，15 分钟过期、binding 重算、幂等同计划复用任务）：`/api/v1/planner*`（别名 `/api/v1/agent/plans*`）。
- 统一 Tool Registry：`GET /api/v1/agent/tools`（enabled: 4 FC 读/算工具 + listing_generate + compliance_review + 10 planner 工具；catalog_only disabled 10 个）。`exposed_to_fc`、`fc_tools`、`summary()`。
- 原生 Function Calling：`POST /api/v1/agent/function-calling`（OpenAI 兼容 tools/tool_calls，max 4 轮 / 8 次，白名单 6 工具：read_product_context、inventory_coverage、compliance_risk_query、evidence_read、listing_generate、compliance_review）。有真实 DeepSeek 验证记录。
- M52 商品级长期记忆：`GET/POST /api/v1/projects/{id}/memory`、`DELETE …/memory/{memory_id}`。
- 观测只读：`GET /api/v1/projects/{id}/context`、`GET /api/v1/agent/tasks/{id}/trace|findings|corrections|tool-calls`。
- 步骤状态机：`GET /api/v1/agent/plans/{id}/steps`、`POST …/cancel`、`POST …/retry`。
- 额度账本（`ai-call/v1`）：listing_generate / compliance_review 各扣 1 次当月 AI 分析额度；reserve→settle/release；幂等 replay；in_progress；过期接管；touch 续期；`selection.create` 原子领取。
- 确认凭据：来自 planner 预览的 64 位 hex `confirmation`（同项目 ≤15 分钟）；`claim_confirmation` 按 tool 绑定 digest；listing_generate digest=owner+project+requirement+regenerate+product/insight 版本；compliance_review digest=owner+project+regenerate+auto_fix+product/insight/listing 版本。
- Agent 4 工具化：`compliance_review`（`pipeline.run_standalone_audit`）+ 有界自动纠错（`run_standalone_auto_repair`，`auto_fix` 默认 true，最多 repair_budget()=2 轮、120s、unchanged 即停）。
- 原有四 Agent 全流程、pipeline `_repair_after_audit`、合规状态机、人工复核、422 COMPLIANCE_PENDING 门禁仍在（未改坏）。

## 3. 实际 API 路径（新增/变更）
见 Frontend_API §9（function-calling）、§11（unified registry/evidence_read）、§12（listing_generate）、§13（额度/幂等/确认绑定）、§14（compliance_review）、§15（并发/TOOL_CALL_IN_PROGRESS）、§16（auto_fix）。
请求响应示例均在该文档；**不新增字段，前端可直接依赖**。

## 4. 状态枚举 / 错误码
- FC 响应 `mode`: `native_tool_calling` | `structured_fallback`。
- tool_calls[].status: `completed` | `rejected` | `failed`。
- 错误码：TOOL_NOT_ALLOWED / MISSING_ARGUMENT / UNKNOWN_ARGUMENT / INVALID_ARGUMENT / INVALID_ARGUMENTS / TOOL_CALL_LIMIT / MAX_ROUNDS_EXCEEDED / MODEL_CALL_FAILED / CONFIRMATION_REQUIRED / CONFIRMATION_BINDING_MISMATCH / PLAN_LIMIT_REACHED / AUDIT_STALE / EMPTY_RESULT / PROJECT_SCOPE / TOOL_CALL_IN_PROGRESS。
- 既有：`PLAN_LIMIT_REACHED`、`STALE_PLAN`、`MISSING_INPUT`、`UNSUPPORTED_PLAN`、`INVALID_APPROVAL`、`COMPLIANCE_PENDING`(422)、`STALE_CHECKPOINT`、`PLAN_NOT_RUNNING`、`PLAN_NOT_RETRYABLE` 等。

## 5. SSE
沿用既有 `GET /api/v1/tasks/{task_id}/stream`（连接内序号、缺号重连、快照补偿）；**没有**新版 plan_created/step_started 等 SSE 事件（未实现，不要依赖）。
前端轮询：`GET /api/v1/planner/{id}` / `GET /api/v1/agent/plans/{id}/steps`。

## 6. 前端需要调整/对接
- 继续用 `/api/v1/planner`（已对接）。可选：`/api/v1/agent/function-calling`（需登录+cookie；写工具需要 `confirmation` 来自 planner 预览）。
- 只读观测五个接口（§7 API 文档）可直接做时间线/问题卡片/纠错对比。

## 7. 自动纠错交互字段（§16）
`auto_fix:{attempts, events:[{attempt,state:"reviewed|unchanged|failed",changed[],sections[],followup_audit_id}], stopped:"NOTHING_TO_FIX|TIME_BUDGET|REPAIR_LIMIT|NO_AUDIT"}`；
纠错明细读 `GET /api/v1/agent/tasks/{id}/corrections`（agent_repairs：attempt/state/changes{from_version,to_version,before,after}/followup_audit_id/origin）。
顶层 `audit_status`/`findings_count`/`risk_count`/`source_versions` 为纠错后最终状态。

## 8. Observatory 统计字段
现有只读接口：trace（steps/tool_calls/audits/findings/corrections）、tool-calls。**没有** `/api/v1/admin/agent/metrics` 全局观测接口（未实现）；token/成本来自既有 `llm_call` 表 / `/execution.calls`，未知为 null。

## 9. Benchmark
**部分完成**：`evals/benchmark_dataset.json`（30 例固定标注）+ `evals/benchmark.py`（仅 A 组单模型）+ 真实 A 组结果（n=30，P=R=F1=0.926，FPR/FNR=0.074）+ `evals/BENCHMARK_REPORT.md` + `evals/results/groupA_real.json|csv`。**B/C 组已运行 n=30 真实评测**；v2 口径修正后（实验一风险识别，C 用纠错前 initial_predicted）：A P/R/F1 .926；B .462/.667/.545（Agent4 独立审查基线，非完整四Agent）；C .621/.667/.643。旧 C(final) .386 属口径错误，原值保留。映射仍为启发式（FP 多来自映射），自动纠错独立评估/可信交付复测未做 → 见 `evals/METHODOLOGY_FIX_REPORT.md`。已有真实实验日志（非 benchmark）：`SailCompass_FunctionCalling_Real_Validation.md`、`docs/verification/sc30/*real*.json`（FC 3 场景、listing_generate、组合任务、自动纠错）。

## 10. 真实模型实验（deepseek-chat，临时库副本）
- FC 三场景：native_tool_calling rounds=2（inventory 5.0 天 / 商品读取 / 风险 null）。
- 组合任务：listing v2→v3，compliance_review BLOCKED（9 findings，4 risks），review_state current；导出 HTTP 422 COMPLIANCE_PENDING pending=4。
- 自动纠错：v3（24h/100%防漏/FDA/750mL）→ BLOCKED(17 findings) → repair → v4(500mL/待确认/去认证) → re-audit BLOCKED(11 findings, risk 6)；attempts=1 reviewed，llm_calls+2，elapsed 10.3s，usage 9→10。
- 以上均为脚本直调同一实现（不是 HTTP 端到端，不代表用户全流程已点通）。

## 11. 安全修复 + 已知限制
- 已修：确认凭据绑定/防重放（按 tool digest）；同 digest 原子领取（selection.create：SQL 唯一约束）；并发 in_progress 明确返回；TTL 过期接管；touch 续期；版本入 digest；auto_fix 入 digest；compliance_review 审查期间版本变化 → AUDIT_STALE；审计快照与 current 状态同路径写入。
- **限制（如实）**：
  1. 不同 digest 并发竞争剩余额度：本轮新增同进程 `threading.Lock` 串行化 reserve（SQLite 独立连接测试 8 线程×5 轮通过）；**跨进程/多 Worker 的额度竞争仍未 DB 级串行**（同 digest 跨进程有唯一约束保护）。
  2. 额度预留 TTL 600s，长于工具超时（300s），touch 在领取/执行前调用；极端 >600s 调用仍可能被接管（未做周期续期线程）。
  3. `pipeline.py`/`repository.py` 既有 ruff 债未清。
  4. 未做：Observatory 管理员 metrics、新版 SSE、Benchmark、语义检索、`_repair_after_audit` 在 pipeline 外的完整复用（我们用的共享实现是 `run_standalone_auto_repair`）。
  5. FC 端点真实 HTTP 流程与前端 confirmation 转发（FE31-01）未做端到端联调。

## 12. 全量测试
本轮改动后：`tests/api/test_sqlite_concurrency.py` 2 passed（含 8 线程×5 轮）；定向 22 passed（sqlite_concurrency+call_ledger_concurrency+listing_tool+compliance_review_tool+auto_repair）。全量结果见 UPGRADE_PROGRESS 最新一行。

## 13. 外部依赖
真实 DeepSeek 配置（本机 .env 可用）；无真实官方证书查询 / 平台 API / 向量检索；演示模式 `structured_fallback` 不调用模型。

## 14. 建议 GPT 最终验收顺序
1) 登录 → `/api/v1/plans` quota → `/api/v1/agent/tools`；2) 项目页 planner 预览 → confirmation → execute；3) FC：POST `/api/v1/agent/function-calling`（只读三问）；写工具需带 confirmation；4) 项目 context / memory / trace / findings / corrections；5) export 门禁 422；6) 若展示 benchmark/Observatory → 标注未实现。


## §17 Benchmark v3（2026-12-15）
`evals/benchmark_v3.py` → `evals/results_v3/groupC_v3_real.json`（n=30, C 组含证据注入审查+有界纠错完整记录）。结构化 issue_code 映射结果：首次 P 1.000 / R 0.407 / F1 0.579（TP11 FP0 FN16）；最终 TP4 FP0 FN23。低召回源自 issue_code 多为 `other:*`（映射未覆盖），不是模型未发现。llm_calls 42、elapsed 165.6s；tokens/cost=null。详见 `evals/BENCHMARK_V3_REPORT.md`。未跑留出集与 HTTP 门禁复测。


## §18 Benchmark v4 诊断
见 `evals/BENCHMARK_V4_REPORT.md`：v3 findings 编号映射覆盖率低（other:* 为主，model observation field 自由文本）；3 个 clean 样本因模型观察 findings + bench 占位正文被过度审查。本轮未改业务代码/未重跑模型。


## §19 GPT 待修复事项（Quality Gate 接线，2026-12-15 交接）
> 已暂停 Agent4 分类优化 / Advisory 分级 / Quality Gate 接线 / Benchmark 调优。以下问题交给 GPT 最终修复，**不要重复已失败改法**。

### 现状（截至 035f4f9）
- `app/domain/release_review.py::evaluate_review` 返回：`overall_status`/`dimensions`（含 advisory 的完整口径，不可改，WARNING 披露依赖它）、`blocking_status`（不含 advisory）、`delivery_blocking`（`blocking_status ∈ {BLOCKED, NEEDS_REVIEW}`）。
- `app/domain/agent_audit.py::audit_record` 已持久化 `blocking_status`/`delivery_blocking`（每条 audit）；`observation_findings` 对 model category=QUALITY & severity≠HIGH 加 `advisory: True`、status=WARNING。
- **`delivery_blocking` 尚未接入导出门禁**：`tasks_v1.py` 的导出守卫仍按 `compliance_review.state`（STALE/PENDING）→ `pending_compliance_count(task_id)` → `COMPLIANCE_PENDING 422` → 其它既有 release 门禁。
- 历史审查记录（无 `delivery_blocking` 字段）必须安全兼容：缺字段≠放行，沿用其它门禁。

### 已失败改法（禁止重复）
1. 直接 `evaluate_review` 的 overall/dimensions 排除 advisory → 既有测试 `tests/api/test_agent_audit_workspace.py::test_warning_is_disclosed_in_single_section_export` 失败（`/execution.review.overall_status` 期望 `WARNING`，导出要含 advisory 文案）。**已回退**；overall_status 口径不要改，用 blocking_status 另算。
2. 在 `app/api/v1/tasks_v1.py` 导出守卫 `pending = repo.pending_compliance_count(task_id)` 之后加 `if latest_audit.get("delivery_blocking") is True: raise ApiError("COMPLIANCE_PENDING", ...)` → `tests/api/test_release_review.py::test_confirming_red_row_cannot_release_copy` 等 2 个测试期望错误码 **`COMPLIANCE_RELEASE_BLOCKED`** 却得到 `COMPLIANCE_PENDING`。**该 tasks_v1 改动已 git checkout 回退**，未改测试。需在既有 `COMPLIANCE_RELEASE_BLOCKED` 判定的同一函数/同一出口扩展 delivery_blocking（保持原错误码），或先找到 `COMPLIANCE_RELEASE_BLOCKED` 的产出位置（本轮 grep `app/` 未定位到该字符串，可能由 release_review/gate 模块或动态拼接）；再统一。
3. 不要用 `delivery_blocking == False` 短路其它安全条件（pending 红黄行、版本快照、人工复核、权限）。

### 还缺的验收（TestClient HTTP，隔离库）
合法 advisory-only → 200 且报告含 WARNING；关键风险 → 422 COMPLIANCE_PENDING；advisory+关键风险 → 422；快照过期 → 422（COMPLIANCE_REVIEW_STALE/PENDING 等既有码）；纠错后缺证明 → 拒；模型把关键风险标 advisory → 后端仍拒（后端需独立校验 advisory，不能信模型）；历史记录缺字段 → 照旧门禁。
- 目前只做过一次早期 HTTP 实测：组合任务后 `POST /api/v1/tasks/{id}/export` → 422 COMPLIANCE_PENDING pending=4（临时库）。合法样本正常导出未实测。
- 相关测试：`tests/api/test_agent_audit_workspace.py::test_warning_is_disclosed_in_single_section_export`、`tests/api/test_release_review.py::test_confirming_red_row_cannot_release_copy` 必须保持通过。

### Benchmark 当前状态与局限
- v1(原) → v2(口径修正) → v3(结构化 issue_code C 组 n=30) → v4(诊断) 全保留在 `evals/`。
- v3：首次 P 1.000 / R 0.407 / F1 0.579（TP11 FP0 FN16，映射覆盖 11/235 findings）；最终 TP4 FP0 FN23；`other:*` 为主因；llm_calls 42，elapsed 165.6s，tokens/cost=null。
- 未做：留出集、自动纠错独立评估（修正成功率/新增错误/事实保留）、Token/成本、B/C 公平重跑、A/B/C 重测；A .926 与 C 不可直接横比。
