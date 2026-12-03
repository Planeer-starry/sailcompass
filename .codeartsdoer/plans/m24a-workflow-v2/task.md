# M24a 任务清单（分支 feat/m24a-workflow-v2，worktree m24a-wt，基线 be29992）

工程根目录：`E:\dev\SailCompass-6.0\m24a-wt`（pytest 在 backend 下执行：`python -m pytest tests -q`）。
契约定义：design.md §2.2（C-STORAGE-VERSION@1 / C-PIPELINE-STAGES@1 / C-AGENT-PRODUCT@1 / C-API-TASK-VERSION@1 / C-OPENAPI-SCHEMA@1 / C-TEST-ADAPT@1）。

## T1: 存储层任务版本列（workflow_version）

- **Objective**: task 表新增 workflow_version（默认 1，创建写 2），双仓储全链路返回该字段，product 进入 SECTION_FIELDS。
- **Requirements**: R1, R3
- **Write set**: backend/app/storage/models.py; backend/app/storage/db.py; backend/app/storage/repository.py
- **Provides**: C-STORAGE-VERSION@1 (design.md §2.2)
- **Consumes**: -
- **Blocked by**: none
- **Deliverable**: models.py 的 Task.workflow_version 列、db.py init_db 的幂等补列分支（M24a 注释）、repository.py 中 SECTION_FIELDS 含 product、MemoryRepository._new_task 写 workflow_version=2、SqlRepository.create_task 写 workflow_version=2、双仓储 get_task/list_tasks 返回 workflow_version、双仓储 update_task 支持 workflow_version 键。

## T2: v2 五段流水线与 product 段

- **Objective**: pipeline 按任务版本选择阶段列表与前置表，新增 product 段（agent + 提示词 + 演示内容），insight 输入含 product 正文。
- **Requirements**: R2, R3
- **Write set**: backend/app/domain/pipeline.py; backend/app/agents/pipeline_agents.py; backend/app/agents/prompts/product_analysis.md; backend/app/demo/builder.py
- **Provides**: C-PIPELINE-STAGES@1, C-AGENT-PRODUCT@1 (design.md §2.2)
- **Consumes**: C-STORAGE-VERSION@1（pipeline 经 task_manager.get_task 读取 workflow_version）
- **Blocked by**: none（契约已冻结，C-STORAGE-VERSION@1 定义了 get_task 返回键形状，无需等待 T1 完成）
- **Deliverable**: pipeline.py 的 PIPELINE_STAGES_V2 / STAGE_PREREQUISITES_V2 / stages_for / 版本化 check_prerequisites / 版本化 run_demo_pipeline（v2 五段 steps、progress=len(steps)）/ 版本化 run_pipeline（v2 product 分支 + insight 传 product 正文、progress=len(stages)）；pipeline_agents.py 的 product_analysis 函数与 market_insight 的 product 参数（默认空串）；prompts/product_analysis.md；builder.py 的 product 演示文本（四节、≥300 字符、缺失标待确认）。

## T3: API 层任务版本返回 + stream/导出配套

- **Objective**: 任务四接口返回 workflow_version 并挂响应模型，retry 按版本校验，stream 段序列版本化，导出白名单与三格式渲染放开 product。
- **Requirements**: R1, R3, R4
- **Write set**: backend/app/api/v1/tasks_v1.py; backend/app/api/v1/schemas.py; backend/app/api/v1/stream.py; backend/app/api/v1/exports.py; backend/app/exporters/markdown.py; backend/app/exporters/docx.py; backend/app/exporters/pdf.py
- **Provides**: C-API-TASK-VERSION@1 (design.md §2.2)
- **Consumes**: C-PIPELINE-STAGES@1（stages_for / check_prerequisites 版本参数）, C-STORAGE-VERSION@1（get_task 返回 workflow_version）
- **Blocked by**: none（契约已冻结）
- **Deliverable**: tasks_v1.py 的 _task_brief/get_task_v1/retry_task_v1 版本化改动与 response_model 挂载；schemas.py 六个响应模型（TaskBriefOut/TaskCreateOut/TaskRetryOut/TaskListItemOut/TaskListOut/TaskDetailOut）；stream.py 段序列按 stages_for；exports.py 与 tasks_v1.py 的 ALLOWED_SECTIONS 含 product；markdown/docx/pdf 三导出器最前渲染「产品分析」节（内容缺失自动跳过）。

## T4: 新增用例、既有测试适配与 openapi 重导出

- **Objective**: 新增 ≥15 个 M24a 用例覆盖 R1–R3 验收点，按 C-TEST-ADAPT@1 纪律适配种子任务降级 v1 的既有用例，重导出 openapi。
- **Requirements**: R1, R2, R3, R5
- **Write set**: backend/tests/（新增 backend/tests/api/test_v1_m24a_workflow_v2.py、backend/tests/unit/test_m24a_pipeline.py；按需适配 backend/tests/unit/test_pipeline_retry.py、backend/tests/api/test_v1_m8b.py 及其他因新任务默认 v2 而语义漂移的种子用例）; docs/api/openapi.json
- **Provides**: -
- **Consumes**: C-STORAGE-VERSION@1, C-PIPELINE-STAGES@1, C-AGENT-PRODUCT@1, C-API-TASK-VERSION@1, C-TEST-ADAPT@1, C-OPENAPI-SCHEMA@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3（evidence: 用例断言的是实现落地后的运行行为——创建响应含 workflow_version=2、demo 五段内容、v2 retry 前置校验等，只有实现文件合入后这些行为才存在；契约冻结不消除对实现本身的执行依赖）
- **Deliverable**: 新测试文件（≥15 用例：创建/列表/详情/重试返回 workflow_version、v2 五段顺序与内容、product 段 ≥300 字符、v1 降级任务行为不变且 from_stage=product 400、v2 断点重试校验、check_prerequisites/前置表单测、market_insight product 注入单测、builder product 内容单测、幂等补列测试）；被适配用例在 v1 语义下恢复通过；docs/api/openapi.json 含六个新 task 响应 schema 且 paths 保持 68。

## T5: 验收准备（脚本与环境）

- **Objective**: 从 design.md 与任务验收点出发，准备可执行的验收脚本与可行性结论（不判定结果）。
- **Requirements**: R5
- **Write set**: .codeartsdoer/plans/m24a-workflow-v2/verify/
- **Provides**: 验收脚本集（verify/ 目录）
- **Consumes**: design.md §1（验收标准）、C-OPENAPI-SCHEMA@1
- **Blocked by**: none
- **Deliverable**: verify/ 下的验收执行脚本（全量 pytest 命令、演示模式 v2 全流程脚本、旧任务降级构造脚本、断点重试脚本、openapi 检查）与环境可行性说明，供 T6 直接执行。

## T6: 验收执行与交付日志

- **Objective**: 真实执行全部验收项，产出 M24a 交付日志，停等人工确认。
- **Requirements**: R5
- **Write set**: docs/codearts-log/M24a-v2-2026-12-03.md
- **Provides**: -
- **Consumes**: T5 的 verify/ 脚本集；design.md §1 验收标准
- **Blocked by**: T1, T2, T3, T4, T5（evidence: 验收执行要求全部实现与测试就绪后才能得出整体结论；脚本由 T5 产出）
- **Deliverable**: docs/codearts-log/M24a-v2-2026-12-03.md 记录：全量 pytest 结果（须 0 failed）；演示模式新建任务 → workflow_version=2 → 五段有内容 → product ≥300 字符；构造旧任务 workflow_version=1 → 四段旧流程正常读；v2 任务从 listing 断点重试 → product/insight 保留；openapi schema 变化；改动清单与局限说明（如 ruff 未执行、product 改写未放开）。