# M49 合规检测前端完整升级 · 交付说明

> 日期：2026-12-15　范围：**仅前端**（未改后端代码 / 数据库 / Agent 核心逻辑）
> 依据：`SailCompass_Compliance_API.md`（M47 后端 API 文档，字段以实际实现为准）
> 验证：本地 8021 实例（ba5ad39 干净后端 + 本轮前端构建产物），Chromium 实机操作 + 真实接口

---

## 1. 修改文件清单

| 文件 | 变更 |
|---|---|
| `frontend/src/views/Report.vue` | 合规检测分区接入新工作台：移除旧 `ComplianceTable` / 旧合规操作条；`#compliance-region` 内改为 `<ComplianceWorkbench :task>`；`onLocatePending` / `openHumanReview` / `recheckFromSummary` 改为调用工作台暴露方法；清理失效引用 |
| `frontend/src/components/report/__tests__/glossary.spec.ts` | 旧「合规重跑提示」2 条用例改为新工作台语义（新 recheck 接口成功提示 + 409 冲突提示）；新增 complianceWorkflow 模块 mock |
| `docs/codearts-log/M49-compliance-frontend-2026-12-15.md` | 本交付说明 |

## 2. 新增组件 / 模块清单

| 文件 | 说明 |
|---|---|
| `frontend/src/api/endpoints/complianceWorkflow.ts` | **统一 API 服务层**（24 个接口 + 列表富化 + 管理员用户列表）；解包 `{success,data,message}`；错误走 `ApiError` |
| `frontend/src/config/complianceStatus.ts` | 七状态 / 风险等级（红黄绿 ↔ high/medium/low）/ 证据类型 8 / 来源 4 / 核验状态 / 复核结果 / 报告类型 / 时间线动作 / 操作人类型 的统一映射 |
| `frontend/src/utils/complianceFormatter.ts` | 北京时间格式化、百分比、短 ID、字节、复制、下载、错误文案 |
| `components/compliance/workbench/ComplianceWorkbench.vue` | 工作台编排：页面头 → 商品信息 → 四 Agent 流程 → 风险总览 → 风险列表 → 报告导出中心 + 风险详情抽屉 |
| `.../ComplianceAgentWorkflow.vue` | 四 Agent 横向流程 + Agent 4 详情抽屉 + 重新审查（409/503/403/401 分支） |
| `.../RiskOverviewDashboard.vue` | 风险总数/高/中/低 + 七状态计数 + 等级分布 + 状态分布 + 处理率/复核通过率（取后端值） |
| `.../ComplianceRiskTable.vue` | 搜索、等级/状态筛选、排序、分页、多选批量（分配/提交/查询）、CSV 导出、处理人/更新时间富化 |
| `.../ComplianceRiskDrawer.vue` | 风险详情五 Tab 抽屉（风险详情 / 证据依据 / 整改记录 / 人工复核 / 操作历史）+ 处理人分配 + 人工处理记录（M48 保留） |
| `.../AiSuggestionCard.vue` | AI 整改助手（source/demo 标识、复制建议、生成资料清单、按建议创建整改） |
| `.../ReportExportPanel.vue` | 三类报告卡片 + PDF/Markdown + 本次结果 + 阻止原因 + 报告历史 + 下载 |
| `.../compliance-workbench.css` | 工作台样式（冰川蓝规范：主色 #55A9E8 / 深海蓝 #286F9C / 背景 #F2F8FC / 卡片 #FFF / 浅蓝 #EAF6FC / 边框 #DCEAF1 / 正文 #17364A；容器查询适配报告页双栏窄内容区） |
| `.../__tests__/complianceWorkbench.spec.ts` | **12 个新前端测试** |

> 未重构既有目录；旧 `ComplianceTable.vue` / `ComplianceCard.vue` / `ComplianceReview.vue` 原样保留（`report.spec.ts` 仍用 `ComplianceReview` 的「前三步核验」）。
> 人工处理记录（M48）组件保留并接入抽屉「风险详情」Tab。

## 3. API 对接清单（全部真实调用）

| 方法 | 路径 | 前端位置 | 状态 |
|---|---|---|---|
| GET | `/api/v1/compliance/tasks/{task_id}/agents` | AgentWorkflow | ✅ 实测 |
| GET | `/api/v1/compliance/tasks/{task_id}/audit` | AgentWorkflow（抽屉） | ✅ 实测 |
| POST | `/api/v1/compliance/tasks/{task_id}/recheck` | AgentWorkflow | ✅ 实测（真实 LLM 重跑） |
| GET | `/api/v1/compliance/risks/statistics?task_id=` | Dashboard | ✅ 实测 |
| GET | `/api/v1/compliance/risks?task_id=&page=&page_size=` | RiskTable（page_size=100 后前端筛选/排序/分页） | ✅ 实测 |
| GET | `/api/v1/compliance/risks/{risk_id}?task_id=` | 抽屉 | ✅ 实测 |
| PATCH | `/api/v1/compliance/risks/{risk_id}/assign` | 抽屉·处理人分配 | ✅ 实测 |
| GET | `/api/v1/compliance/risks/{risk_id}/evidence?task_id=` | 抽屉·证据依据 | ✅ 实测 |
| POST | `/api/v1/compliance/risks/{risk_id}/evidence` | 抽屉·新增证据 | ✅ 实测 |
| GET | `/api/v1/compliance/risks/{risk_id}/remediations?task_id=` | 抽屉·整改记录 | ✅ 实测 |
| POST | `/api/v1/compliance/risks/{risk_id}/remediations` | 抽屉·创建整改 | ✅ 实测 |
| POST | `/api/v1/compliance/remediations/{id}/submit` | 抽屉·提交整改 | ✅ 实测 |
| GET | `/api/v1/compliance/risks/{risk_id}/reviews?task_id=` | 抽屉·人工复核 | ✅ 实测 |
| POST | `/api/v1/compliance/remediations/{id}/review` | 抽屉·复核表单（仅管理员） | ✅ 实测（自审 403 + 通过后 verified） |
| GET | `/api/v1/compliance/risks/{risk_id}/timeline?task_id=` | 抽屉·操作历史 + 列表富化 | ✅ 实测 |
| POST | `/api/v1/compliance/risks/batch-assign` | RiskTable 批量 | ✅ 实测 |
| POST | `/api/v1/compliance/risks/batch-submit` | RiskTable 批量 | ✅ 实测（部分失败逐项原因） |
| POST | `/api/v1/compliance/risks/batch-status` | RiskTable 批量 | ✅ 实测 |
| GET | `/api/v1/compliance/risks/export?task_id=` | RiskTable CSV 导出（Blob） | ✅ 实测 |
| POST | `/api/v1/compliance/risks/{risk_id}/suggest-remediation` | AiSuggestionCard | ✅ 实测（真实模型：source=ai, demo=false） |
| POST | `/api/v1/compliance/reports/generate` | ReportExportPanel | ✅ 实测（3 类，均 blocked + 原因） |
| GET | `/api/v1/compliance/reports?task_id=` | ReportExportPanel 历史 | ✅ 实测 |
| GET | `/api/v1/compliance/reports/{report_id}` | service 已封装（详情） | 封装完成；页面以列表+本次结果呈现，未单独打开详情视图 |
| GET | `/api/v1/compliance/reports/{report_id}/download` | ReportExportPanel（Blob 下载） | ✅ 实测（PDF 流 + Content-Disposition） |
| GET | `/api/v1/admin/users?limit=50&q=` | 处理人选择（复用既有用户列表，仅管理员） | ✅ 实测 |

认证：全部走既有 `client.ts`（同源 Cookie、`X-Request-ID`、`ApiError` 归一、401 `SESSION_EXPIRED` 事件）；下载走 `requestBlob`；**未使用旧 `PATCH /tasks/{id}/compliance/{row_key}`**（页面内旧 ComplianceTable 已不渲染）。

## 4. 页面功能完成情况

图例：✅ 已完成并通过真实 API 测试 ／ 🟡 已完成但未验证 ／ 🔶 部分完成 ／ ⛔ 尚未实现 ／ ⏳ 等待后端接口

| 需求 | 状态 | 备注 |
|---|---|---|
| 页面 Header（合规检测 + 副标题 + 查看审查流程/合规规则库/导出报告） | ✅ | 三按钮：滚动到 Agent 流程、跳转规则库、滚动到报告中心 |
| 商品信息卡片 | ✅ | 商品名/规格参数/类目/市场/平台/任务/检测时间/检测状态（全部来自 task）；**无独立「商品型号」字段**，以「商品型号 / 规格参数」展示 `info.params` |
| 四 Agent 横向流程（执行状态/输出是否存在/长度/版本/审查结果） | ✅ | `/agents` + `/audit` 真实数据；无记录显示「暂无审查记录」；不编造字段 |
| Agent 4 详情抽屉（审查状态/检查项/问题记录/修正历史/复核状态） | ✅ | 实机验证：17 项发现、检查项表、2 次审查记录 |
| 重新审查（前置状态检查、409、503） | ✅ | 任务 running 时按钮禁用+提示；409/503/403/401 分别给文案；实测 LLM 重跑成功（状态→当前，2 条审查记录/9 项发现） |
| 风险总览仪表盘（总数/高/中/低/七状态/等级分布/状态分布） | ✅ | high/medium/low ↔ 红/黄/绿 统一映射；7 状态卡片与分布条 |
| processing_rate / review_pass_rate | ✅ | 直接使用后端字段；实测 12.5% / 100.0% / 重跑后 0.0% |
| 风险列表（搜索/等级/状态/分页/排序） | ✅ | 搜索按 风险项+依据 本地过滤；等级/状态/排序/分页均可用；7 状态徽章 |
| 处理人 / 更新时间列 | ✅ | 由 timeline + remediations 富化（`enrichRiskRow`），管理员用户名由 `/admin/users` 映射；无记录显示 `—`（不编造） |
| 风险详情抽屉五 Tab | ✅ | 风险详情 / 证据依据 / 整改记录 / 人工复核 / 操作历史 |
| Tab1 风险详情 + 处理人分配 | ✅ | 字段来自 `GET /risks/{id}`；管理员从真实用户列表选人，普通用户仅可「分配给自己」；实测状态 pending→processing、时间线+1 |
| Tab2 证据依据（8 类型 / 4 来源 + 新增证据 + AI 不能作官方证据） | ✅ | 实测新增成功；`official_rule + ai` 前端拦截 + 后端 400 兜底；AI 来源显示「AI 推断 · 非官方证据」 |
| Tab3 整改记录（历史/创建/提交/附件校验） | ✅ | 实测创建（AI 预填）+ 提交成功 → awaiting_review；缺附件/缺措施前端拦截；后端 400 也回显 |
| Tab4 人工复核（列表 + 仅管理员操作 + 不通过须原因 + 自审 SELF_REVIEW_FORBIDDEN） | ✅ | 实测：自审→显示后端「整改处理人不能复核自己的整改」；通过→记录 + 状态 verified；复核默认优先选非本人处理的待复核整改 |
| Tab5 操作历史（纵向时间线，user/agent/system，old→new） | ✅ | 实测 6 条链路完整、最新优先、只读 |
| AI 整改助手（原因/步骤/所需文件/Listing 建议/复核要求/限制；source/demo） | ✅ | 实测真实模型 `source=ai demo=false`；规则回退有 `demo=true` 标识；复制/资料清单/创建整改 |
| 批量分配 / 批量提交 / 批量查询（部分成功逐项原因） | ✅ | 实测：分配 2/2 成功；提交 2 项失败→逐项 `REMEDIATION_NOT_FOUND`；查询 2 项；不标「已通过」 |
| CSV 导出 | ✅ | 实测「风险清单 CSV 已导出。」+ Blob 下载 |
| 报告导出中心（3 卡、PDF/Markdown、状态/阻止原因/下载/历史） | ✅ | 实测 3 类均生成（full/remediation/review blocked + 阻止原因）、下载 PDF 流（4616B、Content-Disposition） |
| 七状态严格使用（无旧 PATCH） | ✅ | 全站只用新接口；状态徽章 7 值配色 |
| 异常/空状态（Loading/Empty/Error/401/403/404/409/503） | ✅ | 每个模块有 loading/error/empty；API 错误分支映射中文提示；实测统计失败→错误+重试（不显示 0 风险） |
| 权限控制 | ✅ | 实测 testuser 打开他人报告 → 「任务不存在」；非管理员不出现复核表单/他人分配选项 |
| 刷新型持久化 | ✅ | 多次刷新后风险/证据/整改/复核/报告历史仍在 |
| 人工处理记录（M48）保留 | ✅ | 抽屉「风险详情」Tab 内复用 `<ManualProcessing>` |

### 验收测试 21 项对照

| # | 项目 | 结果 |
|---|---|---|
| 1 | 风险列表加载 | ✅ 实测 8 项→重跑后 6 项 |
| 2 | 风险统计 | ✅ |
| 3 | 风险等级筛选 | ✅（单元测试 + 实机「全部等级」下拉） |
| 4 | 风险状态筛选 | ✅（单元测试 + 实机「全部状态」下拉） |
| 5 | 风险详情 | ✅ |
| 6 | 证据链展示 | ✅ |
| 7 | 新增证据 | ✅（SGS 报告） |
| 8 | 处理人分配 | ✅（admin → processing） |
| 9 | 创建整改 | ✅ |
| 10 | 提交整改 | ✅（→ awaiting_review） |
| 11 | 文件附件关联 | ✅（attachment_ids=file-sgs-report-1） |
| 12 | 管理员人工复核 | ✅（自审 403 提示 + 通过 → verified） |
| 13 | 操作时间线 | ✅ 6 条 |
| 14 | AI 整改建议 | ✅（真实模型） |
| 15 | 四 Agent 执行记录 | ✅ |
| 16 | Agent 4 审查记录 | ✅（抽屉） |
| 17 | 合规重新审查 | ✅（真实 LLM 重跑） |
| 18 | 三种报告生成 | ✅（full / remediation / review） |
| 19 | 报告下载 | ✅（PDF 流） |
| 20 | 权限控制 | ✅（testuser → 404） |
| 21 | 刷新后数据持久化 | ✅ |

## 5. 测试结果

| 套件 | 结果 |
|---|---|
| 前端全量 `npm run test -- --run` | **44 files / 314 tests passed**（新增 12；改写 2） |
| 前端构建 `npm run build`（vue-tsc + vite） | ✅ 通过 |
| 后端 | 未改动；以 ba5ad39 干净后端验证（仅前端改动） |

> 说明：工作区另一会话正在回退后端（`schemas.py` / `db.py` / `repository.py` 未提交改动导致主树后端导入失败），因此真实验收使用 `git worktree` 在 ba5ad39 上起的干净后端（8021 端口），前端构建产物原样拷入；未触碰后端文件。

## 6. 未对接接口 / 后端需要补充的能力

1. **风险列表缺 `handler_name` / `updated_at`**：前端用 timeline + remediations 逐条富化（每行 2 请求，20 行 = 40 请求）。建议列表直接返回 `handler_id/handler_name` 与 `updated_at`。
2. **风险搜索无服务端参数**：列表接口不支持 `q`；前端取 `page_size=100` 后本地筛选，超过 100 条会漏。建议加 `q`/`sort` 参数或游标分页。
3. **recheck 后 row_key 变化导致处理记录/人工处理记录丢失**：实测重跑后 8 项变 6 项且全部回到 pending，之前 verified 记录与新行无关联。建议重跑按内容匹配保留映射（或提供旧→新 row_key 对照）。
4. **`rejected → processing` 无 API 入口**：复核不通过后，`create_remediation` 只把 pending→processing；`submit` 又要求 processing；实测被驳回后无法重新提交整改（需人工改库或新增「重新整改」接口）。`further_review → awaiting_review` 可用。
5. **复核未校验 remediation_status**：`awaiting_review` 状态下 `review` 一个 `draft` 整改也能通过（实测 `rem-f1ac21` 为 draft 时被 approved→verified）。建议后端要求 `remediation_status == submitted`。
6. **非管理员无用户列表接口**：处理人分配仅管理员可选他人；普通用户只能「分配给自己」。如需普通用户互派，需开放受限用户选择接口。
7. **批量提交只能统一填一条整改措施**：无法逐条不同内容（后端 `items[]` 已支持逐条，但 UI 简化）；后续可加「逐条编辑」。
8. **风险描述（description）字段缺失**：只有 `basis`（风险依据/说明）；页面标注「风险依据 / 风险说明 basis」，未伪造独立描述。
9. **商品型号缺失**：`TaskInfo` 无型号字段；以「商品型号 / 规格参数」展示 `params`。

## 7. 已知问题 / 说明

- **窄内容区表格横向滚动**：报告页为双栏布局，合规内容区约 610px；表格设 `min-width:760px` 后可横向滚动（风险项可点击打开抽屉，操作列需滚动可见）。
- **验证方式说明**：复核「通过 → verified」这一步：UI 表单已实测「自审 SELF_REVIEW_FORBIDDEN」提示；由于无头环境原生 `<select>` 选不了第二选项，改用同一真实 API（admin 复核 handler=testuser 的整改）完成 approved，再回 UI 确认复核记录/状态/统计（已复核通过 1、通过率 100%）。「需补充材料/驳回」路径未在 UI 实机点击（按钮与分支已实现，后端状态机限制见第 6 节第 4 条）。
- **批量提交成功路径**：实测的是逐项失败（无整改记录）分支；成功路径由后端单测与单条提交实测覆盖。
- **`onLocatePending` / `openHumanReview`**：原依赖旧表格 API，现改为滚动到风险列表；不再定位到具体行。
- **旧「合规审查正文」「前三步核验」「执行记录与发布判断」「独立审查与修订记录」**：保留原 Report 页面内容，未被工作台替换。
- **未运行**：E2E Playwright 未运行（本轮用浏览器手工实机验证 21 项）；未接入埋点/权限后端新增字段。
