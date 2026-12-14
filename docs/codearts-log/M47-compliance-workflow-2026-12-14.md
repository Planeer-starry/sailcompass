# M47 合规检测后端专项升级 · 交付说明

> 日期：2026-12-14　分支：`feat/m47-compliance-upgrade`（基于 `feat/v6-baseline` 177bd64）
> 范围：**仅后端**（风险闭环 / 证据 / 整改 / 人工复核 / 时间线 / 统计 / 批量 / AI 建议 / 报告 / Agent 审查记录）
> 前端零改动（未修改任何 `.vue` / `.css` / 前端 TS）

---

## 1. 后端架构变更说明

### 1.1 新增模块

| 文件 | 职责 |
|---|---|
| `backend/app/domain/compliance_workflow.py` | 7 状态机 + 证据 / 整改 / 复核 / 时间线 / 统计（核心业务） |
| `backend/app/domain/compliance_report.py` | 三类合规报告生成（full / remediation / review），PDF 落盘 |
| `backend/app/domain/compliance_batch.py` | 批量分配 / 批量提交 / 批量状态 / CSV 导出 |
| `backend/app/domain/compliance_assistant.py` | AI 整改助手（模型优先，失败回退规则；只建议不落状态） |
| `backend/app/api/v1/compliance_workflow_v1.py` | 风险 / 证据 / 整改 / 复核 / 时间线 / 统计 API（12 个） |
| `backend/app/api/v1/compliance_report_v1.py` | 报告生成 / 列表 / 详情 / 下载 API（4 个） |
| `backend/app/api/v1/compliance_extras_v1.py` | 批量 / 导出 / AI 建议 / Agent 记录 / 重跑 API（8 个） |
| `backend/app/storage/models.py` | 新增 5 张表 + `compliance_row` 补 2 列 |
| `backend/app/storage/db.py` | 幂等迁移（旧库自动补列） |
| `backend/tests/api/test_v1_m47_compliance_workflow.py` | 30 个新测试 |
| `SailCompass_Compliance_API.md` | 前端对接 API 文档（字段级真实结构） |

### 1.2 复用（未改动契约）

- 既有 `compliance_row`（风险行）、`compliance_snapshot`、`compliance_rule`、`manual_processing_version`、`audit_event` 全部保留；
- 既有接口全部保留：`POST /api/v1/tasks/{id}/compliance/recheck`、`PATCH /api/v1/tasks/{id}/compliance/{row_key}`、`/api/v1/compliance/rules*`、`/api/v1/compliance/watch*`、导出 / 图库 / 证书等；
- 路由顺序：`compliance_extras_v1` → `compliance_workflow_v1` → `compliance_report_v1`，避免 `/risks/export`、`/risks/statistics` 被 `/risks/{risk_id}` 捕获；
- 领域层不 import fastapi（既有约束保持）；API 层统一用 `ApiError` 转 `{error:{code,message}}`。

### 1.3 状态机（7 状态）

```
pending → processing | no_action_required
processing → awaiting_review | no_action_required
awaiting_review → verified | rejected | further_review
rejected → processing（重新整改）
further_review → awaiting_review（补充材料后再审）
verified / no_action_required → 终态
```

- 非法流转 → `400 INVALID_STATUS_TRANSITION`；
- **不绕过复核**：旧 `PATCH .../compliance/{row_key}` 只改中文 `status`，不改 `processing_status`（测试锁定）；
- 「已整改」≠「已复核通过」；「无风险」≠「已整改」。

---

## 2. 数据库迁移

`backend/app/storage/db.py` 的 `init_db()` 增加幂等迁移（新库建表、旧库补列，均 `IF NOT EXISTS` / `inspect`）：

```sql
-- M47 新表（SQLModel 自动建表）
risk_evidence        -- 证据（evidence_id PK, owner_id, project_id, task_id, risk_id, ...）
risk_remediation     -- 整改（remediation_id PK, risk_id, handler_id, ...）
risk_review          -- 人工复核（review_id PK, remediation_id, reviewer_id, review_result, ...）
risk_timeline        -- 时间线（log_id PK, risk_id, operator_id/type, action_type, ...）
compliance_report    -- 报告（report_id PK, report_type, report_status, file_path, version, ...）

-- compliance_row 补列（幂等）
ALTER TABLE compliance_row ADD COLUMN risk_id VARCHAR DEFAULT '';
ALTER TABLE compliance_row ADD COLUMN processing_status VARCHAR DEFAULT 'pending';
```

**迁移文件**：本项目无 Alembic，迁移以 `init_db()` 幂等 SQL 承载（与 M15–M36 同模式）。旧库启动即自动补齐；新表由 `SQLModel.metadata.create_all` 创建。

**事务与并发**：提交整改 / 复核 / 报告生成在单个 `Session` 事务内完成（异常回滚）；`submit` 与 `review` 均先校验当前状态再写状态机，重复提交会被 `INVALID_STATUS_TRANSITION` 拦截。

---

## 3. 新增 API 清单（24 个）

| # | 方法 | 路径 | 说明 |
|---|---|---|---|
| 1 | GET | `/api/v1/compliance/risks/statistics` | 风险统计（处理率/复核通过率分开计算） |
| 2 | GET | `/api/v1/compliance/risks` | 风险清单（分页/筛选） |
| 3 | GET | `/api/v1/compliance/risks/{risk_id}` | 风险详情（7 状态） |
| 4 | PATCH | `/api/v1/compliance/risks/{risk_id}/assign` | 分配处理人 |
| 5 | GET | `/api/v1/compliance/risks/{risk_id}/evidence` | 证据链 |
| 6 | POST | `/api/v1/compliance/risks/{risk_id}/evidence` | 新增证据 |
| 7 | POST | `/api/v1/compliance/risks/{risk_id}/remediations` | 创建整改 |
| 8 | GET | `/api/v1/compliance/risks/{risk_id}/remediations` | 整改列表（多次历史） |
| 9 | POST | `/api/v1/compliance/remediations/{remediation_id}/submit` | 提交整改 |
| 10 | POST | `/api/v1/compliance/remediations/{remediation_id}/review` | 人工复核 |
| 11 | GET | `/api/v1/compliance/risks/{risk_id}/reviews` | 复核记录 |
| 12 | GET | `/api/v1/compliance/risks/{risk_id}/timeline` | 时间线（append-only） |
| 13 | POST | `/api/v1/compliance/risks/batch-assign` | 批量分配（部分成功） |
| 14 | POST | `/api/v1/compliance/risks/batch-submit` | 批量提交整改（逐项校验） |
| 15 | POST | `/api/v1/compliance/risks/batch-status` | 批量查询状态 |
| 16 | GET | `/api/v1/compliance/risks/export` | 导出风险清单 CSV |
| 17 | POST | `/api/v1/compliance/risks/{risk_id}/suggest-remediation` | AI 整改建议 |
| 18 | POST | `/api/v1/compliance/reports/generate` | 生成报告（full/remediation/review） |
| 19 | GET | `/api/v1/compliance/reports` | 报告历史 |
| 20 | GET | `/api/v1/compliance/reports/{report_id}` | 报告详情 |
| 21 | GET | `/api/v1/compliance/reports/{report_id}/download` | 下载（PDF/Markdown） |
| 22 | GET | `/api/v1/compliance/tasks/{task_id}/agents` | 四 Agent 执行记录 |
| 23 | GET | `/api/v1/compliance/tasks/{task_id}/audit` | Agent 4 审查记录 |
| 24 | POST | `/api/v1/compliance/tasks/{task_id}/recheck` | 合规复核重跑（复用既有逻辑） |

## 4. 更新 API 清单

- **无破坏性变更**：既有接口请求/响应契约未修改。
- `docs/api/openapi.json` 已重新导出：157 paths（合规相关 32 个，含新增 24 个）。
- `compliance_row` 读路径保持原字段集（未改 `_compliance_rows_in_session` 契约，避免破坏既有单测）；新字段通过 `/api/v1/compliance/risks*` 读取。

---

## 5. 四 Agent 审查升级说明

保留既有 v2 四段串行（product → insight → listing → compliance）与 Agent 4 独立核验（`compliance.py` / `pipeline_agents.py` 未改动）。

本轮新增**可查询的审查记录入口**：
- `GET /api/v1/compliance/tasks/{task_id}/agents`：每段是否生成、内容长度、版本；`agent_audits`；`compliance_review`（checks 三检查）。
- `GET /api/v1/compliance/tasks/{task_id}/audit`：Agent 4 审查记录 + `needs_review` + 最近重跑历史。
- `POST /api/v1/compliance/tasks/{task_id}/recheck`：与旧 recheck 同一业务逻辑（含执行中 409、缺模型 503、租约互斥）。

**未做（见第 11 节）**：Agent 4 自动回退重跑（动态纠错循环 + 最大修复次数）本轮未实现；现有 `agent_audit.py` 的发现/审计能力保留可复用。

---

## 6. 风险整改业务流程

```
① 查看风险（pending）
   GET /compliance/risks?task_id=
② 分配处理人（handler 必须存在）→ pending → processing
   PATCH /compliance/risks/{risk_id}/assign
③ 创建整改（可多次；创建时 pending → processing）
   POST /compliance/risks/{risk_id}/remediations
④ 提交整改（必须：整改措施 + 至少一个附件）→ awaiting_review
   POST /compliance/remediations/{id}/submit
⑤ 管理员复核：
   approved → verified
   rejected（必须填原因）→ rejected → 重新整改（回 processing）
   additional_material → further_review → 补充材料后再审
⑥ 生成报告（存在未解决风险 → blocked + reasons；全部关闭 → passed）
```

- 一个风险可有多条整改记录，历史不覆盖；
- 整改处理人来自现有 `user` 表（入参可为用户名或 ID，存储归一化为用户 ID）；
- 「提交」与「复核」都校验状态机，重复提交 / 越权操作被拦截。

---

## 7. 人工复核流程说明

- 仅 `admin` 可复核（`403 FORBIDDEN`）；
- **自审拦截**：`reviewer_id == rem.handler_id`（归一化用户 ID）→ `403 SELF_REVIEW_FORBIDDEN`；
- 复核结果三态：`approved` / `rejected` / `additional_material`；
- `rejected` 必须填写 `review_comment`（`400 REVIEW_COMMENT_REQUIRED`）；
- 每次复核写入 `risk_review` 独立记录（含 `reviewer_id`、`review_evidence_ids`、服务器时间 `reviewed_at`）+ 时间线；
- 复核记录归属风险所有者（便于整改方回看），复核人另存 `reviewer_id`；
- 管理员不能查看他人任务（沿用既有可见性规则），但复核接口按 `remediation_id` 执行，不受任务可见性限制。

---

## 8. 报告导出说明

三类报告（同一渲染实现，数据来自数据库真实记录）：

| report_type | 内容 | 通过条件 |
|---|---|---|
| `full` | 商品/任务、四 Agent 摘要、风险清单、证据、整改/复核记录、未解决风险、最终结论 | 未解决风险 → `blocked` + `blocked_reasons`（仍可生成，明确标识） |
| `remediation` | 整改项 + 证据 + 状态 + 待完成事项 | 同上口径 |
| `review` | 已整改风险、整改证据、Agent 复审、人工复核结果/复核人/时间 | 未解决风险 → 不得标记通过（`blocked`） |

- 格式：`pdf`（PyMuPDF，复用 `exporters/pdf._Writer`）或 `markdown`；
- 落盘：`COMPLIANCE_REPORT_DIR`（默认 `backend/data/compliance_reports/`），记录 `report_id / report_type / generated_by / generated_at / report_status / file_path / report_version`；
- 历史：`/compliance/reports` 可按 `task_id`、`report_type` 过滤；`report_version` 按 (task, type) 递增；
- 下载：`/compliance/reports/{id}/download` 直接返回文件流（`Content-Disposition: attachment`）；
- **未通过的阻断原因**在接口与报告中均明确列出。

---

## 9. 自动化测试结果

新增测试文件：`backend/tests/api/test_v1_m47_compliance_workflow.py`（**30 个用例**）

覆盖：
- 鉴权（8 个接口未登录 → 401）
- 统计（实时计数、筛选、跨账号 404、处理率/复核通过率口径）
- 状态机（非法流转拦截、未知状态、旧 PATCH 不能绕过复核）
- 证据（新增/查询/时间线、8 类型校验、AI 不能标官方证据、跨账号）
- 整改（handler 必须存在、缺附件拦截、多次整改保留历史）
- 复核（仅管理员、自审拦截、不通过必须留原因、通过→verified、补充材料→further_review、重新提交）
- 时间线（全链路 action 齐全、倒序）
- 批量（分配/提交 部分成功、状态、CSV 导出）
- AI 建议（规则回退、只读不落状态）
- 报告（未解决 → blocked + PDF 下载 `%PDF`；全部关闭 → passed；版本递增；Markdown 格式；跨账号 404）
- Agent 记录（四段、audit、跨账号）

结果（隔离 sqlite，junitxml 实测）：

- M47 文件：**30 passed / 0 failed**
- 全量后端：**1473 passed / 0 failed**（排除另一会话在改的 `test_history_is_owner_and_project_scoped` 参数化用例；见第 11 节说明）
- 既有 1433 用例零回归；前端未触碰，无需重跑。

> 说明：全量首次运行为 1475 tests / 4 failed：
> - 2 个由本轮改动引起（`test_repository_compliance` 对 `get_compliance_rows` 字段集锁定）→ 已通过**不改既有读契约**修复；
> - 2 个为另一会话在改的证书历史接口（`SqlRepository` 缺 `certificate_history`，`certificates_v1.py` 有未提交改动）→ 不属于本轮范围，未改动其文件。

---

## 10. API 对接文档

见仓库根目录 `SailCompass_Compliance_API.md`（13 节：通用约定 / 响应信封 / 鉴权 / 时间 / 分页 / 状态枚举 / 证据枚举 / 复核枚举 / 风险 / 证据 / 整改 / 复核 / 时间线 / 批量 / AI 建议 / 报告 / Agent 记录 / 错误码总表 / 调用顺序）。

---

## 11. 尚未实现清单（诚实声明）

| 需求条目 | 状态 | 说明 |
|---|---|---|
| 三、风险 7 状态机 | ✅ 已实现并测试 | 非法流转拦截 |
| 四、证据追溯（8 类型 + 4 来源） | ✅ 已实现并测试 | 外部证据保留 URL/采集时间；AI 不可标官方 |
| 五、整改管理（多次整改） | ✅ 已实现并测试 | 不覆盖历史 |
| 六、人工复核（独立记录/自审拦截） | ✅ 已实现并测试 | 仅管理员 |
| 七、四 Agent 独立审查升级 | 🟡 部分实现 | 记录可查询 + 重跑接口已提供；**Agent 4 自动触发回退重跑（动态纠错循环 / 最大修复次数）未实现**（现有 Agent 4 核验继续运行） |
| 八、风险时间线 | ✅ 已实现并测试 | append-only，无删除接口 |
| 九、统计 API | ✅ 已实现并测试 | 实时计算；处理率/通过率分算 |
| 十、批量处理 | ✅ 已实现并测试 | 部分成功；不跳过附件/证据要求 |
| 十一、规则库 | 🟡 沿用既有 | 既有 `compliance_rule` + `/api/v1/compliance/rules` 已具备（按市场/类目/等级/版本等）；本轮未扩充字段，未自动生成规则 |
| 十二、AI 整改助手 | ✅ 已实现并测试 | 模型优先 + 规则回退；只建议不落状态；不伪造证书/报告 |
| 十三、报告生成（3 类 + PDF） | ✅ 已实现并测试 | PDF + Markdown；未通过时 blocked + 原因 |
| 十四、API 设计 | ✅ 已实现 | 24 个新接口 |
| 十五、响应信封 | 🟡 部分实现 | 新接口成功带 `success/data/message`；失败沿用项目全局 `{error:{code,message}}`（与既有前端兼容），未强改旧接口 |
| 十六、数据库与安全 | ✅ 已实现 | 幂等迁移 / 索引（task_id、risk_id、owner_id 等）/ 归属校验 / 审计 / 文件访问私有 |
| 十七、性能与稳定性 | 🟡 部分实现 | 报告同步生成（未异步队列）；批量逐项执行；未做大文件流式处理（复用既有上传机制） |
| 十八、自动化测试 | ✅ 已实现 | 30 个新用例（覆盖需求列出的主要场景） |
| 十九、API 文档 | ✅ 已实现 | `SailCompass_Compliance_API.md` + openapi 导出 |
| 二十、交付物 | ✅ 本文档 | — |

### 其他诚实声明

- **证据文件上传**：本轮证据以 JSON 字段（`source_file_id` / `evidence_content`）登记；**未新增独立文件上传端点**（复用既有上传/图库/证书文件机制），整改附件以 `attachment_ids` 引用既有文件 ID，不复制文件字节。
- **报告异步**：报告为同步生成（本机数据量小、PDF 毫秒~秒级）；未接入后台队列。
- **跨会话并行**：交付时工作区存在另一会话的未提交改动（证书历史 / 前端 UI），本提交**只包含 M47 相关文件**，未触碰对方文件。
- **路由顺序**：`compliance_extras_v1` 必须先于 `compliance_workflow_v1` 注册（`/risks/export` 等静态路径）。
- **未运行的检查**：ruff / 前端 e2e 未运行（本轮仅后端；以 pytest 全量为准）。
