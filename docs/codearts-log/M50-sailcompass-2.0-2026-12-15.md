# SailCompass 2.0 全平台综合升级 · 交付报告

> 日期：2026-12-15　分支：`feat/v6-baseline`（HEAD 29b8439 + 本轮）
> 范围：渐进式升级（保留技术栈 FastAPI + SQLModel + Vue3 + Vite + TS、保留华为云/CodeArts 部署结构）
> 说明：大部分 2.0 能力由 GPT 在 12-14 夜间～12-15 上午落地（多数已提交在前序 M47–M49 提交中，一部分为未提交 WIP）；
> 本轮由我收尾：恢复设计系统 tokens、修复存档计数 bug、补测试、实机走查、提交推送。

---

## 1. 原有架构分析（现状）

| 层 | 现状 |
|---|---|
| 前端 | Vue 3 + Vite + TypeScript + Pinia + vue-router（hash 路由）+ 自研组件（无 UI 框架）；Vitest 单元测试 + Playwright e2e（未跑） |
| 后端 | FastAPI + SQLModel + SQLite/PostgreSQL 双后端（`MemoryRepository` / `SqlRepository`）；`/api/v1` REST；Session Cookie 鉴权；`ApiError` 统一错误信封 |
| 数据 | `task`（报告任务）、`task_section`、`compliance_row`、`compliance_rule`、`manual_processing_version`、`risk_*`（M47）、`compliance_report`、`image_asset`、`llm_call`、`plan_membership` 等；`init_db()` 幂等迁移 |
| 路由 | `/home`、`/workspace`、`/report/:taskId[/:section]`、`/projects/:taskId`、`/products`、`/insights`、`/listing`、`/compliance`、`/sales-forecast`、`/warehouse-risk`、`/translate`、`/image`、`/brand-operations`、`/certificates`、`/compare`、`/ask`、`/plans`、`/settings/*`、`/admin` 等 |
| 导航 | 侧边栏 `SideNav.vue` + `navLinks.ts`（首页 / AI 工作台 / 报告工作台 / 核心工具 / 更多工具折叠 / 专业版 / 设置） |
| 四 Agent | `pipeline.py` 串行 4 段（product→insight→listing→compliance）+ `agent_audit.py` 独立审查/修复预算（`MAX_REPAIR_ATTEMPTS=2`） |
| 权限/会员 | 账号（admin/user/visitor）+ Session；`plan_membership`（会员状态/到期） |
| 后台任务 | `report_jobs`（租约/过期/中断/续租/恢复）；任务状态持久化于 task 行 |
| 部署 | Dockerfile + docker-compose；华为云 CodeArts 构建（`.codeartsdoer`）、`codearts_proof/` 交付记录；本机 8020 可跑 |

---

## 2. 全局 UI 改动

**已完成（P0）**
- 冰川蓝设计系统 tokens：`frontend/src/styles/tokens.css`（`--glacier-primary:#55a9e8`、`--glacier-deep:#286f9c`、`--glacier-ink:#17364a`、`--glacier-page:#f2f8fc`、`--glacier-wash:#eaf6fc`、`--glacier-line:#dceaf1`、`--glacier-success/warning/danger` 等；`--c-*` 旧变量映射到 glacier）。
- `PageHeader.vue`（经 `WorkspaceHeading`）：统一图标容器(48px)、标题、描述、右侧操作；已在 15 个视图使用（Ask、BrandOperations、CertificateVerification、CompetitorCompare、ImageStudio、MarketResearchProduct、Operations、ProductProject、ReportDrafts、ReportHub、SalesForecast、SelectionOpportunity、Translate、WarehouseRisk、Workbench）。
- `PageTabs.vue`：统一子导航（链接式/按钮式，active 指示条、aria-current/aria-pressed、自动滚动定位）；用于 SalesForecast（分析工作台/AI 选品机会/单品销量预测/商品利润分析/我的选品库）、ProductProject（8 个 Tab）、ReportHub 等。
- `tokens.css` 曾被误回退成旧配色（36 个组件仍引用 `--glacier-*` → 样式断裂，页面发灰）；本轮已恢复到 HEAD 的冰川蓝版本并重新构建。

**部分完成**
- 部分非工具页（Home 落地页、Account、Plans、Help/About、AdminConsole）保持各自既有版式，未套 PageHeader（属有意保留：首页为营销落地页，管理台为独立布局）。

## 3. 首页改动

- `/home`：未登录 = 产品落地页（hero、产品演示、可选平台、工具中心、方案、流程）；登录后 = **按用户成熟度分流** 的 `HomeWorkspace`：
  - 新用户（`audience=new`）：欢迎语 + 三步引导（01 创建商品项目 / 02 分析商品和目标市场 / 03 生成 Listing 与商品图片）+ 四大工具中心入口 + 示例商品（明确标注「示例商品/演示内容」）。
  - 成长用户（`growing`）：欢迎语 + 「继续处理」卡 + 今日出海建议 + 最近商品项目 + 任务概览。
  - 成熟用户（`established`）：个性化欢迎 + 最近项目 + 待处理风险 + 今日建议 + 报告入口，不重复新手教程。
- **今日出海建议**：基于真实数据（compliance 待处理红黄风险、compliance_review state、未完成分析等）生成，每条带跳转动作；无真实依据则不生成。
- **会员条**：当前会员等级 / 特性 / 到期时间 / 存档计数（本轮新增 archive 计数，见下）。
- **默认登录页**（5.5）：`router/loginDestination.ts` 提供 首页 / AI 工作台 / 上次访问 三选项；`Settings` 有「默认登录页面」控制；登录后按偏好跳转；`App.vue` 记录「上次访问」工作区页面（仅工作区白名单页面）。

## 4. AI 工作台改动（`/workspace`）

- `UserWorkspace.vue` → `HomeWorkspace.vue(portal=false)`：全局 AI 输入框（商品名/链接/任务描述 + Ctrl+Enter）、上传商品资料、选择商品项目、开始 AI 分析、创建商品项目、AI 智能选品、我的项目、查看历史任务。
- 「按任务找工具」四大中心（带筛选 Tab）：市场决策中心（AI 智能选品 / 市场调研 / 竞品分析 / 销量预测 / 仓库风险）、商品运营中心（产品分析 / Listing 优化 / 多语言翻译 / 品牌运营）、视觉创作中心（智能生图 / 商品主图 / 场景图 / 广告素材）、合规管理中心（合规检测 / 证书核验 / 风险档案）；每个入口连既有真实路由。
- 会员条、最近项目、草稿、存档计数复用首页组件。
- 未登录访问 `/workspace` → 访客引导 + 示例入口（非空白）。

## 5. 商品项目中心改动

- `/projects/:taskId`（`ProductProject.vue`）：统一项目导航 8 Tab — 项目概览 / 商品资料 / 市场分析 / Listing / 视觉素材 / 品牌运营 / 合规档案 / 执行记录。
- 项目概览：报告进度 x/4（分段状态 + 直接跳转）、下一步推荐（待处理风险 / 待确认核验 / 待执行运营任务）、最近活动、待处理红黄风险数、跨工具入口（智能生图/品牌运营/证书核验/竞品分析，自动带 `report` + `project=1`）。
- 项目档案 `ProjectArchive.vue` + `GET /api/v1/projects/{id}`：按项目汇总 images / brand / operations / documents / comparisons / forecasts / research / reports / activity；`POST /api/v1/projects/{id}/{images,brand,operations,reports,research,comparisons,documents}` 落库关联（服务端，非 localStorage）。
- 文件附件：`FileDrop` → `POST /projects/{id}/documents`（提取文字归档）。
- **本轮修复**：`overview.archive` 计数（memory 后端 `archive_counts` 用 `demo is False` 判断，但新建任务缺省无 demo 键 → 非演示报告被漏计 reports=0）。已改为 `not item.get("demo")`，并新增参数化测试覆盖 memory/sql 两后端 + 账号隔离 + 演示/删除/他人/原图(source) 排除。
- 跨工具数据读取：ImageStudio / BrandOperations / CertificateVerification / CompetitorCompare 通过 `report`(taskId)+`project=1` query 读取同一商品项目资料；ProjectArchive 实时展示已回存结果。

## 6. 四 Agent 改动

- 现有四 Agent 串行架构（product → insight → listing → compliance）保留。
- Agent 4 独立审查：`agent_audit.py`（`audit_record`、`independent_findings`、`repair_budget`、`MAX_REPAIR_ATTEMPTS=2`），输出 `overall_status` / `findings` / `agent_results` / `phase`（initial / re-audit / human-recheck）/ `final_recommendation`。
- 动态纠错：`pipeline` 修复循环（`AgentRepair`：attempt / finding_ids / sections / changes / state），审查→定位→修复→再审查；超预算进入人工复核。
- 可视化：`AgentAuditCenter.vue`、`ExecutionDetails.vue`、我的 M49 `ComplianceAgentWorkflow`（四阶段执行状态/内容长度/版本/审查结果 + Agent 4 详情抽屉 + 重新审查）；报告页「智能体证据」`AgentTracePanel`。
- 证据链/来源：`ReportEvidence.vue`、`AgentTracePanel`、`RuleEvidence`（rule_id/value/source/source_url/collected_at）；合规工作台的证据链（M47，8 类型/4 来源，AI 不可标官方）。
- 说明：审查是独立规则+模型核验（非单纯模型自评），但最终「真值」仍需人工复核——页面未把它包装成官方认证。

## 7. 联网数据 / 数据可信度改动

- 市场调研 / 选品 / 竞品分析 / 销量预测：既有实现带来源、采集时间、样本/覆盖、限制说明；`MarketForecastResults.vue` / `SelectionCalculators.vue` 展示「数据不足/样本不足/置信度不足/需补充资料」等状态；`ReportEvidence` 区分来源；demo 模式明确标注「演示」。
- 仓库风险预测 `warehouse_planning.py`：limitations 明确（样本未覆盖/缺销量历史/缺预测等），不编造精确数字。
- **需外部服务**：真实联网搜索/平台数据依赖模型与搜索配置（`.env`），本地为 demo 强制模式（`LLM_FORCE_DEMO`）；未接 Amazon SP-API 等授权数据源。

## 8. 智能生图改动

- `ImageStudio.vue`（1443 行）：左侧创作控制台 + 右侧画廊；出图方式（商品视觉套图/批量/单张）、图片类型（主图/详情图/场景图/广告素材/其他）、张数、平台构图预设（`data/imageSpecifications.ts`：Amazon/Shopify/Etsy 尺寸提示，仅按实际尺寸提示，不宣称平台已审核）。
- 画廊分类：全部 / 已收藏 / 本次生成 / 主图 / 详情图 / 场景图 / 其他（广告等）/ 项目图片；收藏；批量下载；保存/关联到商品项目（`POST /projects/{id}/images`）；项目参考图。
- 小罗盘 → 生图草稿：支持 `?report=&project=1&assistant=visual&targetMarket=&mode=`，读取报告卖点/同市场分析准备草稿，提示「核对参数后点击生成才会调用图片模型」（不自动生成、不自动发布）。实机验证通过。
- 未做：跨图外观一致性硬约束（依赖模型能力，仅提示词层面）；未接平台审核。

## 9. 品牌运营改动

- `BrandOperations.vue`：左资料（商品/品牌/市场/渠道/目标/消费者/调性/卖点）+ 右策略（品牌定位/市场策略/内容策略/30 天营销日历/执行计划）。
- `data/brandCalendar.ts`：解析 30 天日历（日期/渠道/主题/类型），`operationFor` 映射为运营任务；支持编辑/保存（`POST /projects/{id}/brand`、`/operations`）/导出/转运营任务；计划 ≠ 已发布（文案明确）。
- 项目档案「品牌运营」Tab 回显已保存内容。

## 10. 证书核验改动

- `CertificateVerification.vue`：三阶段（证书识别 OCR → 信息核验 → 人工复核）；字段（编号/签发机构/持有人/型号/认证范围/有效期）；`data/certificates.ts` 到期提醒与日期校验。
- 明确区分 OCR / 官方记录查询 / 人工复核；无真实官方记录不显示「核验通过」；历史、商品关联、复核记录、官方查询依据链接。
- **需外部服务**：真实官方查询渠道未接入（Amazon 合规数据库等需授权），页面提供官方查询入口与人工核对记录。

## 11. 小罗盘 AI 助手改动（本轮完成的部分）

- `FloatingAssistant.vue`：读取当前路由任务上下文（`route.params.taskId` / `query.report`）→ 欢迎语显示商品名、工具区新增「附上…报告摘录 · 商品」按钮（把 insight/listing 摘录作为附件），对话历史随上下文重置。
- `prepareDraft`：识别「生成/制作…图片/主图/场景图/宣传图」等意图 → 准备「生图草稿」路由（带 report / project=1 / assistant=visual / targetMarket / mode）并在对话中给出「核对生图草稿 →」链接；**点击后才跳转，生成仍需用户在生图页确认**（无自动操作/自动发布，符合确认要求）。
- 实机验证：项目页 → 小罗盘 → 输入「根据这个商品的市场分析，生成适合美国市场的商品图片」→ 回复草稿提示 + 链接 → 跳转 ImageStudio 已预填商品与草稿提示。
- 说明：助手仍走既有问答（`useAskConversation` + `/api/v1/ask`）；跨工具动作仅做「草稿/跳转」，未做通用工具编排。

## 12. 会员系统改动

- 首页/工作台会员条：会员等级、特性（前 2 条）、到期时间、存档计数（非演示报告/生成图）。
- `plans` / `plan_membership` 沿用既有（专业版、用量/成本面板 `AdminUsagePanel` 等）。
- **未实现**：免费/专业/团队三级的「项目数量 / AI 分析次数 / 生图次数 / 批量分析 / 期限 / 团队协作」硬额度校验（后端 quota 校验未新增）；团队版未做。属「尚未实现」。

## 13. 任务队列 / 可靠性改动

- `report_jobs`（`domain/report_jobs.py` + `storage/report_jobs.py`，12-14 已提交）：执行租约（RUN_LEASE）、过期回收、中断、续租、`claim_report_retry`、`expired_reports`、`guard_*_write`/`lock_task`/`stop_metadata`。
- 任务状态持久化（task 行）；服务重启后未完成任务可按状态恢复或进入明确失败流程；`/api/v1/report-jobs/*` 相关接口（此前 M48 合并）。
- 本轮未改动该部分；后端全量测试通过（1489）。

## 14. 测试结果（本轮实测）

| 套件 | 结果 |
|---|---|
| 后端全量 `pytest tests` | **1489 passed / 0 failed**（新增 2：`test_overview_archive_counts_only_owned_real_items[memory]` + `[sql]`，其中 memory 用例先暴露了 archive_counts 的 demo 缺省 bug，修复后通过） |
| 前端全量 `vitest run` | **46 files / 326 passed**（新增 12：`pageChrome.spec.ts` 6 + `loginDestination.spec.ts` 6） |
| `npm run build`（vue-tsc + vite） | ✅ 通过（dist 已重建，含 glacier tokens） |
| 实机走查（Chromium, 8020, admin 登录） | 首页（登录后欢迎页/今日出海建议/最近项目/任务概览）、`/workspace`（四大中心 + 筛选 Tab）、`/warehouse-risk`（PageHeader + 操作）、`/sales-forecast`（PageHeader + 5 PageTabs）、`/projects/:id`（8 Tab 项目页）、小罗盘 → 生图草稿（预填成功）；**控制台无错误** |
| 未跑 | Playwright e2e 未跑；未做多分辨率逐页截图回归 |

## 15. 未完成事项

| 项 | 状态 | 说明 |
|---|---|---|
| 会员三级硬额度（项目数/AI次数/生图次数/期限/团队） | 尚未实现 | 沿用既有会员状态；后端 quota 校验未新增 |
| 团队版 / 团队协作 | 尚未实现 | 仅个人账号体系 |
| 真实平台 API（Amazon SP-API、Shopify 等） | 需外部服务 | 需授权 |
| 官方证书查询渠道 | 需外部服务 | 页面仅提供官方入口 + 人工复核 |
| 图片「同商品外观一致」硬约束 | 部分完成 | 依赖模型/提示词，无逐图一致性校验 |
| 真实联网搜索数据 | 需外部服务/配置 | 本地 demo 强制演示模式（`mode.demo=true`）；真实模式需配置模型/搜索 |
| 默认登录页偏好 | 部分完成 | 存 localStorage（按账号）不同步服务端 |
| 小罗盘通用工具编排（自动调用多工具） | 部分完成 | 目前仅「报告上下文 + 生图草稿跳转」，其余走问答 |
| e2e/多尺寸回归、真实用户试点 | 未做 | — |

## 16. 后续开发建议

1. 会员额度：在 `plans` 增加 `limits`（projects / ai_calls / images / retention / seats），在创建任务、生图、分析入口做后端硬校验并返回 402/403 统一错误文案。
2. 商品项目：给 `task_id` 增加项目别名/封面/归档状态；`/projects` 列表分页；项目活动流统一（当前来自多表拼装）。
3. 联网可信度：为搜索/抓取结果建立 source 表（URL/采集时间/摘要/主题），报告引用可直接跳转；预测模块展示可解释的置信区间与样本量。
4. 四 Agent：把 repair 轮次/差异做成报告页时间线（已有 agent_audits 数据，可再复用）；增加人工复核入口。
5. 额度与成本：结合 `llm_call` 记录做按项目/用户的成本归因。
6. 小罗盘：把「草稿 → 跳转」扩展为受控 tool-call（确认卡片 + 仅白名单动作），保留审计。
7. 测试：补 Playwright 关键路径（登录→首页→工作台→项目→工具→生图→证书）；CI 里接 `npm run build` + 前后端全量测试。
8. 部署：服务器 116.204.125.69 仍为旧版，需按发布流程更新到 29b8439+。

---

### 本轮（12-15 12:00 后）实际改动

- `frontend/src/styles/tokens.css`、`frontend/src/components/workbench/ProductForm.vue`：从旧配色回退状态 **恢复为 HEAD 冰川蓝**（否则 36 个组件 `var(--glacier-*)` 失效）。
- `backend/app/storage/repository.py`：修 `MemoryRepository.archive_counts` 的 demo 缺省 bug。
- `backend/tests/api/test_project_files.py`：新增 archive 计数参数化测试。
- `frontend/src/components/common/__tests__/pageChrome.spec.ts`：PageHeader/PageTabs 6 用例。
- `frontend/src/router/__tests__/loginDestination.spec.ts`：默认登录页 6 用例。
- 本报告 `docs/codearts-log/M50-sailcompass-2.0-2026-12-15.md`。
- 提交内容同时包含 GPT 的未提交 WIP：`projects_v1.py` / `repository.py`(archive_counts) / `projects.ts` / `HomeWorkspace.vue`(archive 条) / `FloatingAssistant.vue`(上下文+生图草稿)。
