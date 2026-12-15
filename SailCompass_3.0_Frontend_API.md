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
- **`/api/v1/projects/{id}/context`**、**knowledge 索引/检索 API**（`/knowledge`, `/knowledge/index`, `/knowledge/search`）未实现（检索目前只在 planner 的 `evidence.read` 内返回 `citations`：`{project_id, document_id, name, chunk_id, source_type, source_url, version, recorded_at, market, platform, excerpt}`）。
- **`/api/v1/agent/tasks/{id}/findings`、`/corrections`、`/trace`** 未实现（用既有 `/execution`）。
- **`/api/v1/copilot/*`** 未实现。
- Benchmark / evals 未交付。
- 新 SSE 事件（plan_created…）未实现。
