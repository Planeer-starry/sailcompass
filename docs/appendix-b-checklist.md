# 附录 B · UI 规范 7 页逐条走查（v6.0）

> 依据：`REFACTOR_SPEC.md` 附录 B（UI 规范 7 页要点）与 `docs/design/SailCompass-UI规范.pdf`。
> 走查口径：**以仓库现有代码与截图为准**；每行给出「实现位置（组件 / 文件）+ 截图路径」，未达标或缺少证据的列 TODO，不做口头达标。
> 截图基线：`docs/screenshots/M2`、`M3`、`M4`、`M5`（M2–M5 的 Playwright 产物；后续里程碑重跑会覆盖同名文件，M3b/M4b/M5b 日志已注明「覆盖无功能影响」）。**M7 未重拍截图**。
> 状态图例：✅ 已落地且有截图 · ◐ 已落地但缺截图 · ⚠️ 部分落地/待验证 · ☐ 未落地或证据缺失（TODO）

## p1 · 信息架构与三处旧界面优先改进

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 1.1 | 信息架构：首页 / 出海工作台 / 报告详情 `#/report/{task_id}` / 独立工具 / 支持入口 | `frontend/src/router/index.ts`（`/`、`/report`、`/report/:taskId`、`/report/:taskId/:section`、`/ask`、`/translate`、`/image`、`/help`、`/about`、`/settings`，hash 路由）；布局 `components/layout/{TopBar,SideNav,MobileMenu}.vue` | `docs/screenshots/M2/1280-home.png`（顶栏 + 侧栏 + 入口卡） | ✅ |
| 1.2 | 入口更短：三种填表直接可点 | `views/Home.vue`（手动填表 / 一句话生成 / 拍照识别三张入口卡，`to` 带 `mode` 查询） | `docs/screenshots/M2/1280-home.png`、`docs/screenshots/M2/375-home.png` | ✅ |
| 1.3 | 按任务阶段组织：填写 → 生成 → 审阅 | `views/Workbench.vue`（填写）→ `components/workbench/StageProgress.vue`（生成）→ `views/Report.vue`（审阅） | `docs/screenshots/M2/1280-report.png`（填写页）、`docs/screenshots/M3/1280-report.png`（报告页） | ✅（生成中画面缺截图，见 TODO-04） |
| 1.4 | 红黄风险可行动：待处理数、逐条状态、定位首项 | `components/compliance/ComplianceTable.vue`（`pending` 计数、`locateFirst()` 滚动并聚焦状态控件）、`composables/useComplianceGate.ts` | `docs/screenshots/M3/1280-report.png`、`docs/screenshots/M3/1280-report-compliance-cleared.png` | ✅（定位首项缺截图，见 TODO-06） |

## p2 · 顶栏/侧栏、三种填表与表单字段

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 2.1 | 顶栏固定显示运行模式；桌面左侧主导航 | `components/layout/TopBar.vue`、`ModeBadge.vue`（文字「演示模式 / 真实模型」）、`SideNav.vue`（`≥1200px` 固定 212px；`<1200px` 隐藏） | `docs/screenshots/M2/1280-home.png`、`docs/screenshots/M2/768-home.png` | ✅ |
| 2.2 | 三种填表方式共用一份表单，保留已填内容 | `components/workbench/ProductForm.vue`（唯一表单组件）；`views/Workbench.vue` 根据 `route.query.mode` 只切换「怎么填」，表单同一份 | `docs/screenshots/M2/1280-report.png` | ✅ |
| 2.3 | 一句话填表：标记推断字段与缺失资料；识别为咨询提供「去自由问答」 | `components/fill/IntentFill.vue`（「已按语义推断」标签、`uncertain` 列表、「去自由问答 →」链接到 `#/ask`）；解析走 `POST /api/v1/intent/parse` | 无专门截图 | ☐ TODO-01 |
| 2.4 | 拍照填表：显示识别进度并回填；与已填值冲突先确认再覆盖 | `components/fill/PhotoFill.vue`（`diff` 对比列表，默认不勾选，勾选后才写入；动作经 `POST /api/v1/images/analyze`） | 无专门截图 | ☐ TODO-02 |
| 2.5 | 7 项字段，产品名唯一必填；为空「请填写产品名」并移焦；类目 21 项；语言可多选（≤3）；清空前确认 | `ProductForm.vue`（`REQUIRED_MESSAGE = '请填写产品名'`、`productRef.focus()`、`openClear/confirmClear` 确认弹窗、`MAX_LANGUAGES=3`）；枚举来自 `GET /api/v1/catalog`（`domain/catalog.py`：21 类目 / 13 平台 / 40 市场 / 32 语言） | `docs/screenshots/M2/1280-report.png`（表单全貌） | ◐（必填移焦与清空确认缺截图，见 TODO-03） |

## p3 · 工作台生成与报告审阅

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 3.1 | 生成固定顺序；「正在准备」→ 当前段 → 逐段更新；失败标段落与原因；已完成可查看；重试沿用原资料 | `components/workbench/StageProgress.vue`（`<ol>` 四步、`STATE_TEXT`、失败原因展示、`retry` 事件）；`POST /api/v1/tasks/{id}/retry`；SSE `/api/v1/tasks/{id}/stream` | 无生成中截图 | ☐ TODO-04 |
| 3.2 | 就绪后产品资料折叠为摘要；顶部可展开摘要 | `components/report/ProductSummary.vue`（`aria-expanded` 切换，折叠一行摘要） | `docs/screenshots/M3/1280-report.png` | ✅ |
| 3.3 | 摘要展开 → 进度条 + 四段标签 → 当前结果 | `views/Report.vue`（`ProductSummary` → `SectionTabs` → `MarkdownView`） | `docs/screenshots/M3/1280-report.png` | ✅ |
| 3.4 | 结果末尾「追问本段」；导出按钮与可导出条件在页底 | `components/report/ChatPanel.vue`（末尾追问区，按 `activeSection` 传 `section`）、`ExportDialog.vue`（页底导出入口，禁用原因同屏可见） | `docs/screenshots/M4/1280-report-chat.png`、`docs/screenshots/M3/1280-export-done.png` | ✅ |
| 3.5 | 长报告标题目录与锚点；切换段落保留各段草稿 | `components/report/MarkdownView.vue`（解析 `h2/h3` 生成目录 `md-toc` 与锚点、`scrollTo`）；`ChatPanel.vue` 草稿按段落存 Pinia（`draft` computed） | 无专门截图 | ◐ TODO-05（目录锚点截图） |
| 3.6 | 改写成功替换内容；后续段「待复核」可打开并重新质检；版本历史 ≤20，预览 / 回退 / 导出；删除前确认 | `components/report/SectionTabs.vue`（`tab-review` 标签、手机 `select` 显示「（待复核）」）、`RevisionHistory.vue`（预览 / 回退 / 删除确认弹窗、上限提示）；`POST /api/v1/tasks/{id}/quality/recheck`、`PATCH .../sections/{section}` | `docs/screenshots/M4/1280-restore-export.png`、`docs/screenshots/M4/375-report.png` | ⚠️（删除确认与「待复核 → 重质检」缺截图，见 TODO-05/07） |
| 3.7 | 首次显示「上架文案（商品详情页内容）」；术语说明放旁边可展开行 | `SectionTabs.vue`（`LISTING_LABEL = '上架文案（商品详情页内容）'`）、`GlossaryTip.vue`（可展开术语解释，`aria` 标记） | `docs/screenshots/M3/1280-report.png` | ◐（术语展开缺截图，见 TODO-12） |

## p4 · 合规体检（桌面）

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 4.1 | 合规六列同行；每项可展开原依据；缺少来源「尚无可核实依据」 | `components/compliance/ComplianceTable.vue`（`@container (min-width: 860px)` 六列；`basisText()` 在依据为空时返回「尚无可核实依据」；`source_ok` 字段） | `docs/screenshots/M3/1280-report.png`、`docs/screenshots/M3/1280-report-compliance-cleared.png` | ✅ |
| 4.2 | 红黄从「待处理」改为其他状态后计为已处理；风险等级与处理状态独立显示 | `PATCH /api/v1/tasks/{id}/compliance/{row_key}`（`ALLOWED_COMPLIANCE_STATUS`）；`ComplianceTable.vue` 等级徽标与状态下拉分列；`repository.pending_compliance_count` | `docs/screenshots/M3/1280-report-compliance-cleared.png` | ✅ |
| 4.3 | 「定位首项」滚动到第一条未处理并聚焦状态控件 | `ComplianceTable.vue` `locateFirst()` → `scrollIntoView({block:'center'})` + `target.focus()` | 无专门截图 | ◐ TODO-06 |
| 4.4 | 红黄待处理归零后开放 Word/PDF/Markdown 与段落选择；各入口按拟导出版本检查 | `composables/useComplianceGate.ts`（`canExport = pending === 0`，`reason` 同屏）；`ExportDialog.vue`（三种格式 + 四段复选，导出前带当前段落内容）；后端 `POST /api/v1/tasks/{id}/export` 未清零返回 422 `COMPLIANCE_PENDING` | `docs/screenshots/M3/1280-export-done.png` | ✅ |
| 4.5 | 合规重跑：新增/变化风险回「待处理」；状态仅在可靠对应（`row_key`）时保留 | `POST /api/v1/tasks/{id}/compliance/recheck`；`backend/app/domain/compliance.py`（`row_key` 映射保留旧状态，新增/变化回「待处理」） | 无前后对比截图 | ☐ TODO-07 |

## p5 · 响应式与移动端

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 5.1 | 375px：六列变一张卡；风险先展示再展开依据；只需纵向滚动 | `components/compliance/ComplianceCard.vue`（移动卡片，等级徽标 + 状态下拉；`ComplianceTable` 在 `<860px` 渲染卡片） | `docs/screenshots/M3/375-report.png` | ✅ |
| 5.2 | <768px 侧栏收进菜单；报告页四段换一行段落选择器；生成期间纵向四步进度 | `components/layout/MobileMenu.vue`（汉堡 + 抽屉）；`SectionTabs.vue`（移动 `select#section-select`）；`StageProgress.vue` 纵向列表 | `docs/screenshots/M2/375-home.png`、`docs/screenshots/M3/375-report.png` | ◐（生成中移动端缺截图，同 TODO-04） |
| 5.3 | 底部导出区留安全区；输入框聚焦时折叠固定导出区；键盘展开后仍能发送 | `views/Report.vue`、`ChatPanel.vue`（`window.visualViewport` resize 监听，聚焦时折叠底部导出区） | 无真机键盘截图 | ☐ TODO-08 |
| 5.4 | 375px：正文 ≥15px、页面内边距 16、卡片内距 12–16、触控 ≥44×44 | `frontend/src/styles/tokens.css`（`--fs-body-m: 15px`、`--h-control: 44px`、间距令牌）、`base.css` 移动覆盖 | `docs/screenshots/M3/375-report.png` | ◐（需量测截图/标注） |
| 5.5 | ≥1200px 侧栏 212px；768–1199 收起侧栏；合规区 ≥860px 六列表否则卡片 | `tokens.css`（`--sidebar-w: 212px`）、`SideNav.vue`（`@media (min-width: 1200px)`）、`ComplianceTable.vue`（`@container (min-width: 860px)`） | `docs/screenshots/M2/768-home.png`、`docs/screenshots/M3/1280-report.png` | ✅ |

## p6 · 独立工具与设置

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 6.1 | 自由问答：标题 → 记录 → 输入；认证/平台/物流/选品四类示例；失败可重试 | `views/Ask.vue`（四类示例按钮点击填入不发送；用户/助手气泡；失败重试） | `docs/screenshots/M5/1280-ask.png`、`docs/screenshots/M5/375-ask.png` | ✅（注意该页走后端旧 `POST /api/ask`，见架构 §9-1） |
| 6.2 | 多语翻译：桌面并排；32 种语言；右侧切换译文语言；中文对照与复制 | `views/Translate.vue`（左输入 / 右译文并排、语言来自 catalog 32 种、按 `## lang` 分节、「中文对照」块、复制当前/全文） | `docs/screenshots/M5/1280-translate.png` | ✅ |
| 6.3 | 智能生图：左侧产品名/场景/用途/参考图；右侧生成中占位及图集；场景三种；用途三类 | `views/ImageStudio.vue`（`SCENE_OPTIONS` 3 项：outdoor/home/gift；`KIND_OPTIONS` 5 项：main/detail/detail_square/scene/other；参考图 JPG/PNG ≤8MB；生成结果落库进图集） | `docs/screenshots/M5/1280-image.png` | ✅（「用途三类」按主图/详情图/场景图入口理解；图集删除限制见架构 §9-2） |
| 6.4 | 使用帮助：三步上手 + 可展开术语表（与工作台同文案） | `views/Help.vue`（「三步拿到出海四项报告」+ `GLOSSARY` 展开列表）；与 `data/glossary.ts` 共用 | 无截图纸 | ☐ TODO-09 |
| 6.5 | 罗盘介绍：一句话定位 + 四段箭头 + 风险卡 + 底部返回工作台 | `views/About.vue`（四段流程说明、风险卡 `<dl>`、`router-link to="/report"` 返回） | 无截图 | ☐ TODO-09 |
| 6.6 | 设置：文本/识图/生图三块；密钥遮蔽；检测中/成功/失败；失败保留修改内容 | `views/Settings.vue`（`type=password` + 显示切换、`LoadingState`/`ErrorState`/`SuccessState`、托管模式只读提示） | `docs/screenshots/M5/1280-settings.png` | ✅ |
| 6.7 | 顶栏始终文字标明「演示模式」或「真实模型」；每个工具保留空态/进行中/成功/失败；出错说明原因并可重试 | `ModeBadge.vue`（文字 + 颜色）；`components/common/{EmptyState,LoadingState,SuccessState,ErrorState}.vue`；`ErrorState` 含 `role="alert"` | `docs/screenshots/M2/1280-home.png`、`docs/screenshots/M5/1280-settings.png` | ✅ |

## p7 · 设计令牌、a11y 与验收

| # | 规范要点 | 实现位置（组件 / 文件） | 截图 / 证据 | 状态 |
| --- | --- | --- | --- | --- |
| 7.1 | 颜色令牌 12 项 | `frontend/src/styles/tokens.css`（`:root`）；取值表见 `docs/ui-tokens.md` | 文档有值，无界面截图 | ◐ TODO-10 |
| 7.2 | 字体系统 苹方/微软雅黑；桌面 28/38、20/28、14/22；手机 24/32、18/26、15/24 | `tokens.css`（`--fs-title/--fs-section/--fs-body` 及 `-m` 手机令牌、`--font-stack`）；`base.css` 在 `≤767px` 覆盖 | 无截图 | ◐ TODO-10 |
| 7.3 | 间距 4/8/12/16/24/32；圆角 8–10；按钮与输入高 44；主按钮 hover #1C47AC；焦点外描边 2px + 2px 间隔 | `tokens.css`（`--sp-1..8`、`--r-control: 8px`、`--r-card: 10px`、`--h-control: 44px`、`--c-primary-hover: #1C47AC`、`--focus-ring`）；`ProductForm.vue` / `ExportDialog.vue` 等 `:focus-visible` 使用 `box-shadow: var(--focus-ring)` | 无截图 | ◐ TODO-10 |
| 7.4 | 禁用时同屏保留原因；风险徽标颜色 + 文字；主要文字对比度 4.5:1 | `ExportDialog.vue`（`export-gate-hint` / `gate-reason` 同屏文案）；`ComplianceTable.vue` / `ComplianceCard.vue` 等级徽标含文字；对比度待 axe 抽检 | `docs/screenshots/M3/1280-export-done.png` | ⚠️（徽标文字与对比度以 M7 T1 + axe 结果为准） |
| 7.5 | a11y（M7）：Toast `role=status/aria-live`；Modal 焦点陷阱 + ESC + 关闭归还焦点；所有可聚焦元素 `--focus-ring`；风险徽标文字 | M7 T1 写集：`components/common/ErrorState.vue`、`components/compliance/{ComplianceTable,ComplianceCard}.vue`、`components/fill/{IntentFill,PhotoFill}.vue`、`components/report/{ChatPanel,ExportDialog,RevisionHistory}.vue`、`components/workbench/ProductForm.vue`、`composables/useFocusTrap.ts`、`tests/e2e/axe.spec.ts`（文件已就位） | 无截图；本次文档定稿未执行扫描，验收以 M7 日志中 `axe.spec.ts` 的 critical/serious=0 实际输出为准 | ☐ TODO-11 |
| 7.6 | 验收：录入 7 项、产品名必填、回填可检查、进度逐段可见；桌面六列表/手机六字段卡；红黄处理完才可导出；375px 可纵向操作；键盘弹出仍能发送；焦点与运行模式清晰；沿用 hash 路由与现有接口；联调核对人工状态、回退版本与实际导出内容 | E2E：`frontend/tests/e2e/{responsive,m3b,revision,tools}.spec.ts`（+ M7 `axe.spec.ts`）；截图基线 `docs/screenshots/M2–M5` | 截图覆盖主流程；axe 与真机键盘未闭环 | ⚠️ 部分（TODO-08 / TODO-11） |

## TODO 汇总（诚实清单）

> 以下为**本轮走查未闭环**的项。截图类 TODO 建议在 M7 收尾时用 Playwright 统一补拍并落到 `docs/screenshots/M7/`；功能类 TODO 按里程碑另行排期。

| 编号 | 待办 | 原因 / 影响 | 建议动作 |
| --- | --- | --- | --- |
| TODO-01 | 补「一句话填表」截图（推断标记 + 咨询跳转） | 现有截图集无意图填表画面 | Playwright 在 `/report?mode=intent` 填入一句话后截图 `M7/1280-intent.png` |
| TODO-02 | 补「拍照填表」diff 确认截图 | 现有截图集无识图对比画面 | 上传 `demo_images` 产品图，截 diff 勾选态 |
| TODO-03 | 补产品名必填移焦、清空确认截图 | 行为已在 `ProductForm.vue` 实现，缺视觉证据 | 空表单提交 / 点清空后截图 |
| TODO-04 | 补生成中进度截图（桌面 + 375） | `StageProgress` 已实现，但 M2–M5 未保存生成中画面 | 演示模式生成时（四段约 2.4s）录屏/截图 |
| TODO-05 | 补 Markdown 目录锚点、版本删除确认截图 | 功能已实现，缺截图 | 长报告 + 版本删除弹窗各一张 |
| TODO-06 | 补「定位首项」滚动聚焦截图 | 功能已实现（`locateFirst()`） | 手动制造多项待处理并点击定位 |
| TODO-07 | 补合规重跑前后对比截图 | 功能已实现（`compliance_v1` + `row_key`） | 重跑前/后各一张，标注状态保留 |
| TODO-08 | 补 375px 真机/模拟键盘下追问与底部导出区截图 | `visualViewport` 逻辑在桌面浏览器无法验证 | 移动设备或 Playwright 设备模拟，记录键盘行为 |
| TODO-09 | 补 Help / About 页面截图 | 现有截图集未覆盖 | Playwright 截图 `M7/1280-help.png`、`M7/1280-about.png` |
| TODO-10 | 补令牌 / 焦点环视觉证据截图 | `tokens.css` 与 `docs/ui-tokens.md` 已有值，缺界面级证据 | 截取按钮 hover、焦点环、风险徽标 |
| TODO-11 | axe 全量扫描结果（6 路由 critical/serious=0） | `tests/e2e/axe.spec.ts` 已就位，但本轮文档定稿未执行扫描、未记录输出 | 跑 `tests/e2e/axe.spec.ts` 并把真实输出写入 M7 日志 |
| TODO-12 | 补术语展开（`GlossaryTip`）与「上架文案（商品详情页内容）」全称截图 | 功能已在 `SectionTabs`/`GlossaryTip` 实现 | 报告页点开术语并截图 |

## 走查结论

- **p1–p6 的界面结构与交互规则**均能在代码中找到明确实现位置，主流程截图（首页、工作台、报告、合规、导出、追问、版本、工具页）覆盖完整。
- **p7 的 a11y 与视觉证据**是本轮最大缺口：设计令牌取值有文档但无截图；焦点陷阱、焦点环与 axe 清零由 M7 T1 交付，需以实际扫描结果作为达标依据。
- **未达标不隐藏**：生成中画面、意图/拍照填表、帮助/介绍、删除确认、定位首项、合规重跑、真机键盘等均列入 TODO，待补证据后把状态改为 ✅。