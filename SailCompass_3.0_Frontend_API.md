# SailCompass 3.0 · 后端 API 交接（给前端 / GPT）

> 日期 2026-12-15 · 分支 `feat/v6-baseline` · 最新提交 见 `git log -1`
> 只列**实际已实现**的接口。未实现的字段/接口明确标注「未实现」，不要按不存在的能力写 UI。
> 认证：同源 HttpOnly Session Cookie。`POST /api/v1/auth/session` 登录；带 Cookie 的 POST 需要同源 `Origin` 请求头。
> 错误体统一 `{"error": {"code": "...", "message": "...", "details": {...}}}`。

---

## 1. Planner（计划预览 / 执行）— 已实现

实现：`backend/app/api/v1/planner_v1.py` + `backend/app/domain/planner.py`。
**当前是服务端确定性意图编译 + 结构化工具调用协议，不是模型原生 Function Calling**（不会让模型自由生成工具或参数）。
意图文本只用于编译，**不会**进入任何工具参数。计划存在账号级 JSON 存储（`assistant-plan/v1`），无新表。

### 1.1 POST `/api/v1/planner`（= `POST /api/v1/agent/plans`，等价别名）

请求（`extra="forbid"`，多余字段 422）：

```json
{ "project_id": "c340…b1", "intent": "查看市场、风险和品牌" }
```

- `project_id`：既有任务/项目 id（`^[A-Za-z0-9_-]{1,100}$`），必须是本人可见项目。
- `intent`：1–200 字。当前支持两类：
  - **查询类**（mode=`inspect`）：含 `市场|调研|洞察` → market.read；`listing|标题|文案|卖点` → listing.read；
    `图片|图集|素材` → gallery.read；`品牌|运营方案` → brand.read；`风险|合规|审查|核验|证据` → risk.read；
    `证据|依据|来源|规则|附件|规格|参数|检索` → evidence.read；没有命中读工具但提到 资料|商品|项目|规格|产品 → 只读 project.read。
  - **完整报告**（mode=`report`，意图含 生成|制作|重做|优化|撰写|创建|重跑 + 报告|listing|上架文案|出海方案|标题）：
    固定 `project.read → product → insight → listing → compliance`，`approval_required=true`、`audit_required=true`。
- 明确拒绝（422 `UNSUPPORTED_PLAN`）：删除/发布/导出/跳过/绕过/免审/批准/执行代码/URL、生图/生成图片、混合生成+查询等；
  生图请走 `ImageStudio` 的既有路径（前端已有草稿入口）。

响应 200（预览）：

```json
{
  "plan_id": "uuid4", "project_id": "c340…", "intent": "查看市场、风险和品牌",
  "steps": [{
    "tool": "project.read", "label": "读取当前商品", "dependencies": [],
    "arguments": {"source": "current_project"}, "permission": "owner", "approval_required": false
  }],
  "plan_version": 1, "mode": "inspect", "missing": [],
  "approval_required": false, "audit_required": false, "estimated_cost": null,
  "status": "ready", "task_id": null, "demo": null,
  "results": [{"tool": "project.read", "text": "旅行杯 · 美国 · Amazon"}],
  "confirmation": "64位hex确认凭据（只在预览出现，之后读取一律为空串）",
  "created": 1797310000.0
}
```

- `steps` 是当前执行清单（`tool` / `dependencies` / `arguments`），**没有** step_id/status/error_code 等字段（未实现；见 §6）。
- `status`: `ready` | `missing`（缺资料：`missing: ["目标市场", …]`）| `running` | `done` | `failed`。
- `demo`: 是否演示模式（report 模式为布尔；inspect 模式取项目任务 demo 值，可能为 null）。
- `missing` 非空时 `status="missing"`，执行会 409 `MISSING_INPUT`。

### 1.2 GET `/api/v1/planner/{plan_id}`（= `GET /api/v1/agent/plans/{plan_id}`）

- 读状态；`confirmation` 永远返回 `""`（不泄漏）。
- inspect 完成后 `results` 为**实时重算**的读取结果（不是预览时快照）；每条 `{tool, text}`；`evidence.read` 条目额外带 `citations` 数组。
- report 且 `task_id` 存在：`status/progress/demo` 跟随任务；`done` 时 `results` 追加 `risk.read` 文本；`failed` 时带 `error` 文案。
- 其他账号读取 → 404 `NOT_FOUND`。

### 1.3 POST `/api/v1/planner/{plan_id}/execute`（= `POST /api/v1/agent/plans/{plan_id}/execute`）

请求（`extra="forbid"`）：`{"confirmation": "<预览返回的64位hex>"}`

- 校验确认凭据（constant-time），不匹配 403 `INVALID_APPROVAL`。
- 计划超过 **15 分钟** 或项目已变（重新编译后任意字段不一致）→ 409 `STALE_PLAN`：请重新 POST 预览。
- `missing` 非空 → 409 `MISSING_INPUT`。
- 已执行过（`task_id` 存在或 `status=done`）→ 幂等返回当前显示（不会重复扣费/重复建任务）。
- inspect：同步执行，返回 `status="done"` + `results`。
- report：走既有 `admit_report`（会员额度/幂等/项目数校验）→ 后台四 Agent 流水线（含独立审查、定向纠错、门禁），返回 `status="running"` + `task_id`；之后用 GET 轮询，或沿用既有任务 SSE。
- 报告生成后仍受**服务端正式导出门禁**约束（待处理红黄风险等），本接口不能跳过。

### 1.4 兼容

- `/api/v1/planner/*` 是原有前端对接路径（`ProjectPlanner.vue`、`FloatingAssistant.vue` 已在用），**不要改**。
- `/api/v1/agent/plans*` 是等价别名（同一套实现与返回），仅供新文档/新前端使用。

---

## 2. 工具注册中心 — 已实现（只读目录）

`GET /api/v1/agent/tools`（需要登录；未登录 401 `AUTH_REQUIRED`）

```json
{
  "catalog_version": "1", "protocol": "sailcompass.tool-call/1",
  "total": 21, "enabled": 11, "disabled": 10,
  "report_pipeline": ["project.read","product","insight","listing","compliance"],
  "tools": [{
    "tool_name": "project.read", "display_name": "读取当前商品",
    "description": "…", "input_schema": {"type":"object","properties":{"source":{"type":"string","enum":["current_project"]}},"required":["source"],"additionalProperties":false},
    "output_schema": {"type":"object","properties":{"tool":{"type":"string"},"text":{"type":"string"},"citations":{"type":"array","items":{"type":"object"}}},"required":["tool","text"]},
    "required_permissions": ["owner"], "side_effect_level": "none",
    "approval_required": false, "timeout_seconds": 5, "estimated_cost": null,
    "enabled": true, "version": "1", "dependencies": [], "kind": "tool"
  }, …]
}
```

- `enabled=true`（11 个）= 当前 Planner 可调度：`project.read, evidence.read, market.read, listing.read, gallery.read, brand.read, risk.read, product, insight, listing, compliance`。
- `enabled=false`（10 个，`kind:"catalog_only"`，带 `unavailable_reason`）：`competitor.analysis, sales.forecast, profit.calculate, warehouse.risk, translate.text, brand.operations, image.generate, certificate.verify, report.export, product.selection` —— 服务存在但**尚未接入受限计划执行**，前端不要把它们的 enabled 当可执行。
- `estimated_cost` 全为 `null`（未知，不估算）。

---

## 3. 商品级长期记忆 — 已实现

前缀 `/api/v1/projects/{project_id}/memory`；仅项目所有者（owner 一致，否则 404；未登录 401）。

### GET → 快照

```json
{
  "project_id": "…", "updated_at": 1797310000.0, "confirmed_count": 1,
  "entries": [{
    "memory_id": "mem-…", "kind": "fact|preference|constraint|decision", "key": "market",
    "label": "目标市场", "text": "美国",
    "source": "user_input|user_confirmed|audit_repair",
    "source_ref": {"task_id": "…", "field": "market"},
    "value_hash": "…", "recorded_at": 1797310000.0,
    "status": "active|stale", "stale": false, "editable": false
  }],
  "counts": {"total": 5, "active": 5, "stale": 0, "user_confirmed": 1},
  "limits": {"max_text": 500, "max_stored": 60}
}
```

- `user_input`：来自任务当前资料（实时，不落库；空字段不产生条目）。
- `audit_repair`：`agent_repairs` 的定向修订事实；只有 reviewed + 复审对应当前版本且 review `current` 才 active，否则 `stale:true`（文本带「需复核」）。
- `user_confirmed`：用户显式保存（`editable:true`，可删除）。
- 前端展示建议：`stale` 的条目灰显/加「需复核」，不要当当前事实。

### POST（保存用户确认的记忆） body：`{kind, key, text, label?}`

- `kind ∈ preference|constraint|decision|fact`；`key` 1–40（字母数字下划线连字符中文）；`text` 1–500；`label` ≤40；`extra` 字段 422。
- 200 返回 `{"entry": {归一化条目}, "created": true|false, "snapshot": {同 GET}}`。
- 同 `(kind,key)` 唯一：同文本重复提交 `created:false` 幂等；新文本覆盖旧值 `created:true`。
- 超 `max_stored` → 400 `VALIDATION_ERROR`。

### DELETE `/{memory_id}`

- 200 `{"deleted": "mem-…", "snapshot": {…}}`；不存在/不可删 → 404。

---

## 4. 任务执行 / 审查数据（既有接口，可复用）

- `GET /api/v1/tasks/{task_id}/execution`（既有）：`status`, `review`（`overall_status`, `pending_count` 等），`audits`（`agent_audits` 数组：`audit_id`, `overall_status`, `findings`, `source_versions`, `phase`, `lineage`），`repairs`（`agent_repairs`：`attempt`, `state`, `sections`, `changes`），`runs`, `repair_limit`, `recoverable`。
  - `findings[]`：`finding_id, source_agent, source, field, category, severity, status, confidence, original_content, problem, recommended_fix, evidence[], auto_fixable, requires_human_review, dimension, data_type`。
- `GET /api/v1/tasks/{task_id}/stream`（既有 SSE）：连接内序号、快照补偿、有界重连（Phase 1 已实现）。**没有**新增 plan_created 等细粒度事件类型（未实现，见 §6）。
- 导出、合规工作台、manual processing、版本等接口未改动，见既有文档（`SailCompass_Compliance_API.md` / `docs/api/`）。

---

## 5. 错误码速查（本轮相关）

| HTTP | code | 场景 |
|---|---|---|
| 401 | `AUTH_REQUIRED` | 未登录调用 memory / tools / planner |
| 403 | `INVALID_APPROVAL` | 确认凭据不匹配 |
| 404 | `NOT_FOUND` | 计划/项目/记忆不存在或不属于当前账号 |
| 409 | `STALE_PLAN` | 计划过期(>15min)或项目已变，请重新预览 |
| 409 | `MISSING_INPUT` | 计划有缺失资料 |
| 422 | `UNSUPPORTED_PLAN` | 意图不支持（含删除/发布/导出/跳过审查等） |
| 422 | `VALIDATION_ERROR`(pydantic) | 请求体字段/长度/extra 不合法 |
| 400 | `VALIDATION_ERROR` | memory 业务校验（kind/key/text/上限） |
| 403 | `PLAN_LIMIT_REACHED` | 会员额度（沿用既有） |

---

## 6. 尚未实现 / 不要编写的前端依赖

- **模型原生 Function Calling**（当前是确定性意图编译 + 结构化协议）。
- **计划步骤状态 / step_id / tool_call 记录 / trace_id**：当前 plan 只留 `steps`/`results`；没有 `GET /api/v1/agent/tasks/{id}/tool-calls`，没有 agent Observatory（`/api/v1/admin/agent/metrics`）。
- **cancel / retry 计划接口**：报告任务取消/恢复沿用既有报告页接口（`GET /execution` 里有 `recoverable`/`repair_limit`）。
- **knowledge 索引/检索 API**（`/knowledge`, `/knowledge/index`, `/knowledge/search`）未实现（检索目前只在 planner 的 `evidence.read` 内返回 `citations`：`{project_id, document_id, name, chunk_id, source_type, source_url, version, recorded_at, market, platform, excerpt}`）。
- `/api/v1/projects/{id}/context`、`/api/v1/agent/tasks/{id}/trace|findings|corrections|tool-calls` 已实现（见 §7）。
- **`/api/v1/copilot/*`** 未实现。
- Benchmark / evals 未交付。
- 新 SSE 事件（plan_created…）未实现。


---

## 7. Phase 4 新增只读观测接口（已实现）

全部只读（不修改任何业务状态）；需要登录且 `task.owner_id == 当前账号`，否则 404；未登录 401。缓存头 `private, no-store`。

### 7.1 `GET /api/v1/projects/{project_id}/context`

商品统一上下文（聚合既有真实数据，不新增存储）：

```json
{
  "project_id": "…", "trace_id": "tr-…",
  "user_input": {"product": "保温杯", "market": "美国", "platform": "Amazon",
                  "category": null, "selling_points": "…", "params": "…", "languages": ["English"]},
  "versions": {"product": 1, "insight": 1, "listing": 1, "compliance": 1},
  "sections": {"product": true, "insight": true, "listing": true},
  "report": {"status": "done", "stage": "compliance", "progress": 4, "review_state": "current",
              "audit_status": "PASS", "findings_count": 0, "auto_fixable_count": 0},
  "assets": {"images": 2, "documents": 1, "brand_saved": false, "operations": 0,
             "research": 0, "comparisons": 0, "forecasts": 0},
  "memory": { "…同 GET /memory 快照…" },
  "sources": [{"field": "user_input", "type": "user_input", "note": "…"}]
}
```
- 没有审查记录时 `audit_status: null`，`review_state` 可能是 `"pending"`；**不要显示为 0 风险/通过**。
- `user_input.category/selling_points/params/languages` 未填时为 null（未知）。

### 7.2 `GET /api/v1/agent/tasks/{task_id}/trace`

```json
{
  "task_id": "…", "trace_id": "tr-…", "status": "done|running|failed",
  "current_versions": {"product": 1, "insight": 1, "listing": 1, "compliance": 1},
  "review_state": "current|stale|pending|…",
  "steps": [{
    "step_id": "execution_id", "tool_call_id": "execution_id", "tool_name": "product|insight|listing|compliance",
    "agent_id": "agent_1", "agent_name": "产品分析", "phase": "generate|repair|revalidate|re-audit",
    "status": "running|completed|failed", "attempt": 0, "execution_id": "…", "run_id": "…",
    "started_at": 1797…, "finished_at": 1797…, "duration_ms": 1500, "error_code": "",
    "input_versions": {"…"}, "output_version": 1, "demo": true,
    "result_reference": "section:product@1"
  }],
  "tool_calls": [{"tool_call_id": "…", "tool_name": "product", "kind": "agent", "agent_name": "…",
                   "phase": "generate", "status": "completed", "attempt": 0, "started_at": …, "finished_at": …,
                   "duration_ms": 1500, "error_code": "", "result_reference": "section:product@1"}],
  "findings": [ "…同 7.3 的 findings 元素…" ],
  "corrections": [ "…agent_repairs 原样：attempt, audit_id, state, finding_ids, sections, input_versions, changes[{section,from_version,to_version,before,after}], followup_audit_id, output_versions, error_code…" ],
  "audits": [{"audit_id": "…", "audit_version": 1, "phase": "initial|re-audit", "overall_status": "…",
               "source_versions": {"…": 1}, "reviewed_at": 1797…}],
  "latest_audit_id": "…"
}
```
- `steps` 来自 `task.result.agent_runs`（每次 Agent 执行尝试一行）；读取类计划（inspect）步骤**不落盘**，因此不会出现在这里。
- `status` 枚举沿用既有：`running|completed|failed`（没有 pending/awaiting_approval 等新枚举）。
- 无执行记录时 `steps: []`、`latest_audit_id: null`。

### 7.3 `GET /api/v1/agent/tasks/{task_id}/findings`

```json
{
  "task_id": "…", "audit_id": "a1", "overall_status": "BLOCKED", "phase": "initial",
  "review_state": "current", "source_versions": {"product": 1, "insight": 1, "listing": 1},
  "count": 1,
  "findings": [{
    "finding_id": "f1", "source_agent": "agent_3", "source": "listing", "source_section": "listing",
    "source_version": 1, "category": "COMPLIANCE", "problem_type": "COMPLIANCE", "severity": "HIGH",
    "status": "BLOCKED", "confidence": "UNVERIFIED", "dimension": "…", "data_type": "RULE_CHECK",
    "original_content": "FDA-approved", "problem": "…", "reason": "…", "recommended_fix": "…",
    "correction_suggestion": "…", "evidence": [{"data_type": "RULE_CHECK", "value": "…"}],
    "evidence_ids": ["ev-…"], "auto_fixable": true, "auto_fix_allowed": true,
    "requires_human_review": false, "human_review_required": false
  }]
}
```
- 取 `agent_audits` 的**最后一条**（最新审查）；未审查时 `audit_id: null, findings: [], count: 0`。
- 既有字段原样保留；Phase 4 命名（`problem_type`/`source_section`/`source_version`/`evidence_ids`/`correction_suggestion`/`auto_fix_allowed`/`human_review_required`）是映射，不是新数据。

### 7.4 `GET /api/v1/agent/tasks/{task_id}/corrections`

`{"task_id", "repair_limit": 2, "count": 1, "repairs": [ …agent_repairs… ]}`。
只读查询；**没有** `POST …/corrections` 触发接口（自动纠错在流水线内：`_repair_after_audit`，最多 `repair_limit` 轮）。

### 7.5 `GET /api/v1/agent/tasks/{task_id}/tool-calls`

`{"task_id", "count": 2, "tool_calls": [ …同 trace.tool_calls… ]}`。


---

## 8. Phase 4b 计划步骤状态机 + 取消 / 重试（已实现）

端点（登录 + 计划归属；否则 404/401）：

### 8.1 `GET /api/v1/agent/plans/{plan_id}/steps`

```json
{
  "plan_id": "…", "task_id": "…|null", "trace_id": "tr-…", "mode": "inspect|report",
  "plan_status": "ready|missing|running|done|failed", "state": "pending|running|awaiting_approval|completed|failed|cancelled",
  "approval_required": true,
  "steps": [{
    "step_id": "step-1", "tool_call_id": "call-…", "tool_name": "project.read",
    "label": "读取当前商品", "dependencies": [], "approval_required": false,
    "status": "pending|running|completed|failed|cancelled", "attempt": 0, "phase": null,
    "started_at": null, "finished_at": null, "duration_ms": null, "error_code": "",
    "execution_id": null, "output_version": null, "result_reference": null
  }],
  "counts": {"pending": 4, "running": 0, "completed": 1, "failed": 0, "cancelled": 0}
}
```

派生规则（只读，无新存储）：
- 计划刚预览：`approval_required=true` → `state="awaiting_approval"`，全部步骤 `pending`；
- inspect 执行完成后：`state="completed"`，步骤全 `completed`（**读取步骤没有逐条耗时**：started_at/finished_at/duration_ms 均为 null）；
- report：`project.read` → completed；product/insight/listing/compliance 取 `task.result.agent_runs` 里该段最新一条：
  `state=completed|failed|running`，`attempt=retry_count`，带 started_at/finished_at/duration_ms/execution_id/output_version；
- 任务 failed 且有 `agent_stops[last].reason=="CANCELLED"` → `state="cancelled"`，未完成步骤也标 cancelled。
- `counts` 只统计 pending/running/completed/failed/cancelled 五类（没有 awaiting_approval 的单步状态，它在顶层 `state`）。

### 8.2 `POST /api/v1/agent/plans/{plan_id}/cancel`

- 200 `{"plan_id","task_id","cancelled":true,"state":"cancelled"}`——复用既有 `POST /api/v1/tasks/{id}/cancel`（租约校验）。
- 409 `PLAN_NOT_RUNNING`：计划未执行 / 任务已结束（含已完成、已失败）。
- 401 未登录，404 非本人计划。

### 8.3 `POST /api/v1/agent/plans/{plan_id}/retry`

- 仅 `task.status == "failed"` 时允许：200 `{"plan_id","task_id","retried":true,"result":{…既有 retry_task_v1 返回…}}`。
- 409 `PLAN_NOT_RETRYABLE`：未执行 / 非失败状态。
- 复用 `retry_task_v1`：失败段恢复 + 上游 `input_versions` 校验（可能 409 `STALE_CHECKPOINT` / `MISSING_PREREQUISITE` / `RETRY_IN_PROGRESS`，沿用既有错误码）。
- 取消后重试：任务变成 failed 即可 retry（演示：取消 → 重试 → 完成）。

### 8.4 仍未实现（不要依赖）

模型原生 Function Calling、新的 SSE 事件（plan_created…）、`/knowledge*`、`/copilot/*`、`/admin/agent/metrics`、POST corrections。


## 10. Phase 4d · 真实模型验证（仅记录，无新接口）

- `POST /api/v1/agent/function-calling` 在本机真实 DeepSeek 配置下 3 个场景均返回 `mode:"native_tool_calling"`、`rounds:2`：
  `inventory_coverage`（coverage_days 5.0）、`read_product_context`、`compliance_risk_query`（无审查时 `audit_status:null`）。
- 脱敏结果：`docs/verification/sc30/function-calling-real-2026-12-15.json`。
- 前端可依赖的 `tool_calls[]` 字段：`tool_call_id, tool_name, arguments, status(completed|rejected|failed), error_code, result, duration_ms, started_at`。
- 注意：真实模型实验是脚本直调同一实现，不是通过 HTTP 端点；端点行为由 Mock 测试覆盖（6 passed）。


## 11. Phase 5a-1 · 统一 Tool Registry + evidence_read（已实现）

- 唯一工具定义来源：`domain/tool_registry.py`。`function_calling.TOOL_SPECS` 现由 `tool_registry.openai_tools()` 导出（同一份），不再有第二套。
- `GET /api/v1/agent/tools` 返回新增字段：`fc_tools`（供模型原生 Function Calling 调用的工具名，现为 4 个）、每个工具 `exposed_to_fc` (bool)。
- FC 工具名（`function.name`，OpenAI 限制 `[a-zA-Z0-9_-]`）：`read_product_context`、`inventory_coverage`、`compliance_risk_query`、`evidence_read`。
- 新增 `evidence_read`：参数 `{"query": "1..200 字"}`。结果 `{"status":"ok|empty|unavailable","retrieval":"keyword_extractive","citations":[{project_id,document_id,name,chunk_id,source_type,source_url,version,recorded_at,market,platform,excerpt}],"count":n,"note":"…"}`。
  - 关键词/摘录检索（extractive，**非向量语义检索**）；无匹配 → `status:"empty", citations:[]`。
  - 权限：owner + 项目归属由后端 ctx 绑定（模型不能传 owner/project）；不属于本人 → `error_code:"PROJECT_SCOPE"`。
  - 依赖队友 `domain/project_evidence.py`（工作区未提交）；未就绪时 `status:"unavailable", citations:[]`（不报错）。
- 错误码不变：TOOL_NOT_ALLOWED / MISSING_ARGUMENT / UNKNOWN_ARGUMENT / INVALID_ARGUMENT / INVALID_ARGUMENTS / TOOL_CALL_LIMIT / MAX_ROUNDS_EXCEEDED / MODEL_CALL_FAILED；新增 PROJECT_SCOPE。
- `POST /api/v1/agent/function-calling` 响应 `tool_calls[]` 结构不变；真实模型复验：3 场景仍 `mode:"native_tool_calling"`。


## 12. Phase 5a-2 · listing_generate 工具（已实现）

- FC 工具名：`listing_generate`（现 5 个 FC 工具：read_product_context / inventory_coverage / compliance_risk_query / evidence_read / listing_generate）。
- 入参：可选 `requirement`（≤300 字）；`project_id` 不在工具参数里（服务端 ctx 绑定）。
- `POST /api/v1/agent/function-calling` 请求体新增可选 **`confirmation`**（来自 `POST /api/v1/planner` 预览返回的 64 位 hex 凭据；同项目且 15 分钟内有效）。
- 无有效确认 → 工具调用记录 `status:"rejected", error_code:"CONFIRMATION_REQUIRED"`。
- 成功结果（`tool_calls[].result`）：`{status:"completed", tool:"listing_generate", listing_version, previous_version, input_versions:{product,insight,listing}, result_reference:"section:listing@N", chars, excerpt, review_state:"stale", note}`。
- 缺失市场洞察 → `{status:"missing_input", missing:["市场洞察（insight）"]}`（不算错误）。
- 新版本保存后 `compliance_review.state = "stale"` → 旧审查快照失效，导出需重新独立审查（422 门禁不变）。
- 错误码新增：`CONFIRMATION_REQUIRED`；`INVALID_ARGUMENT`（requirement 非法）、`EMPTY_RESULT`。
- **未实现**：`compliance_review` 工具（独立审查）、Agent 4 工具化，均尚未提供。

### Phase 5a-2b 变更（API）

- `POST /api/v1/agent/function-calling` 新增可选 **`idempotency_key`**（≤100 字）：同 owner+project 同 key 的重复请求直接返回首次响应，并带 `idempotent_replay: true`（不重复调用模型、不重复写 Listing 版本）。
- 确认凭据绑定收紧：`confirmation` 必须来自 **report 模式计划**（步骤含 Agent 的 `listing`）且同项目、15 分钟内；inspect（查询型）计划的凭据不能授权 `listing_generate` → 记录 `status:"rejected", error_code:"CONFIRMATION_REQUIRED"`。
- 同一轮 Function Calling 循环内 `listing_generate` 只能执行一次；再次调用 → `status:"rejected", error_code:"DUPLICATE_TOOL_CALL"`。
- 仍未实现：`compliance_review` 工具；listing_generate 的会员额度预留/结算。


## 13. Phase 5a-2b · listing_generate 额度/幂等/确认绑定

- listing_generate 现在消耗 **1 次当月「AI 分析」额度**（与任务创建的 analyses_this_month 同池；`GET /api/v1/plans` 的 quota.usage.analyses_this_month 会计入）。
- 幂等：同 owner+project+tool+requirement 重放 → 返回既有结果并带 `idempotent_replay: true`（不重调模型、不重复扣费）。
- 确认凭据绑定：同一 `confirmation` 首次用于某组 (project, tool, requirement) 后，换 requirement 再用 → 调用的 `error_code:"CONFIRMATION_BINDING_MISMATCH"`。
- 新错误码：`PLAN_LIMIT_REACHED`（额度用尽）、`CONFIRMATION_BINDING_MISMATCH`、`EMPTY_RESULT`。
- 成功结果新增 `quota_settled: true`。
- 真实模型验证（deepseek-chat，复制库执行）：listing v2→v3、review_state stale、analyses 9→10；见 docs/verification/sc30/listing-tool-real-2026-12-15.json。
- 仍未提供：`compliance_review` 工具。


## 14. Phase 5a-2c · compliance_review 工具（已实现）

- FC 工具增至 6：read_product_context / inventory_coverage / compliance_risk_query / evidence_read / listing_generate / compliance_review。
- `compliance_review`：入参 `{}`（无参数）；需要有效 `confirmation`（与 listing_generate 同一确认可依次调用）；消耗 1 次当月 AI 分析额度。
- 语义：**实际执行新的独立审查**（Agent 4：compliance_check → 审查快照 → compliance 版本 → `compliance_review.state="current"`）；`compliance_risk_query` 只是只读查询。
- 结果 `tool_calls[].result`：`{status:"completed", tool:"compliance_review", audit_id, audit_status:"PASS|WARNING|NEEDS_REVIEW|BLOCKED", review_state:"current", source_versions:{product,insight,listing}, findings_count, risk_count, result_reference:"audit:<audit_id>", human_review_required, quota_settled:true, note}`。
- 幂等：digest 含 product/insight/listing 版本 → 同版本重放 `idempotent_replay:true`（不重复扣费）；版本变化后需重新审查（新 digest 新扣费）。
- 错误码：新增 `AUDIT_STALE`（审查期间正文版本变化）；沿用 `CONFIRMATION_REQUIRED`/`CONFIRMATION_BINDING_MISMATCH`/`PLAN_LIMIT_REACHED`。
- 主动重新生成：两个工具的可选参数 `regenerate`（1..64 字，非空字符串 nonce）。不传 → 幂等重放；传新 nonce（且使用新的确认凭据）→ 新的一次执行/新版本/再扣额度。
- 门禁实测（临时库）：待处理风险 pending=4 时 `POST /api/v1/tasks/{id}/export` → 422 `COMPLIANCE_PENDING`。
- listing_generate 的幂等 digest 也纳入了 product/insight 版本 → 原始资料/市场分析更新后不会复用旧 Listing。
- 真实组合任务（deepseek-chat，临时库）：listing v2→v3、audit BLOCKED（9 findings、4 pending risks）、review_state current、snapshots 2；见 docs/verification/sc30/agent-combo-real-2026-12-15.json。


---

## 15. Phase 6a · 并发幂等与额度预留续期

- 同一 digest 并发请求：只允许 1 个进入执行；其余在工具记录里 `status:"rejected", error_code:"TOOL_CALL_IN_PROGRESS"`（可稍后重试或读取已完成结果）。
- 已完成 → `idempotent_replay:true` + 历史 result；失败/释放/过期占用（异常退出）→ 可安全重试（重新领取）；执行中心跳延长预留（默认 600s）。
- 新错误码：`TOOL_CALL_IN_PROGRESS`。
- 仍未提供：Function Calling 路径下的自动纠错（`_repair_after_audit` 仍只在 pipeline 全流程内）。


## 16. Phase 6b · compliance_review 的 auto_fix（有界自动纠错）

- `compliance_review` 新增可选参数 `auto_fix`（boolean，默认 **true**）：独立审查后，若存在 `auto_fixable` 的结构化问题 → 复用 `repair_agent_output` 定向修正 → 保存新内容版本 → 自动重新独立审查（re-audit）。默认最多 **2 轮**（`repair_budget()`，环境变量 `SAILCOMPASS_MAX_REPAIR_ATTEMPTS` 可调），总耗时预算 120s；无进展（内容未变化）立即停止。
- 结果新增 `auto_fix` 字段：
```json
"auto_fix": {"attempts": 1,
  "events": [{"attempt": 1, "state": "reviewed|unchanged|failed", "changed": ["listing"], "sections": ["listing"], "followup_audit_id": "…"}],
  "stopped": "NOTHING_TO_FIX|TIME_BUDGET|REPAIR_LIMIT|NO_AUDIT"}
```
- 纠错记录写在任务 `result.agent_repairs[]`（`attempt, audit_id, state, finding_ids, sections, input_versions, changes:[{section, from_version, to_version, before, after}], followup_audit_id, output_versions, origin:"function_calling"`）——通过既有 `GET /api/v1/tasks/{id}/execution` 或 `GET /api/v1/agent/tasks/{id}/corrections` 读取。
- 响应字段（顶层）与之前相同：`audit_id / audit_status / source_versions / findings_count / risk_count / human_review_required / review_state` 为**最终（纠错后）**状态。
- 边界：只处理 `auto_fixable` 的问题；不能自动编造证明、不能改人工复核状态；`auto_fix:false` → 仅审查。
- 真实 DeepSeek 实验：v3（含 24h/100%防漏/FDA/750mL）→ Agent4 BLOCKED → 定向修正 v4（500 mL，删认证）→ re-audit BLOCKED（11 findings，risk 6，待人工）。日志 `docs/verification/sc30/agent-auto-repair-real-2026-12-15.json`。
