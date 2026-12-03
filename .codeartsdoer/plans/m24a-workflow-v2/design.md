# M24a 报告工作流 v2（product → insight → listing → compliance，第一步保留 quality）

## 1. Requirements

### R1: 任务版本字段 workflow_version
任务携带版本号区分新旧工作流。
- The system shall 在 task 表新增 `workflow_version`（int，默认 1），db.py 以幂等补列（`DEFAULT 1`）兼容既有库；已存在的旧任务保持 1。
- When 创建任意新任务（v1 API / 旧 /api 演示 / 演示模式），the system shall 写入 `workflow_version = 2`。
- When POST /api/v1/tasks、GET /api/v1/tasks、GET /api/v1/tasks/{id}、POST /api/v1/tasks/{id}/retry 返回，the system shall 在 task 对象中包含 `workflow_version` 字段。
- Where OpenAPI 导出，the system shall 的 task 响应 schema 包含 `workflow_version`（paths 数量保持 68 不变）。

### R2: v2 五段流水线（product 新首段）
- The system shall 定义 v2 阶段列表 `("product", "insight", "listing", "compliance", "quality")`，按 task.workflow_version 选择阶段列表；v1 任务继续使用旧四段列表。
- The system shall 新增 product 段提示词 `backend/app/agents/prompts/product_analysis.md`（产品分析：区分已提供的规格 / 可支持的卖点 / 待确认项，输出 Markdown，含 ## 产品定位 / ## 已确认规格 / ## 可支持卖点 / ## 待确认项 四节）。
- When v2 任务执行 product 段，the system shall 用新提示词生成产品分析并落库（演示模式组装内置样例文本 ≥300 字符，缺失资料标「待确认」，不编造）。
- When v2 任务执行 insight 段，the system shall 将 product 段正文作为输入传入市场洞察（v1 任务不传，行为逐字符不变）。
- The system shall 定义 v2 前置表：product: ()、insight: (product)、listing: (product, insight)、compliance: (product, insight, listing)、quality: (product, insight, listing, compliance)。
- The system shall 演示模式新任务同样走 v2 五段（含 product），五段顺序执行且每段落版本记录（revision version=1）。

### R3: 旧任务兼容（v1 行为不变）
- While task.workflow_version = 1，the system shall 完全走旧四段流程（insight/listing/compliance/quality），前置校验、重试白名单、演示行为均与现状一致。
- When v1 任务查询详情，the system shall 返回 sections.product = ""（product 段不存在）。
- When 对 v1 任务请求 from_stage="product" 重试，the system shall 返回 400 VALIDATION_ERROR（field=from_stage）。
- When 断点重试，the system shall 按任务自身版本的阶段列表校验前置与起始段。

### R4: 前端配套（不改前端文件）
前端 reportWorkflow.ts 已按 workflow_version 渲染（v2 → REPORT_STAGES 四标签；v1 → LEGACY_STAGES）。本需求是后端为「前端已就绪」提供支撑，前端文件零改动。
- When v2 任务建立 SSE stream，the system shall 按任务版本推送段落事件（v2 含 product，无内容段不推送，v1 事件序列与现状一致）。
- When v2 任务导出报告（md/docx/pdf，sections 含 product），the system shall 接受 product 并在报告最前渲染「产品分析」节；v1 导出行为不变。
- When 合规快照写入，the system shall 继续按四段（insight/listing/compliance/quality）记录 section_versions（M8c 契约不变，快照不含 product）。

### R5: 测试与验收
- The system shall 现有全量测试通过（基线 824 passed），因新任务默认 v2 引起的种子任务语义漂移，用「种子任务显式降级 v1」方式适配，不改变被测的 v1 行为语义。
- The system shall 新增 ≥15 用例覆盖：新任务 workflow_version=2、旧任务=1 行为不变、v2 五段顺序执行、product 前置为空、insight 输入含 product 正文、v1/v2 断点重试各自校验、列表/详情返回 workflow_version、演示模式 v2。
- 验收（真实执行）：pytest 全绿；演示模式新建任务 workflow_version=2 且五段有内容、product 段 ≥300 字符；构造的旧任务 workflow_version=1 且四段旧流程正常读；v2 任务从 listing 断点重试后 product/insight 保留；openapi 重导出；日志 docs/codearts-log/M24a-v2-日期.md。

## 2. Technical Design

### 2.1 Architecture and Implementation Boundaries

分层沿用既有结构：`storage`（models/db/repository 双仓储）→ `domain/pipeline.py`（纯流水线域逻辑）→ `agents`（LLM 封装）→ `api/v1`（薄适配路由）。task_manager（storage/memory.py 门面）转发 repository。

- 数据模型：Task 表新增 `workflow_version` 列（默认 1）。创建入口只有一个：`Repository.create_task()`（memory 与 sql 双实现），在创建时写 2——所有入口（v1 API、旧 /api、测试种子）自动获得 v2，无需各调用方传参；已落库旧行由列默认值补 1。
- 流水线版本化：pipeline.py 保留 `PIPELINE_STAGES` / `STAGE_PREREQUISITES`（v1 常量，旧测试与快照逻辑继续引用），新增 V2 常量与 `stages_for(workflow_version)` 选择函数；`check_prerequisites` 增加带默认值 1 的版本参数（旧两参调用兼容）。
- product 段：新 agent 函数 `product_analysis`（新提示词）+ 演示模式由 demo/builder.py 组装内置样例。insight 段输入扩展通过 `market_insight` 新增 `product: str = ""` 关键字参数实现（默认空串，v1 调用点签名不变）。
- 快照与导出：`write_compliance_snapshot` 保持遍历四段（M8c 版本核对契约不变）；exporters 三格式在最前渲染 product 节（不编号），内容缺失自动跳过。
- stream.py 段序列用 `stages_for` 版本化，无内容段既有跳过逻辑保证 v2 种子任务（无 product 内容）不发 product 事件。
- 响应模型：schemas.py 新增六个响应模型（TaskBriefOut / TaskCreateOut / TaskRetryOut / TaskListItemOut / TaskListOut / TaskDetailOut），任务四接口挂 response_model，字段精确覆盖现有响应键 + workflow_version（FastAPI 过滤不丢字段）。
- out of scope：第二步的 quality 合并进 compliance、product 段改写/重算（WRITABLE_SECTIONS 不动）、旧 /api 路由响应结构、前端任何文件。

### 2.2 Interface Contracts

#### C-STORAGE-VERSION@1: 任务版本列与双仓储读写
- Provider / Consumers: storage 层（T1 提供）；消费方 domain/pipeline（T2）、api/v1（T3）、tests（T4）
- Requirements: R1, R3
- Public surface（精确）:
  - `backend/app/storage/models.py` 的 `Task` 类新增列 `workflow_version: int = Field(default=1)`
  - `backend/app/storage/db.py` `init_db()` 幂等补列（复用既有 task_columns 检查模式）：`ALTER TABLE task ADD COLUMN workflow_version INTEGER DEFAULT 1`（postgresql 加 `IF NOT EXISTS`），注释标注 M24a
  - `backend/app/storage/repository.py`：
    - `SECTION_FIELDS = ("product", "insight", "listing", "quality")`（product 加入首位；compliance 保持独立处理路径）
    - `MemoryRepository._new_task()` 返回 dict 新增键 `"workflow_version": 2`；`create_task` 不再单独改该键
    - `SqlRepository.create_task` 写 `Task(id=..., status="running", owner_id=..., workflow_version=2, created_at=...)`
    - 双仓储 `get_task` 返回 dict 新增键 `"workflow_version"`（memory: `int(task.get("workflow_version", 1))`；sql: `int(task.workflow_version or 1)`）
    - 双仓储 `update_task(**kwargs)` 支持 `workflow_version` 键（int 赋值；仅测试与适配用，其余路径不写）
    - 双仓储 `list_tasks` 投影 dict 新增键 `"workflow_version"`
- Ownership: T1 独写 models.py / db.py / repository.py；T2、T3、T4 只读
- Failure semantics: 无新错误码；旧行读出 1（列默认），create_task 新行恒 2；重复 init_db 幂等不报错
- Status: READY

#### C-PIPELINE-STAGES@1: 版本化阶段列表与前置校验
- Provider / Consumers: domain/pipeline（T2 提供）；消费方 tasks_v1（T3）、stream（T3）、tests（T4）
- Requirements: R2, R3
- Public surface（精确）:
  - 保留 `PIPELINE_STAGES = ("insight", "listing", "compliance", "quality")` 与 `STAGE_PREREQUISITES`（v1，内容不变）
  - 新增 `PIPELINE_STAGES_V2 = ("product", "insight", "listing", "compliance", "quality")`
  - 新增 `STAGE_PREREQUISITES_V2: dict[str, tuple[str, ...]] = {"product": (), "insight": ("product",), "listing": ("product", "insight"), "compliance": ("product", "insight", "listing"), "quality": ("product", "insight", "listing", "compliance")}`
  - 新增 `def stages_for(workflow_version: int) -> tuple[str, ...]`：2 → PIPELINE_STAGES_V2，其余 → PIPELINE_STAGES
  - `check_prerequisites(task: dict, start_stage: str, workflow_version: int = 1) -> None`：默认参数 1 保证旧两参调用兼容；按版本选前置表，语义不变（MissingPrerequisiteError 消息格式不变）
  - `run_demo_pipeline(task_id: str, from_stage: str | None = None)`：None → 取 `stages_for(task 版本)[0]`；显式 from_stage 不在该版本列表 → 回退首段（保持原 fallback 语义）；steps 按版本组装——v2 在四段 steps 前插入 `("product", {"product": data.get("product", "")})`（data 来自 build_demo_result）；完成时 `progress=len(steps)`（v1=4 不变，v2=5）；其余（opportunity 评分、快照写入时机、demo_notice）不变
  - `run_pipeline(task_id: str, info: dict, cfg=None, from_stage: str | None = None)`：同 from_stage 规则；v2 新增 product 分支（与 insight 分支同构：preview.capture → append_result(product=...) → set_section_time/set_current_version/add_revision "首次直出"）；v2 的 insight 调 `market_insight(info, cfg=cfg, product=<product 正文或 "">)`（正文取 `result.get("product") or ""`，重试时复用）；v1 保持 `market_insight(info, cfg=cfg)`；完成时 `progress=len(stages_for(版本))`
  - `write_compliance_snapshot` 保持遍历 `PIPELINE_STAGES`（四段），M8c 快照契约不变
- Ownership: T2 独写 backend/app/domain/pipeline.py；T3、T4 只读
- Failure semantics: 前置缺失仍抛 `MissingPrerequisiteError(stage, missing)` → demo 标 failed；未知段仍回退首段
- Status: READY

#### C-AGENT-PRODUCT@1: product 段 agent 与演示内容
- Provider / Consumers: agents + demo（T2 提供）；消费方 pipeline（T2 自身）、tests（T4）
- Requirements: R2
- Public surface（精确）:
  - 新文件 `backend/app/agents/prompts/product_analysis.md`：产品分析提示词，要求基于用户确认的产品资料生成，输出 Markdown 四节：`## 产品定位` / `## 已确认规格` / `## 可支持卖点` / `## 待确认项`；缺失资料写「待确认」，不编造数字、认证与来源
  - `backend/app/agents/pipeline_agents.py` 新增 `def product_analysis(info: dict, cfg=None) -> str`：`load_prompt("product_analysis")` + `build_info_text(info)` → `call_llm(system, user, cfg=cfg)`（与 market_insight 同构）
  - `market_insight` 签名改为 `def market_insight(info: dict, cfg=None, product: str = "") -> str`：product 非空时 user 在 `build_info_text(info)` 之后追加 `"\n\n===== 产品分析 =====\n" + product`；product 为空串时输出与现状逐字符一致（v1 不受影响）
  - `backend/app/demo/builder.py` `build_demo_result` 返回 dict 新增键 `"product"`：按四节组装的演示文本（基于 info 的 product/category/platform/market/params/selling_points；用户未提供的资料写入「## 待确认项」，认证类一律「待确认」），任意合法 info 下长度 ≥300 字符；demo_notice/tool_trace/demo 其余键不变
- Ownership: T2 独写三个文件；T1、T3、T4 只读
- Failure semantics: call_llm 异常沿用 run_pipeline 既有 per-stage 失败语义（记 failed_stage）
- Status: READY

#### C-API-TASK-VERSION@1: 任务接口返回版本 + stream/导出配套
- Provider / Consumers: api/v1 + exporters（T3 提供）；消费方 tests（T4）
- Requirements: R1, R3, R4
- Public surface（精确）:
  - `tasks_v1.py`：`_task_brief` 返回 dict 新增 `"workflow_version": int(task.get("workflow_version", 1))`；`get_task_v1` 详情 task dict 新增 `"workflow_version"`，`sections` 新增 `"product": str(result.get("product") or "")`（置于最前，v1 任务为 ""）；`retry_task_v1` 起始段白名单改为 `stages_for(int(task.get("workflow_version", 1)))`（替换 RETRY_STAGES 常量判定；from_stage 不在列表 → 400 VALIDATION_ERROR field=from_stage），start 兜底值由硬编码 `"insight"` 改为 `stages_for(版本)[0]`，`check_prerequisites(task, start, workflow_version=版本)`；RETRY_STAGES 常量删除或保留均可，判定不再引用
  - `schemas.py` 新增响应模型（字段名与现有响应键逐字一致 + workflow_version）：
    - `TaskBriefOut(id: str, status: str, stage: str, progress: int, error: str, created: float, info: dict, workflow_version: int)`
    - `TaskCreateOut(task: TaskBriefOut)`；`TaskRetryOut(task: TaskBriefOut, from_stage: str)`
    - `TaskListItemOut(id, status, stage, progress, created, info, error, demo: bool, workflow_version)`；`TaskListOut(tasks: list[TaskListItemOut])`
    - `TaskDetailOut(id, status, stage, progress, error, created, info, opportunity_score: int | None, opportunity_recommendation: str, sections: dict[str, str], needs_review: list[str], compliance_rows: list[dict], demo: bool, demo_notice: str, workflow_version: int)`
    - 路由挂载：POST /api/v1/tasks → `response_model=TaskCreateOut`；GET /api/v1/tasks → `response_model=TaskListOut`；GET /api/v1/tasks/{task_id} → `response_model=TaskDetailOut`；POST retry → `response_model=TaskRetryOut`（旧 /api 路由 tasks.py 不挂模型、不加字段）
  - `stream.py`：`_event_stream` 段序列改用 `stages_for(task.get("workflow_version", 1))`（import from `...domain.pipeline`），无内容段跳过逻辑不变；SECTIONS 常量删除或保留均可
  - `exports.py` 与 `tasks_v1.py` 的 `ALLOWED_SECTIONS` 加入 `"product"`（导出 sections/contents/versions 白名单放开 product）
  - `exporters/markdown.py`、`exporters/docx.py`、`exporters/pdf.py`：selected 含 product 且 `result.get("product")` 非空时，在报告最前渲染节标题「## 产品分析」（md）/ 对应标题段（docx/pdf，不编号），后接 product 正文；内容缺失自动跳过；四段原有编号与顺序不变
- Ownership: T3 独写 tasks_v1.py / schemas.py / stream.py / exports.py / exporters 三文件；T1、T2、T4 只读
- Failure semantics: 沿用既有错误模型（400 VALIDATION_ERROR / 409 MISSING_PREREQUISITE / RETRY_IN_PROGRESS / TASK_BUSY）；response_model 过滤不新增字段（模型键精确覆盖）
- Status: READY

#### C-OPENAPI-SCHEMA@1: openapi 重导出
- Provider / Consumers: T4 执行导出；消费方验收（T6）与 docs
- Requirements: R1
- Public surface: `python scripts/export_openapi.py`（仓库根目录转发脚本，实现在 backend/scripts/）重写 `docs/api/openapi.json`；paths 保持 68 个不变；components/schemas 新增 TaskBriefOut / TaskCreateOut / TaskRetryOut / TaskListItemOut / TaskListOut / TaskDetailOut，且 TaskBriefOut.properties 含 workflow_version
- Ownership: T4 独写 docs/api/openapi.json（生成物）
- Failure semantics: 导出失败即验收失败，不手动改 JSON
- Status: READY

#### C-TEST-ADAPT@1: 种子任务降级 v1 的适配纪律
- Provider / Consumers: tests（T4 自律）；依据 R3、R5
- 规则（精确）: 凡「直接 create_task 后不跑流水线即断言旧四段行为」的既有用例（test_pipeline_retry.py 的 _seed_task 系、test_v1_m8b.py 中 create_task 直建任务再 retry 的用例），在种子创建后追加 `task_manager.update_task(task_id, workflow_version=1)` 显式降级，保持被测的 v1 语义不变；「_create 全流程 done 后再操作」的用例默认 v2 兼容，不改；断言被改动仅限 contract 演进必需（如 stub 签名加 `product: str = ""` 默认参数），行为断言（written 列表、错误码）不放松
- Status: READY

### 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| tasks_v1 (T3) | domain/pipeline (T2) | `stages_for(workflow_version)` / `check_prerequisites(task, start, workflow_version)` | 同进程同步调用，无事务 | 无锁（纯函数） | 只读幂等 |
| tasks_v1 (T3) | repository (T1) | `get_task` / `update_task(status/...)" / `list_tasks` | 沿用仓储现有单写者语义（memory 锁 / SQL session） | 与现状一致，不新增锁 | update 幂等覆盖写 |
| domain/pipeline (T2) | storage/memory 门面 (T1) | `get_task` / `append_result` / `update_task` / `set_section_time` / `set_current_version` / `add_revision` | 每次调用独立落库，与现状一致 | 与现状一致 | 重复 append 以既有版本记录语义为准，不新增去重 |
| stream (T3) | storage/memory 门面 (T1) | 轮询 `get_task` 只读 | 无写事务 | 无锁 | 只读幂等 |
| retry (T3) | 进程内 `_retry_inflight` | `try_begin_retry` / `end_retry` | 进程内锁 `_retry_guard` | 单锁，无嵌套 | 占位-释放成对，与现状一致 |

开放决策（已定案）：
1. workflow_version 写入位置 = repository.create_task 内部固定写 2（唯一创建入口，调用方零改动）。
2. 合规快照继续按四段记录（M8c 导出版本核对契约不漂移）。
3. progress 语义 = 已推进段数（v2 done 时 5，v1 保持 4），前端 StageProgress 按 reportStages 长度自算，不读该值。
4. 第一步不做 product 段改写/重算（WRITABLE_SECTIONS 与 recheck 不动）。