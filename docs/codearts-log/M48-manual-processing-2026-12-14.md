# M48 人工处理记录功能 · 交付说明

> 日期：2026-12-14　分支：`feat/v6-baseline`
> 范围：合规风险条目的「人工处理记录」——从静态文案升级为可填写、可保存、可编辑、可追溯的持久化功能
> 接续：GPT 已搭好骨架（后端版本存储 + 组件），本轮补齐前端专项测试/后端校验边界测试，完成实机验收与提交

---

## 1. 功能概览

| 能力 | 实现 |
|---|---|
| 填写处理人 | 默认当前登录用户（`session.user.username`）；管理员可通过用户选择器分配其他处理人（`listAdmin('users')` 搜索）或手动填姓名 |
| 记录处理时间 | 默认取服务器时间（`server_time`，北京时间）；仅管理员可补录历史时间（`can_backdate`），普通用户只读 |
| 处理状态 | 4 态：待处理 / 处理中 / 已处理 / 需进一步复核（必选，空值不可提交） |
| 处理结论 | 文本输入；状态为「已处理」「需进一步复核」时必填（前后端双校验） |
| 处理说明 | 多行文本 |
| 修改说明 | 编辑已有记录时必填（`change_reason`，用于审计追溯） |
| 保存并刷新 | 保存成功 → 组件内刷新当前记录 → 顶部提示「人工处理记录已保存。」→ 向父组件 emit `saved` |
| 查看详情 | 弹窗展示：状态、处理人、处理时间、提交时间、操作人、版本、结论、说明 |
| 查看历史 | 时间线列出全部历史版本（倒序、可加载更早版本），每版含：操作人、时间、修改前/后状态、结论、说明、修改说明 |
| 编辑记录 | 预填最新版本，`expected_revision` 乐观锁；冲突（409）提示并禁用保存，可「放弃本次修改并载入最新版本」 |
| 管理台入口 | 后台管理 → 「人工处理记录」：选近期报告或输入报告编号 → 选风险条目 → 直接管理该条记录（含已归档历史项回看） |
| 状态颜色 | 待处理=橙色（`--c-yellow`）、处理中=冰川蓝（`--c-primary`）、已处理=绿色（`--c-green`）、需进一步复核=红色（`--c-red`） |

**入口**：报告页 → 合规检测 → 展开任一风险行 → 「人工处理记录」卡片（原静态行 `处理状态 · 处理人及时间未提供` 已移除）。

---

## 2. 数据模型（复用 + 最小调整）

复用既有 `compliance_row`（风险行）作为关联对象，**不修改其结构**；新增 1 张 append-only 版本表：

```
manual_processing_version
  task_id      PK  所属任务/报告
  row_key      PK  关联风险行（related_record_id）
  revision     PK  版本号 1..N
  request_id       操作号（UUID，幂等键）
  request_hash     请求摘要（同操作号内容必须一致）
  snapshot     JSON 版本快照：
     task_id, row_key, row_name, revision,
     handler_id, handler_name, status, previous_status,
     processing_time, submitted_at, change_reason,
     operator_id, operator_name, conclusion, notes,
     created_at, updated_at
  UNIQUE(task_id, row_key, request_id)
```

- **追加写**：每次保存新增一行 `revision + 1`；旧版本永不覆盖（历史可追溯）。
- **幂等**：同 `operation_id` 重复提交 → 返回原结果（网络重试/双击不会产生重复版本）；同 `operation_id` 但内容不同 → 409。
- **并发**：`expected_revision` 与库中最新版本不一致 → 409 `VERSION_CONFLICT`；SQLite 用 `BEGIN IMMEDIATE` 串行化写事务，并行保存只有一个成功（测试验证 `[200, 409]`）。
- **不改旧表**：`compliance_row.action_status` 仍是原「待处理/已整改/不适用/已确认」流程，人工处理记录独立保存，互不覆盖；单测断言两者不串改。

---

## 3. 后端 API

统一前缀 `/api/v1`；路径 `PATH = /api/v1/tasks/{task_id}/compliance/{row_key}/manual-processing`

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `{PATH}` | 当前记录 + `server_time` + `can_edit` / `can_assign` / `can_backdate` |
| GET | `{PATH}/history?before=&limit=` | 历史版本（倒序，默认 20，可翻页 `next_before`） |
| PUT | `{PATH}` | 保存（新建或编辑）；返回最新 GET 结构 |
| GET | `/api/v1/admin/manual-processing/reports` | 管理员：近期报告下拉（最近 40 条） |
| GET | `/api/v1/admin/manual-processing/reports/{task_id}` | 管理员：该报告的风险条目 + 已归档历史项 |

### 3.1 请求体（PUT）

```json
{
  "expected_revision": 0,
  "operation_id": "UUID",
  "handler_id": "user-xxx 或 null",
  "handler_name": "张三",
  "processing_time": "2026-12-14T18:30:00+08:00 或 null",
  "status": "已处理",
  "conclusion": "已核实相关资料，未发现异常。",
  "notes": "已检查商品相关认证资料，并记录核验依据。",
  "change_reason": "编辑时必填"
}
```

### 3.2 校验规则（后端）

| 规则 | 状态码 / code |
|---|---|
| `handler_name` 必填（去空白后非空）、≤100 | 422 |
| `status` 仅 4 枚举 | 422 |
| `conclusion` ≤2000 / `notes` ≤8000 / `change_reason` ≤500 | 422 |
| `operation_id` 必须 UUID；`expected_revision` ≥0 整数 | 422 |
| 未知字段（`extra=forbid`） | 422 |
| `processing_time` 必须带时区（AwareDatetime） | 422 |
| 状态为 已处理/需进一步复核 但无结论 | 400 `VALIDATION_ERROR` |
| 编辑（revision>0）但无修改说明 | 400 `VALIDATION_ERROR` |
| 处理时间晚于服务器当前时间 | 400 `VALIDATION_ERROR` |
| 普通用户指定其他 handler_id / 修改处理时间 / 冒充分配人 | 403 `FORBIDDEN` |
| 管理员选择不存在或停用的处理人 | 400 `VALIDATION_ERROR` |
| 版本冲突 | 409 `VERSION_CONFLICT` |
| 任务/风险不存在、非本人、已归档后保存 | 404 `NOT_FOUND` |

### 3.3 权限矩阵

| 身份 | 读当前/历史 | 保存 | 分配处理人 | 补录历史时间 | 管理台附近报告 |
|---|---|---|---|---|---|
| 匿名 visitor | 公开任务仅 `current: null`；非公开 404 | 401/404 | — | — | 403 |
| 普通用户（任务所有者） | ✅ | ✅（只能以自己为 handler） | ❌ | ❌ | 403 |
| 普通用户（非所有者） | 404 | 404 | — | — | 403 |
| 管理员 | ✅ 任意任务 | ✅ | ✅（选择启用中账号） | ✅ | ✅ |
| 已归档风险（不在当前合规行） | 历史仍可读 | ❌ `can_edit=false` → 404 | — | — | 列出为「已归档」 |

> 复核沿用现有账号系统（`auth` 会话 Cookie / `_access.require_task` / `_require_admin`），未新建权限体系。

### 3.4 服务端时间

- 记录 `processing_time`（用户填/默认服务器时间，可补录）、`submitted_at`（每次保存的服务器时间）、`created_at`（首版提交时间）、`updated_at`。
- `server_time` 在 GET 中返回，供前端默认值（`datetime-local`，北京时间 UTC+8）。

---

## 4. 前端实现

| 文件 | 说明 |
|---|---|
| `frontend/src/components/compliance/ManualProcessing.vue` | 人工处理记录卡片 + 弹窗（详情/编辑/历史）；状态徽章、表单校验、冲突处理、错误/加载/成功提示 |
| `frontend/src/components/admin/AdminManualProcessing.vue` | 后台管理「人工处理记录」页：选报告 → 选风险 → 复用同一组件 |
| `frontend/src/api/endpoints/manualProcessing.ts` | 类型化 API 封装（GET/PUT/history/admin） |
| `frontend/src/components/compliance/ComplianceTable.vue` | 删除原静态行，展开行内挂载 `<ManualProcessing>`（新增 `taskId` prop） |
| `frontend/src/views/AdminConsole.vue` | 新增「人工处理记录」标签页 |
| `frontend/src/components/compliance/__tests__/manualProcessing.spec.ts` | **新增 11 个前端用例**（本轮补） |

- 弹窗为原生 `<dialog>` + `showModal()`（居中，非右抽屉），沿冰川蓝设计体系；不改页面整体布局。
- 失败反馈：错误 `role="alert"`；保存中按钮显示「正在保存…」并禁用；成功显示绿色提示。
- `can_edit=false`（归档/无权限）时不显示填写按钮。

---

## 5. 验收测试记录（12 项，实机 Chromium + API）

环境：本地服务 `http://127.0.0.1:8020`（build 1797263005），admin 账号；报告 `c340ed5529673a36258fc4a0ae0a66b1`（316 不锈钢保温杯）→ 合规检测 → 风险「保温性能宣称缺测试依据」。

| # | 验收项 | 结果 | 证据 |
|---|---|---|---|
| 1 | 打开填写处理记录弹窗 | ✅ | 点击「填写处理记录」→ 弹窗出现，含处理人/时间/状态/结论/说明等 |
| 2 | 自动获取当前登录用户 | ✅ | 处理人预填 `admin`，分配下拉选中 admin |
| 3 | 填写处理人 | ✅ | 管理员下拉可选账号；普通用户可编辑姓名（服务端按身份校验） |
| 4 | 自动获取处理时间 | ✅ | 预填服务器时间 `2026/12/14 23:48`（北京时间，datetime-local） |
| 5 | 填写处理结论 | ✅ | 输入「已核实相关资料，未发现异常。」 |
| 6 | 填写处理说明 | ✅ | 输入「已检查商品相关认证资料，并记录核验依据。」 |
| 7 | 保存到数据库 | ✅ | PUT 200；卡片更新为 已处理（绿色）、处理人 admin、时间、结论、说明；提示「人工处理记录已保存。」 |
| 8 | 刷新后记录仍存在 | ✅ | 刷新页面 → 展开同一风险 → 记录仍在（来自服务端 GET） |
| 9 | 编辑处理记录 | ✅ | 点「编辑记录」→ 预填；改状态「需进一步复核」；未填修改说明被原生校验拦截；填「补充核验结论」后保存成功，徽章变红 |
| 10 | 查看历史记录 | ✅ | 历史弹窗显示 第 2 版（已处理 → 需进一步复核，含修改说明）与 第 1 版（待处理 → 已处理） |
| 11 | 权限限制 | ✅ | 匿名 GET/PUT → 404；testuser（非所有者）GET/PUT → 404；testuser 访问 `/admin/manual-processing/reports` → 403；admin → 200 |
| 12 | 不同处理状态展示 | ✅ | 待处理=橙、已处理=绿、需进一步复核=红；处理中由 CSS 定义为冰川蓝（同 `--c-primary`） |

补充实机验证：
- 「查看详情」弹窗显示 状态/处理人/处理时间/提交时间/操作人/版本/结论/说明 ✅
- 后台管理 → 人工处理记录 → 选报告 → 自动列出风险条目并显示已保存记录 ✅
- 管理员补录历史时间（API）→ `processing_time` 为补录值，`submitted_at` 仍为服务器当前时间 ✅（后端测试）

接口层权限/并发（pytest 覆盖）：
- 并行两次保存（SQLite）→ `[200, 409]`，仅生成 1 个版本
- 同 operation_id 重放 → 返回同一版本；同 operation_id 改内容 → 409
- 旧版本不会被覆盖（版本号 3→2→1 全部可取）

---

## 6. 测试结果

| 套件 | 结果 |
|---|---|
| 后端 `tests/api/test_v1_manual_processing.py` | **5 passed**（3 原有 + 2 新增：字段校验/未来时间/编辑缺修改说明） |
| 前端 `manualProcessing.spec.ts` | **11 passed**（新增） |
| 前端全量 | **302 passed / 43 files**（291 + 11） |
| 后端全量 | **1487 passed / 0 failed**（含本轮新增用例；全量 junitxml 实测） |

---

## 7. 关键设计决策 / 已知限制（诚实声明）

- **历史存储用快照 JSON**：表结构简单（3 列主键 + 快照），不依赖迁移列；字段扩展无需改表。代价是不能用 SQL 按字段直接筛选历史（当前需求只需要按风险查看全部历史）。
- **未改 `compliance_row`**：人工处理状态与既有 `action_status`（待处理/已整改/不适用/已确认）是两条独立轨道，互不覆盖；合规门禁/合规统计仍按既有 `action_status` 口径，未联动人工处理状态（如需联动可作为后续）。
- **处理时间**：默认取 `server_time`，普通用户不可改；管理员可补录（可早于当前时间，不能晚于当前时间）。`submitted_at` 永远为服务器时间，不可伪造。
- **管理员查看任意报告**：管理台通过管理员接口取报告风险条目；普通用户只能访问自己的任务（404 不泄露存在性）。
- **匿名访客**：仅公开（visitor）任务可见当前记录为 null（不公开具体记录内容）；不提供匿名写。
- **并发控制**：基于版本号乐观锁 + SQLite IMMEDIATE 事务；PostgreSQL 下 `with_for_update` 行锁已写但**未在 PG 上实测**（本机 SQLite）。
- **前端未做**：处理记录未接入 PDF/Markdown 导出（人工处理记录独立模块，报告导出未改）；未做记录导出 CSV。
- **实际运行环境验证**：本地 Chromium 实机验证通过；服务器（116.204.125.69）未同步本轮更新。
