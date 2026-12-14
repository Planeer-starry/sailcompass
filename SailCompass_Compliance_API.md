# SailCompass 合规检测 · 前端对接 API 文档（M47）

> 版本：v1（2026-12-14）· 后端实现分支：`feat/m47-compliance-upgrade`
> 统一前缀：`/api/v1`　认证：同源会话 Cookie（`POST /api/v1/auth/session` 登录后自动携带）
> 本文档面向前端开发人员，字段结构与真实实现一致；示例为字段样例，非真实数据。

---

## 0. 通用约定

### 0.1 响应信封

成功：

```json
{ "success": true, "data": { }, "message": "操作成功" }
```

失败（沿用项目既有错误结构）：

```json
{ "success": false, "error": { "code": "INVALID_STATUS_TRANSITION", "message": "当前风险状态 pending 不允许流转到 verified" } }
```

> 说明：新接口成功响应带 `success/data/message`；失败由全局 `ApiError` 处理器输出 `{error:{code,message,details}}`。
> 前端判断成功可看 `success === true` 或 HTTP 2xx，失败看 `error.code`。

### 0.2 鉴权

| 场景 | HTTP | code |
|---|---|---|
| 未登录 / 会话失效 | 401 | `AUTH_REQUIRED` / `SESSION_EXPIRED` |
| 非管理员访问管理员接口（复核） | 403 | `FORBIDDEN` |
| 访问他人任务/风险/报告 | 404 | `NOT_FOUND` / `RISK_NOT_FOUND` / `REPORT_NOT_FOUND`（不泄露存在性） |
| 处理人不存在 | 400 | `HANDLER_NOT_FOUND` |
| 整改处理人自审 | 403 | `SELF_REVIEW_FORBIDDEN` |

- 管理员**不能**查看他人报告（沿用既有可见性规则）；但**可以**执行人工复核（复核按 remediation_id，不要求任务可见）。
- 任务归属参数：多数接口需要 `task_id`；跨账号访问返回 404。

### 0.3 时间格式

- 所有时间戳字段为带时区 ISO 8601：`2026-12-14T21:50:00+08:00`。
- 日期筛选（如报告/统计）`from`/`to` 使用 `YYYY-MM-DD`（北京时间，含起止日）。

### 0.4 分页

- `GET /api/v1/compliance/risks` 使用 `page`（默认 1）+ `page_size`（默认 20，范围 1–100），返回 `{items, page, page_size, total}`。
- 其他列表（evidence / remediations / reviews / timeline / reports）一次返回全部（体量小），返回 `{items, total}`。
- 游标分页未在本模块实现（已存在的 `account-directory` / `audit-records` 仍走原契约）。

### 0.5 状态枚举（7 状态机）

| 值 | 含义 | 中文建议展示 |
|---|---|---|
| `pending` | 待处理 | 待处理 |
| `processing` | 处理中 | 处理中 |
| `awaiting_review` | 已整改，待复核 | 已整改待复核 |
| `verified` | 已复核通过 | 已复核通过 |
| `rejected` | 复核不通过 | 复核不通过 |
| `further_review` | 需进一步复核 | 需进一步复核 |
| `no_action_required` | 已核查，无需整改 | 无需整改 |

合法流转：

```
pending → processing | no_action_required
processing → awaiting_review | no_action_required
awaiting_review → verified | rejected | further_review
rejected → processing            （重新整改）
further_review → awaiting_review （补充材料后再审）
verified → （终态）
no_action_required → （终态）
```

> 关键：**已整改 ≠ 已复核通过**；无风险 ≠ 已整改。
> 旧接口 `PATCH /api/v1/tasks/{task_id}/compliance/{row_key}` 只改旧中文 `status`（待处理/已整改/不适用/已确认），**不会**修改新 7 状态 `processing_status`，因此无法绕过复核流程。

### 0.6 风险等级

`risk_level` 沿用既有中文值：`红` / `黄` / `绿`。

### 0.7 证据枚举

`evidence_type`（8 种）：
`user_material` 用户上传资料 · `product_spec` 商品参数 · `listing_text` Listing 原文 ·
`web_search` 联网搜索 · `official_rule` 官方规则 · `ai_analysis` AI 分析 ·
`manual_supplement` 人工补充 · `test_report` 检测报告

`source_type`（4 类）：`user` 用户提供 · `external` 外部来源 · `ai` AI 推断 · `manual` 人工复核依据

> 约束：`evidence_type=official_rule` 且 `source_type=ai` → 400 `INVALID_EVIDENCE_SOURCE`（AI 内容不能标为官方证据）。

### 0.8 复核结果枚举

`approved` 通过 · `rejected` 不通过（**必须**带 `review_comment`）· `additional_material` 需补充材料

### 0.9 报告类型 / 状态

`report_type`：`full` 完整合规审查报告 · `remediation` 风险整改报告 · `review` 合规复核报告
`report_status`：`passed` 通过 · `blocked` 未通过（`blocked_reasons` 列出原因）

---

## 1. 风险管理

### 1.1 风险统计

`GET /api/v1/compliance/risks/statistics?task_id=&risk_level=&status=&from=&to=`

- 登录即可；带 `task_id` 时校验任务归属（跨账号 404）。
- 实时从数据库计算；**处理率**与**复核通过率**分别计算。

响应 `data`：

```json
{
  "total": 2, "high": 1, "medium": 1, "low": 0,
  "pending": 2, "processing": 0, "awaiting_review": 0,
  "verified": 0, "rejected": 0, "further_review": 0, "no_action_required": 0,
  "processing_rate": 0.0,
  "review_pass_rate": 0.0,
  "by_level": { "红": 1, "黄": 1, "绿": 0 },
  "by_status": { "pending": 2, "processing": 0, "awaiting_review": 0, "verified": 0,
                 "rejected": 0, "further_review": 0, "no_action_required": 0 }
}
```

口径：
- `processing_rate = (verified + processing + awaiting_review + rejected + further_review) / total`
- `review_pass_rate = verified / (verified + rejected + further_review)`（分母 0 时为 0）

### 1.2 风险清单

`GET /api/v1/compliance/risks?task_id=&risk_level=&status=&page=1&page_size=20`

响应 `data`：

```json
{ "items": [ { "risk_id": "r-red", "task_id": "t1", "item": "标题含绝对化用语", "risk_level": "红",
               "basis": "中国广告法第九条", "action": "删除绝对化用语", "need_verify": "",
               "processing_status": "pending", "source_ok": true } ],
  "page": 1, "page_size": 20, "total": 2 }
```

> `risk_id` 即既有合规行的 `row_key`（`item+basis` 的稳定哈希或行键）。无 `task_id` 时返回空列表（需带任务）。

### 1.3 风险详情

`GET /api/v1/compliance/risks/{risk_id}?task_id=`

响应 `data` 同清单条目字段。

### 1.4 分配处理人

`PATCH /api/v1/compliance/risks/{risk_id}/assign`

请求：

```json
{ "task_id": "t1", "handler_id": "m47-user" }
```

- `handler_id` 可为用户名或用户 ID（必须是已存在用户）。
- 首次分配（pending）→ 状态自动进入 `processing`；已处理中的风险再次分配 → 只记时间线（`reassigned`）。

响应 `data`：

```json
{ "risk_id": "r-red", "handler_id": "m47-user", "processing_status": "processing" }
```

---

## 2. 证据管理

### 2.1 查询证据链

`GET /api/v1/compliance/risks/{risk_id}/evidence?task_id=`

响应 `data`：

```json
{ "items": [ { "evidence_id": "ev-1a2b", "project_id": "t1", "task_id": "t1", "risk_id": "r-red",
               "evidence_type": "product_spec", "evidence_name": "商品参数表",
               "evidence_content": "316 不锈钢 500ml", "source_url": "",
               "source_type": "user", "source_agent": "", "source_file_id": "",
               "captured_at": "2026-12-14T21:50:00+08:00", "source_version": "",
               "verification_status": "unverified", "created_at": "2026-12-14T21:50:00+08:00" } ],
  "total": 1 }
```

### 2.2 新增证据

`POST /api/v1/compliance/risks/{risk_id}/evidence`（201）

请求（除 `task_id`、`evidence_type` 外均可选）：

```json
{ "task_id": "t1", "evidence_type": "official_rule", "evidence_name": "广告法第九条",
  "evidence_content": "……", "source_type": "external",
  "source_url": "https://www.gov.cn/...", "captured_at": "2026-12-14T10:00:00+08:00",
  "source_agent": "", "source_file_id": "", "source_version": "",
  "verification_status": "unverified" }
```

- `captured_at` 缺省自动填当前时间。
- 错误：`INVALID_EVIDENCE_TYPE`、`INVALID_SOURCE_TYPE`、`INVALID_EVIDENCE_SOURCE`（400）。

响应 `data`：单条证据对象（同 2.1 条目）。

---

## 3. 整改管理

### 3.1 创建整改任务

`POST /api/v1/compliance/risks/{risk_id}/remediations`（201）

请求：

```json
{ "task_id": "t1", "handler_id": "m47-user",
  "remediation_action": "删除标题中的绝对化用语", "remediation_notes": "",
  "attachment_ids": [] }
```

- `handler_id` 必填且必须存在（用户名或 ID）→ 否则 400 `HANDLER_NOT_FOUND`。
- 首次创建后风险 `processing_status` 自动 `pending → processing`。
- 同一风险可多次创建（历史保留）。

响应 `data`：

```json
{ "remediation_id": "rem-1a2b", "risk_id": "r-red", "project_id": "t1", "task_id": "t1",
  "handler_id": "user-9f2f...", "remediation_action": "删除标题中的绝对化用语",
  "remediation_notes": "", "attachment_ids": [], "remediation_status": "draft",
  "submitted_at": "", "created_at": "...", "updated_at": "..." }
```

> 注意：`handler_id` 响应值为**归一化后的用户主键 ID**（入参可用用户名）。

### 3.2 整改列表

`GET /api/v1/compliance/risks/{risk_id}/remediations?task_id=`

响应 `data`：`{ "items": [ ...remediation 对象 ], "total": N }`（按创建时间升序）。

### 3.3 提交整改

`POST /api/v1/compliance/remediations/{remediation_id}/submit`

请求（字段均可选，用于更新）：

```json
{ "remediation_action": "已删除绝对化用语", "remediation_notes": "已同步供应商",
  "attachment_ids": ["file-1", "file-2"] }
```

校验：
- 整改措施为空 → 400 `REMEDIATION_ACTION_REQUIRED`
- 无附件 → 400 `ATTACHMENT_REQUIRED`
- 风险状态非 `processing`（如已 `awaiting_review`）→ 400 `INVALID_STATUS_TRANSITION`

成功后：`remediation_status = submitted`，风险 `processing_status = awaiting_review`。

错误：`REMEDIATION_NOT_FOUND`（404，含非本人）。

---

## 4. 人工复核

### 4.1 复核

`POST /api/v1/compliance/remediations/{remediation_id}/review`

请求：

```json
{ "review_result": "approved", "review_comment": "整改到位", "review_evidence_ids": ["ev-1a2b"] }
```

- **仅管理员**（403 `FORBIDDEN`）。
- 整改处理人本人复核 → 403 `SELF_REVIEW_FORBIDDEN`（按归一化用户 ID 比对）。
- `rejected` 未填 `review_comment` → 400 `REVIEW_COMMENT_REQUIRED`。
- 风险状态必须为 `awaiting_review`，否则 400 `INVALID_STATUS_TRANSITION`。
- 结果映射：`approved → verified`；`rejected → rejected`；`additional_material → further_review`。

响应 `data`：

```json
{ "review_id": "rv-1a2b", "risk_id": "r-red", "remediation_id": "rem-1a2b", "task_id": "t1",
  "reviewer_id": "user-admin", "review_result": "approved", "review_comment": "整改到位",
  "review_evidence_ids": ["ev-1a2b"], "reviewed_at": "2026-12-14T21:55:00+08:00",
  "created_at": "2026-12-14T21:55:00+08:00" }
```

### 4.2 复核记录

`GET /api/v1/compliance/risks/{risk_id}/reviews?task_id=`

响应 `data`：`{ "items": [ ...review 对象 ], "total": N }`（按时间升序；每次复核独立一条）。

---

## 5. 风险处理时间线

`GET /api/v1/compliance/risks/{risk_id}/timeline?task_id=`

响应 `data`：

```json
{ "items": [ { "log_id": "tl-1a2b", "project_id": "t1", "risk_id": "r-red", "task_id": "t1",
               "operator_id": "user-9f2f", "operator_type": "user",
               "action_type": "reviewed", "old_value": "awaiting_review", "new_value": "verified",
               "description": "人工复核：approved（整改到位）",
               "created_at": "2026-12-14T21:55:00+08:00" } ],
  "total": 4 }
```

- 按 `created_at` **倒序**（最新在前）。
- `operator_type`：`user` / `agent` / `system`。
- `action_type` 取值：`status_change` · `reassigned` · `evidence_added` · `remediation_created` · `remediation_submitted` · `reviewed`。
- **append-only**：无修改/删除接口。

---

## 6. 批量处理

### 6.1 批量分配处理人

`POST /api/v1/compliance/risks/batch-assign`

```json
{ "task_id": "t1", "risk_ids": ["r-red", "r-yellow"], "handler_id": "m47-user" }
```

响应 `data`（支持部分成功）：

```json
{ "total": 3, "success": 2, "failed": 1,
  "results": [ { "risk_id": "r-red", "ok": true, "processing_status": "processing", "handler_id": "m47-user" },
               { "risk_id": "no-such", "ok": false, "error": { "code": "RISK_NOT_FOUND", "message": "风险不存在" } } ] }
```

### 6.2 批量提交整改

`POST /api/v1/compliance/risks/batch-submit`

```json
{ "task_id": "t1",
  "items": [ { "risk_id": "r-red", "remediation_action": "已整改", "attachment_ids": ["a1"] },
             { "risk_id": "r-yellow", "remediation_action": "已整改" } ] }
```

- 逐条走与单条提交相同的校验：缺附件/缺措施/状态不对都会单项失败。
- 不传 `remediation_id` 时取该风险最近一条整改记录；可显式传 `remediation_id`。

响应 `data`：`{ "total": 2, "success": 1, "failed": 1, "results": [ { "risk_id", "ok", "remediation"| "error" } ] }`

### 6.3 批量查询状态

`POST /api/v1/compliance/risks/batch-status` → `{ "task_id": "t1", "risk_ids": ["r-red"] }`

响应 `data`：

```json
{ "total": 1, "results": [ { "risk_id": "r-red", "ok": true, "processing_status": "processing",
                             "risk_level": "红", "latest_remediation_status": "draft",
                             "remediations_count": 1 } ] }
```

### 6.4 批量导出风险清单（CSV）

`GET /api/v1/compliance/risks/export?task_id=t1`

- 返回 `text/csv`（UTF-8 BOM），文件名 `compliance-risks-<taskid前12位>.csv`。
- 列：`risk_id,item,risk_level,processing_status,basis,action,need_verify`。

---

## 7. AI 整改助手

`POST /api/v1/compliance/risks/{risk_id}/suggest-remediation`

请求：

```json
{ "task_id": "t1", "use_ai": true }
```

- `use_ai=true` 且服务端模型可用 → 调模型并解析 JSON；失败/超时 → 自动回退规则建议（不报错）。
- `use_ai=false` → 直接规则建议。
- **只读**：不改变风险状态、不创建整改记录；AI 不伪造证书/检测报告。

响应 `data`：

```json
{ "risk_id": "r-red", "task_id": "t1", "risk_item": "标题含绝对化用语", "risk_level": "红",
  "risk_basis": "中国广告法第九条", "risk_action": "删除绝对化用语", "risk_need_verify": "",
  "root_cause": "中国广告法第九条",
  "remediation_steps": ["按合规建议执行：删除绝对化用语", "完成整改后上传整改证明附件并提交复核"],
  "required_documents": ["第三方检测报告（按目标市场要求）", "供应商资质与材质证明"],
  "suggested_listing_changes": ["删除或改写涉及「标题含绝对化用语」的表述，并保留可核实依据"],
  "verification_requirements": ["确认目标市场与平台的现行规则版本", "人工复核整改材料完整且与风险项对应"],
  "limitations": ["本次为规则建议（未调用模型或模型不可用），不构成法律意见"],
  "source": "rule", "demo": true }
```

`source`: `ai` | `rule`；`demo`: 真实模型为 `false`，规则回退为 `true`。

---

## 8. 合规报告（P0）

### 8.1 生成报告

`POST /api/v1/compliance/reports/generate`（201）

```json
{ "task_id": "t1", "report_type": "full", "format": "pdf" }
```

- `report_type`：`full` / `remediation` / `review`
- `format`：`pdf`（默认）/ `markdown`
- 真实数据生成，落盘 `COMPLIANCE_REPORT_DIR`（默认 `backend/data/compliance_reports/`）。
- 门槛：有未解决风险（pending / processing / awaiting_review / rejected / further_review）→ `report_status="blocked"` + `blocked_reasons`；`review` 报告不得标记通过。`full` 报告仍可生成，但明确标识未解决风险。

响应 `data`：

```json
{ "report_id": "rpt-1a2b", "report_type": "review", "project_id": "t1", "task_id": "t1",
  "generated_by": "user-9f2f", "generated_at": "2026-12-14T22:00:00+08:00",
  "report_status": "blocked",
  "blocked_reasons": ["存在 2 项风险状态为 pending，尚未完成整改与复核"],
  "file_path": "……/compliance_reports/rpt-1a2b.pdf",
  "report_version": 1,
  "summary": { "stats": { "...": "同 statistics data" }, "by_status": { "pending": 2 } } }
```

### 8.2 报告列表

`GET /api/v1/compliance/reports?task_id=&report_type=`

响应 `data`：`{ "items": [ report对象 ], "total": N }`（按生成时间倒序）。

### 8.3 报告详情

`GET /api/v1/compliance/reports/{report_id}`

响应 `data`：report 对象（同 8.1）。跨账号 → 404 `REPORT_NOT_FOUND`。

### 8.4 下载报告

`GET /api/v1/compliance/reports/{report_id}/download`

- 返回文件流：PDF `application/pdf` 或 Markdown `text/markdown; charset=utf-8`。
- 响应头：`Content-Disposition: attachment; filename="rpt-xxx.pdf"`、`Cache-Control: private, no-store`、`X-Content-Type-Options: nosniff`。
- 前端可直接 `window.open` / `<a download href="...">`（同源 Cookie 自动携带）。
- 文件缺失 → 404 `REPORT_FILE_MISSING`。

---

## 9. Agent 审查记录

### 9.1 四 Agent 执行记录

`GET /api/v1/compliance/tasks/{task_id}/agents`

响应 `data`：

```json
{ "task_id": "t1", "status": "done", "workflow_version": 2,
  "sections": [ { "section": "product", "label": "产品分析", "has_content": true, "content_length": 120, "version": 1 },
                { "section": "insight", "label": "市场洞察", "has_content": true, "content_length": 300, "version": 1 },
                { "section": "listing", "label": "Listing 优化", "has_content": true, "content_length": 280, "version": 1 },
                { "section": "compliance", "label": "合规核验", "has_content": true, "content_length": 0, "version": 1 } ],
  "agent_audits": [],
  "compliance_review": { "state": "current", "checks": { "product": {"status": "pass", "summary": "…"} } } }
```

### 9.2 Agent 4 独立审查记录

`GET /api/v1/compliance/tasks/{task_id}/audit`

响应 `data`：

```json
{ "task_id": "t1", "compliance_review": { "state": "current", "checks": { } },
  "agent_audits": [], "needs_review": [], "recheck_history": [] }
```

### 9.3 合规复核重跑

`POST /api/v1/compliance/tasks/{task_id}/recheck`

- 与既有 `POST /api/v1/tasks/{task_id}/compliance/recheck` 同一业务实现。
- 前置校验：v2 需前三段已生成；任务执行中 → 409 `COMPLIANCE_RECHECK_CONFLICT`；真实报告无可用模型 → 503 `MODEL_UNAVAILABLE`。
- 响应 `data`：`{ "rows": [...], "preserved": [...] }`。

---

## 10. 错误码总表

| code | HTTP | 场景 |
|---|---|---|
| `AUTH_REQUIRED` | 401 | 未登录 |
| `SESSION_EXPIRED` | 401 | 会话失效 |
| `FORBIDDEN` | 403 | 非管理员复核 / 无权限 |
| `SELF_REVIEW_FORBIDDEN` | 403 | 整改处理人复核自己的整改 |
| `NOT_FOUND` / `TASK_NOT_FOUND` | 404 | 任务不存在或非本人 |
| `RISK_NOT_FOUND` | 404 | 风险不存在 |
| `REMEDIATION_NOT_FOUND` | 404 | 整改不存在或非本人 |
| `REPORT_NOT_FOUND` | 404 | 报告不存在或非本人 |
| `REPORT_FILE_MISSING` | 404 | 报告文件缺失 |
| `VALIDATION_ERROR` | 400 | 参数缺失/非法 |
| `HANDLER_NOT_FOUND` | 400 | 处理人不存在 |
| `HANDLER_REQUIRED` | 400 | 未指定处理人 |
| `INVALID_STATUS` | 400 | 未知风险状态 |
| `INVALID_STATUS_TRANSITION` | 400 | 非法状态流转 |
| `INVALID_EVIDENCE_TYPE` | 400 | 未知证据类型 |
| `INVALID_SOURCE_TYPE` | 400 | 未知来源类型 |
| `INVALID_EVIDENCE_SOURCE` | 400 | AI 内容标为官方证据 |
| `ATTACHMENT_REQUIRED` | 400 | 提交整改缺附件 |
| `REMEDIATION_ACTION_REQUIRED` | 400 | 提交整改缺整改措施 |
| `INVALID_REVIEW_RESULT` | 400 | 未知复核结果 |
| `REVIEW_COMMENT_REQUIRED` | 400 | 复核不通过未填原因 |
| `INVALID_REPORT_TYPE` / `INVALID_FORMAT` | 400 | 报告类型/格式非法 |
| `COMPLIANCE_RECHECK_CONFLICT` | 409 | 重跑冲突（已有执行） |
| `MODEL_UNAVAILABLE` | 503 | 真实报告重跑无可用模型 |

---

## 11. 新增/变更接口清单（汇总）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/compliance/risks/statistics` | 风险统计 |
| GET | `/api/v1/compliance/risks` | 风险清单 |
| GET | `/api/v1/compliance/risks/{risk_id}` | 风险详情 |
| PATCH | `/api/v1/compliance/risks/{risk_id}/assign` | 分配处理人 |
| GET | `/api/v1/compliance/risks/{risk_id}/evidence` | 证据链 |
| POST | `/api/v1/compliance/risks/{risk_id}/evidence` | 新增证据 |
| POST | `/api/v1/compliance/risks/{risk_id}/remediations` | 创建整改 |
| GET | `/api/v1/compliance/risks/{risk_id}/remediations` | 整改列表 |
| POST | `/api/v1/compliance/remediations/{remediation_id}/submit` | 提交整改 |
| POST | `/api/v1/compliance/remediations/{remediation_id}/review` | 人工复核 |
| GET | `/api/v1/compliance/risks/{risk_id}/reviews` | 复核记录 |
| GET | `/api/v1/compliance/risks/{risk_id}/timeline` | 时间线 |
| POST | `/api/v1/compliance/risks/batch-assign` | 批量分配 |
| POST | `/api/v1/compliance/risks/batch-submit` | 批量提交整改 |
| POST | `/api/v1/compliance/risks/batch-status` | 批量查状态 |
| GET | `/api/v1/compliance/risks/export` | 导出风险清单 CSV |
| POST | `/api/v1/compliance/risks/{risk_id}/suggest-remediation` | AI 整改建议 |
| POST | `/api/v1/compliance/reports/generate` | 生成报告 |
| GET | `/api/v1/compliance/reports` | 报告列表 |
| GET | `/api/v1/compliance/reports/{report_id}` | 报告详情 |
| GET | `/api/v1/compliance/reports/{report_id}/download` | 下载报告 |
| GET | `/api/v1/compliance/tasks/{task_id}/agents` | 四 Agent 执行记录 |
| GET | `/api/v1/compliance/tasks/{task_id}/audit` | Agent 4 审查记录 |
| POST | `/api/v1/compliance/tasks/{task_id}/recheck` | 合规复核重跑 |

> 既有接口全部保留（兼容）：`POST /api/v1/tasks/{task_id}/compliance/recheck`、
> `PATCH /api/v1/tasks/{task_id}/compliance/{row_key}`、`/api/v1/compliance/rules*`、`/api/v1/compliance/watch*`、
> 导出/报告/图库/证书等均未修改契约。

---

## 12. 前端最小调用顺序（推荐）

```
① 打开任务报告页
   GET /api/v1/compliance/risks?task_id={id}
   GET /api/v1/compliance/risks/statistics?task_id={id}

② 选中某个风险
   GET /api/v1/compliance/risks/{risk_id}/evidence?task_id=
   GET /api/v1/compliance/risks/{risk_id}/remediations?task_id=
   GET /api/v1/compliance/risks/{risk_id}/reviews?task_id=
   GET /api/v1/compliance/risks/{risk_id}/timeline?task_id=

③ 处理人分配
   PATCH /api/v1/compliance/risks/{risk_id}/assign {task_id, handler_id}

④ 整改方：创建整改 → 提交
   POST .../remediations {task_id, handler_id, remediation_action}
   POST /api/v1/compliance/remediations/{id}/submit {remediation_action, attachment_ids}

⑤ 管理员：复核
   POST /api/v1/compliance/remediations/{id}/review {review_result, review_comment}

⑥ 生成/下载报告
   POST /api/v1/compliance/reports/generate {task_id, report_type, format}
   GET  /api/v1/compliance/reports/{report_id}/download
```
