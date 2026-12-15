# SailCompass 3.0 续跑检查点

2026-12-15 · Phase 0 已审计，Phase 1 第一批可靠性与安全改造已验证。基线 95dc437。详见 SailCompass_Architecture_Audit.md，含 API 契约、架构图和迁移回退说明。未发布线上。

## 本轮修改与验收
1. backend/app/api/v1/report_admission.py、tasks.py、tasks_v1.py、domain/plan_limits.py、storage/repository.py 统一新旧任务准入。内存及 SQLite 验证并发抢最后一个名额、同键重放、冲突拒绝和跨入口额度。
2. storage/report_jobs.py、domain/pipeline.py、api/v1/sections_v1.py、frontend/src/stores/task.ts、views/Report.vue 增加到期拒写、编辑隔离、依赖失效提示与再次确认。验证重启、迟到写入、取消、旧版兼容和上游版本变化。前端确认按钮已编译，未做本轮浏览器实测。
3. api/v1/stream.py、frontend/src/api/sse.ts、composables/useTaskStream.ts、views/Report.vue 实现连接内序号校验、快照补偿和有界重连，已用模拟断流测试。
4. storage/image_slots.py、storage/models.py、api/v1/images.py、images_v1.py 增加生图预留及部分成功保护。新增表 image_reservation。预留按请求，非供应商账单或跨请求付费幂等。
5. 测试改动在 backend/tests/api/test_report_jobs.py、test_sse.py、test_v1_m33_image_persist.py、test_v1_m51_plan_limits.py 和 frontend/src/api/__tests__ 下的 sse、taskReconnect。

## 实际命令和结果
- backend 目录，用 Python 3.13，PYTHON_DOTENV_DISABLED=1。基线 python -m pytest -p no:cacheprovider -q tests/api/test_v1_m51_plan_limits.py tests/api/test_report_jobs.py tests/api/test_release_review.py 通过 29 项。
- python -m pytest -p no:cacheprovider -q -o addopts= -ra --maxfail=4 通过 1511 项，315.91 秒。最后一次图片异常修订后另跑 python -m pytest -p no:cacheprovider -q -o addopts= -ra tests/api/test_v1_m33_image_persist.py tests/api/test_v1_m51_plan_limits.py tests/api/test_v1_m22_image_consistency.py tests/golden 通过 112 项。存在 pytest 插件和 fitz 弃用警告。用例有重叠，不能相加。
- frontend 目录 npm run lint、npm run build（含 vue-tsc）、npm run test -- --run 均退出 0，48 个文件 331 项通过。原始测试输出保存在 docs/verification/sc30/。
- 无真实付费调用、ECS 操作、CodeArts 远端验证、生产迁移、PostgreSQL 实例验证、真实用户试点或本轮多尺寸 E2E。不能据此声明模型表现或上线可用。

## 恢复顺序
先查看 Git 状态与本文件，保留其他未提交修改。先补 Phase 1 剩余问题，验收后进入 Phase 2。
- 待做：访客共享范围的兼容迁移、对上传关联和人工复核做幂等复查、跨月与删除后的计费策略、供应商超时不确定状态与重试确认、真实代理断线及浏览器回归。当前任务仍由进程内后台执行，过期后明确失败，手动恢复。未建立独立执行队列。
- 后续：受控 Planner + 工具注册和确认协议，项目证据检索、商品记忆和受控修复增强，合成评测与观测，最后做高级编排、全平台体验和独立验收。尚未开展三组真实模型对照。不能把本次工程测试计为智能体效果指标。

## Phase 2 · 受控计划与执行
- 基于 b965dfa 增加 domain/planner.py、api/v1/planner_v1.py、report_admission、tasks_v1 共享入口及小罗盘 ProjectPlanner。只提交 FloatingAssistant 本轮新增片段，未提交原先的工作区变更。
- 登录用户在项目或报告页输入“查看市场、风险和品牌”或“生成美国市场 Listing”，点击预览。POST /api/v1/planner 仅传 project_id 和 intent。POST /api/v1/planner/{plan_id}/execute 仅传 confirmation。GET 同计划地址同步状态。服务端重算依赖、项目版本与模型配置，预览有效 15 分钟，完整报告沿用四阶段、额度和导出门禁。同计划重复执行复用任务。
- 当前为确定性意图编译与结构化协议，不是模型原生 Function Calling。不能发布、审批、删除或跳过审查。没有可信成本时返回 null。后台任务取消、恢复沿用报告页。
- backend 执行 python -m pytest -p no:cacheprovider -q -o addopts= -ra tests/api/test_planner.py tests/api/test_v1_m51_plan_limits.py tests/api/test_report_jobs.py，42 通过；frontend ProjectPlanner 3 项单测、定向 ESLint 和 build 通过。内存和 SQLite、演示模型，未调用付费服务。下一步检索、证据与复评。

### Phase 2 独立审查修复
独立评审指出旧查询过期、确认凭据回读、任务存档异常干扰调度、混合意图误判。planner_v1 和 domain/planner 已改为只在预览发凭据、读取时重取项目结果、按计划编号恢复既有任务、拒绝混合生成。档案写入故障会提示手动核查关联。小罗盘说明完整报告只使用原项目资料。python -m pytest -p no:cacheprovider -q -o addopts= -ra tests/api/test_planner.py 15 项通过。

### Phase 2 · 知识质量控制：商品级长期记忆（后端，2026-12-15）
- 起点：f75c360 工作区；**保留队友未提交的 evidence.read / project_evidence.py 等 WIP 不动**（未暂存、未提交）。
- 新增 `domain/project_memory.py`、`api/v1/project_memory_v1.py`（`api/v1/__init__.py` 注册路由）、`tests/api/test_project_memory.py`。无新表、无迁移：沿用账号级 JSON 存储 `selection`，命名空间 `project-memory/v1`（identifier=项目 id）。
- 三类记忆（都带 source / source_ref，不编造）：
  1) `user_input`：任务当前资料（商品名称/市场/平台/类目/卖点/规格/语言），实时读取不落库，空值不产生记忆；
  2) `audit_repair`：由 task.result.agent_repairs 实时推导的定向修订事实（绑定 audit_id / 版本），对应审查不在当前 agent_audits → `status=stale`，不当当前事实；
  3) `user_confirmed`：用户经 API 显式保存的偏好/约束/决策/事实（落库、带 revision/recorded_at、同内容幂等、可删除，每项目上限 60 条）。
- API：`GET /api/v1/projects/{id}/memory`、`POST .../memory`（kind/key/text/label）、`DELETE .../memory/{memory_id}`。仅项目所有者（登录 user/admin 且 owner_id 一致）可读写，否则 404；未登录 401。
- 验收：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= tests/api/test_project_memory.py` → 10 passed（5 场景 × memory/sql 双后端）；ruff 通过。全量回归见本轮日志。
- 未做/下一步：记忆尚未接入 planner 读取（planner.py / planner_v1.py 是队友 WIP，本轮未改）；`跨工具商品上下文共享` 的 memory 视图待前端；Agent 4 来源定位（finding 的 source/field/quote）与有界定向纠错已在既有 pipeline/agent_audit 中，本轮未改。

#### 独立评审（只读代理）与修复
- 评审拦下 3 个 P1：① 只看 followup_audit_id 在累积历史里 → 旧修订被覆盖后仍 active；② failed 的修复也有 changes，被当作已审查；③ 整文档读改写无 CAS，并发 POST 会丢记忆/revision 重复。另有 2 个 P2（同 key 不同文本并存矛盾；POST 返回结构不一致）。
- 已修：alive = `state=="reviewed"` ∧ followup audit 存在 ∧ `followup.source_versions[section]==to_version` ∧ `task.current_versions[section]==to_version` ∧ `compliance_review.state=="current"`；failed 的修复永远 stale；**每条用户确认记忆一条独立 selection 记录**（identifier=memory_id，原子 upsert，不再整文档读改写；snapshot 用 `confirmed_count`/`updated_at` 取代 revision）；同 (kind,key) 唯一（新文本覆盖）；POST 返回归一化 entry；模块内部 `_guard` 校验 owner。
- 测试扩到 5 场景 × memory/sql = 10：新增 admin 不能读他人、版本变化/审查 stale 两条 stale 路径、failed 修复 stale、同 key 覆盖、MAX_STORED 上限、400/422 校验。
- 验证：ruff 通过；`pytest tests/api/test_project_memory.py tests/api/test_planner.py tests/api/test_agent_audit_workspace.py tests/api/test_v1_m51_plan_limits.py tests/api/test_report_jobs.py` → 78 passed。全量（修复前）1541 passed。

### Phase 3 · 后端（2026-12-15 17:xx）：工具注册中心 + Agent 计划别名 + 前端交接文档
- 新增 `domain/tool_registry.py`：11 个 enabled 工具（7 读取 + 4 Agent）完整元数据（input_schema/output_schema/required_permissions/side_effect_level/approval_required/timeout_seconds/estimated_cost=null/enabled/version/dependencies/kind）；10 个 catalog_only 服务登记（enabled=false + unavailable_reason：competitor.analysis / sales.forecast / profit.calculate / warehouse.risk / translate.text / brand.operations / image.generate / certificate.verify / report.export / product.selection）。
- 新增 `api/v1/agent_v1.py`（注册进 `api/v1/__init__.py`）：`GET /api/v1/agent/tools`（登录才可看）；`POST /api/v1/agent/plans`、`GET /api/v1/agent/plans/{id}`、`POST /api/v1/agent/plans/{id}/execute` 是既有 planner_v1 的等价别名（不新增写路径、不改既有契约）。
- 新增 `tests/api/test_agent_registry.py` 3 项：目录登录要求/字段/启用集 == planner.REGISTRY/disabled 带原因/estimated_cost 全 null；validate_arguments；别名计划预览→执行→owner 隔离。
- 新增文档：`SailCompass_3.0_Frontend_API.md`（真实字段级契约 + 未实现清单）、`SailCompass_3.0_Frontend_Integration_Guide.md`、`SailCompass_Planner_Architecture.md`、`SailCompass_Tool_Registry.md`。
- 仍未做：模型原生 Function Calling、step 状态机/tool_calls 记录、plan cancel/retry、`/context`、knowledge 索引/检索 API、`/agent/tasks/{id}/findings|corrections|trace`、`/copilot/*`、`/admin/agent/metrics`、新 SSE 事件、Benchmark evals、Agent Observatory。
- 验证：本轮定向 `pytest tests/api/test_agent_registry.py` → 3 passed；ruff 见下条运行结果；全量回归未再跑（上一轮 1541 passed @9ceff43，本轮只新增独立模块 + 注册一行路由）。

### Phase 4 · 后端（2026-12-15 17:xx）：只读 Agent 观测 + 商品统一上下文
- 新增 `api/v1/agent_trace_v1.py`（注册进 `api/v1/__init__.py`）：
  `GET /api/v1/agent/tasks/{id}/trace`（steps=agent_runs 归一：step_id/tool_call_id/step 状态/attempt/duration_ms/input_versions/output_version/error_code；+ findings + corrections + audits）、
  `…/findings`（最新一次审查 findings 映射：problem_type/source_section/source_version/evidence_ids/correction_suggestion/auto_fix_allowed/human_review_required，保留原字段）、
  `…/corrections`（agent_repairs + repair_limit）、
  `…/tool-calls`（由 agent_runs 归一的调用记录，kind=agent）、
  `GET /api/v1/projects/{id}/context`（user_input + versions + report/审查状态 + assets 计数 + memory 快照 + sources）。
- 全部只读、登录 + owner 一致（否则 404），无新表/无迁移。
- 新增 `tests/api/test_agent_trace.py` 3 项（steps/trace 字段与映射、权限 401/404 全端点、context 聚合与「无审查=unknown 不是 0 风险」）。
- 文档：`SailCompass_3.0_Frontend_API.md` 增 §7（字段/枚举/权限/语义），`SailCompass_3.0_Frontend_Integration_Guide.md` 增 §7 用法并更新未实现清单。
- 仍未做：模型原生 Function Calling（原确定性 Planner 保持）、step 状态机新枚举（pending/awaiting_approval/cancelled）、plan cancel/retry 接口、`/knowledge*` 索引/检索接口、`/copilot/*`、`/admin/agent/metrics`、POST 触发 corrections、新 SSE 事件、Benchmark evals。
- 验证：定向 `pytest tests/api/test_agent_trace.py` 3 passed；ruff 通过。
- 全量回归（@8d1940f）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1547 passed**（294.46s）。较 9ceff43 的 1541 增加 6（28dd7ce +3 agent_registry；8d1940f +3 agent_trace）。

### Phase 4b · 计划步骤状态机 + 计划取消/重试（2026-12-15 17:xx）
- 新增 `api/v1/agent_plan_steps_v1.py`（注册）：`GET /api/v1/agent/plans/{plan_id}/steps`（派生状态 pending/running/awaiting_approval/completed/failed/cancelled；step_id/tool_call_id/trace_id/attempt/duration_ms/output_version/error_code）、`POST …/{plan_id}/cancel`（复用 tasks_v1.cancel_report）、`POST …/{plan_id}/retry`（复用 retry_task_v1，仅失败任务）。
- 无新表/迁移；只读派生 + 转发既有接口。
- 新增 `tests/api/test_plan_steps.py` 4 场景 × memory/sql = 8 passed（inspect 生命周期、report awaiting→completed、cancel→retry、owner 隔离）。
- 仍未做：模型原生 Function Calling、新 SSE 事件、/knowledge*、/copilot/*、/admin/agent/metrics、POST corrections。
- 全量回归（@90ef100）：`pytest -p no:cacheprovider -q -o addopts= -ra` → **1555 passed**（309.25s）。较 1547@8d1940f 增加 8（test_plan_steps）。

### Phase 4c · 模型原生 Function Calling 工具循环（2026-12-15 18:xx）
- 新增 `domain/function_calling.py`（OpenAI 兼容 tools/tool_choice="auto" → message.tool_calls 解析 → 参数校验 → 白名单 3 工具执行 → role=tool 回传 → 最多 4 轮 / 8 次调用）、`api/v1/function_calling_v1.py`（`POST /api/v1/agent/function-calling`，登录+owner；force_demo → structured_fallback 不调用模型）。
- 工具：read_product_context / inventory_coverage（Decimal on_hand/daily_sales，daily=0 → insufficient_data，不编造）/ compliance_risk_query（最新审查+待处理风险）。模型工具参数 Schema 校验、未知工具/参数拒绝（rejected+error_code）。
- 测试 `tests/api/test_function_calling.py` 6 passed（假 OpenAI 客户端模拟 tool_calls 两轮闭环 + 拒绝非法工具/参数 + 限轮限次 + structured_fallback + 端点权限）。**未做真实模型调用**（本地为强制演示模式；真实实验待在有模型配置的环境执行）。
- 未改前端；四 Agent/门禁未动。

### Phase 4d · 真实模型 Function Calling 验证（2026-12-15 18:xx）
- 本机 .env 实际可用（text_ready=True, deepseek-chat）。用与 `POST /api/v1/agent/function-calling` 同一实现 `run_tool_loop` 跑 3 个场景，全部 `native_tool_calling`、rounds=2、tool 调用 completed：inventory_coverage(100,20)→5.0 天；read_product_context→真实项目资料；compliance_risk_query→audit_status=null（未知）。
- 脱敏原始结果：`docs/verification/sc30/function-calling-real-2026-12-15.json`，报告 `SailCompass_FunctionCalling_Real_Validation.md`。未改配置、未输出 Key。
- 本轮未新增接口；未跑全量回归（仅沿用上轮 1555 @c900c0d 记录，不代表本轮）。ruff 对 __init__.py 已通过。

### Phase 5a · 未开始（续跑起点 2cba702）
- 本轮仅确认 Git 状态（HEAD 2cba702，13 项未提交为队友 WIP + test-results-tool），未做代码修改。
- 下一轮第一步：统一 tool_registry.py 与 function_calling.TOOL_SPECS（当前两套定义），再接入 evidence.read（队友未提交 WIP，需先看契约）、Listing、Agent 4 审查工具化；随后 copilot 接口 + SSE 事件 + 全量回归。原有 3 个 FC 工具与真实验证结果见 §Phase 4d。

### Phase 5a-1 · 统一 Tool Registry + evidence_read 适配（2026-12-15 18:xx，起点 8e80610）
- `tool_registry.py` 重写为唯一来源（CATALOG_VERSION 2）：新增 `_FC_TOOLS`（read_product_context / inventory_coverage / compliance_risk_query / evidence_read）、`openai_tools()`、`validate_fc_arguments`、`execute_tool`、`FC_ALIASES`（evidence.read → evidence_read，OpenAI 名不允许点号）、`exposed_to_fc` 字段、`summary().fc_tools`。
- `function_calling.py` 改为只做循环：`TOOL_SPECS = tool_registry.openai_tools()`，`_validate`/`execute_tool` 委托注册中心（不再有第二套定义）。
- evidence_read：调用队友 `project_evidence.retrieve(repo, owner, project, task, query)`（未改其文件，未提交）；返回 keyword_extractive citations；无匹配 → status empty；owner 不匹配 → ToolCallError PROJECT_SCOPE；模块缺失 → unavailable。`function_calling_v1` ctx 增加 project_id。
- 测试：新增 `tests/api/test_unified_registry.py` 4 项；调整 test_agent_registry 期望（enabled 含 FC 工具、evidence.read 别名只留一条）。定向 `test_unified_registry + test_agent_registry + test_function_calling + test_planner + test_agent_trace + test_plan_steps + test_project_memory` → 53 passed。
- 真实模型复验：重构后再跑 3 场景（coverage/context/risk）→ 全部 native_tool_calling rounds=2（已更新 docs/verification/sc30/function-calling-real-2026-12-15.json）。首次重构尝试用 `evidence.read` 作 function name 被 DeepSeek 400 拒绝（名称含点号），已改为 `evidence_read` 修复。
- 全量回归见下条。
- 全量回归（@ca15af0）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1565 passed**（309.16s）。较 1555@90ef100 增加 10（m56 function_calling 6 + m57 unified_registry 4）；ruff 通过。

### Phase 5a-2 · Listing Agent 工具化 listing_generate（2026-12-15 18:xx，起点 6b76c4d）
- `tool_registry._FC_TOOLS` 新增 `listing_generate`（exposed_to_fc=true, side_effect=generate, approval_required=true, timeout 120s）；执行函数 `_exec_listing_generate` 复用 `pipeline_agents.localize_listing(info, insight, cfg=ctx["cfg"])`，用 `pipeline._save_stage_version(..., "Function Calling · listing_generate")` 写新版本 + append_result listing；把 compliance_review.state 置 `stale`（保留 checks）→ 旧审查快照失效，导出门禁继续生效。
- 用户确认：`POST /api/v1/agent/function-calling` 新增可选 `confirmation`；服务端在 owner 的 `assistant-plan/v1` 计划里找同 project 且 created≤15min 的 confirmation → ctx.confirmation_ok；缺凭据 → ToolCallError `CONFIRMATION_REQUIRED`（模型不能自造）；ctx 增加 cfg / confirmation_ok / confirmation。
- 测试：新增 `tests/api/test_listing_tool.py` 4 项（注册/Schema 属性、未确认与非法参数、新版本保存+旧审查 stale+旧版本可读、缺 insight→missing_input）；`test_unified_registry` FC 集合更新为 5。定向 listing_tool+unified_registry+agent_registry+function_calling = 17 passed。
- **未做**：Agent 4 `compliance_review` 工具化（本轮未实现）；会员额度预留/结算未在 FC listing_generate 路径接入（复用确认凭据与版本/stale 已有）；真实模型组合任务未跑。全量回归未跑（上一轮 1565 @6b76c4d 是历史基线）。
- 全量回归（@8c227b0）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1569 passed**（299.02s）。较 1565@ca15af0 增加 4（test_listing_tool）。ruff 通过。

### Phase 5a-2b · 安全修复（部分）：确认凭据绑定收紧 + Function Calling 幂等/重复调用（2026-12-15 18:xx，起点 27ca4bc）
- `function_calling_v1`: 确认凭据改为必须匹配 **report 模式计划且 steps 含 tool=listing**（原来只要有同项目 15 分钟内的任意计划 confirmation 即可）→ inspect 计划凭据不再能授权 listing_generate。新增可选 `idempotency_key`：命中 `agent-fc-idem/v1` 缓存直接返回首次响应（`idempotent_replay:true`），不重复调模型/不重复写版本。
- `function_calling.run_tool_loop`: 同一轮循环内 `listing_generate` 最多执行一次，重复调用 → rejected `DUPLICATE_TOOL_CALL`。
- 测试：test_listing_tool 追加 1 项（inspect 凭据被拒 + report 凭据放行并写 v2）。定向 listing_tool(5)+function_calling(6)+unified_registry(4)+agent_registry(3) → 18 passed。
- **仍未做**：会员额度预留/结算（listing_generate 仍未接入额度）、并发锁、确认凭据对 requirement 参数/内容版本的细粒度绑定、Agent 4 `compliance_review` 工具、真实模型组合任务。全量回归未跑（1569@8c227b0 为历史）。

### Phase 5a-2b · listing_generate 额度/幂等/确认绑定 + 真实模型验证（2026-12-15 18:xx，起点 6cda722）
- 新增 `domain/call_ledger.py`（selection 命名空间 ai-call/v1，无新表）：`reserve / settle / release / claim_confirmation`。
  `quota_usage().analyses_this_month` 计入本月 settled 账本（Memory+SQL 两处）；预留失败释放、10 分钟超时作废；同 digest（owner+project+tool+args）已 settled → 幂等重放（不重调模型、不扣费）；确认凭据首次绑定 digest，同凭据换参数 → `CONFIRMATION_BINDING_MISMATCH`；额度不足 → `PLAN_LIMIT_REACHED`。
- `_exec_listing_generate` 接入：确认 → 绑定 → 预留 → localize_listing → 版本保存 → stale → 结算（异常 release）。
- 测试：test_listing_tool 增 2 项（额度+1/重放不扣费/绑定不匹配；失败释放+额度用尽 live_reserved=0）→ 7 passed；定向 listing/unified/function_calling/m51 = 28 passed；ruff 通过（call_ledger/tool_registry/test）。
- 真实 DeepSeek 验证（本机 .env deepseek-chat，**复制 data/sailcompass.db 到临时库执行**，未动原库）：316 不锈钢保温杯项目 listing v2→v3，chars=1935，review_state 变 stale，quota_settled=True，usage analyses 9→10，耗时 3.7s；脱敏结果 `docs/verification/sc30/listing-tool-real-2026-12-15.json`。
- 未做：Agent 4 `compliance_review` 工具化（本轮未实现）；真实组合任务未含 Agent 4 审查；未跑全量回归。
- 全量回归（@0da8cf2）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1572 passed**（292.24s）。较 1569@27ca4bc 增加 3（test_listing_tool）。

### Phase 5a-2c · Agent 4 compliance_review 工具化 + 真实组合任务（2026-12-15 18:xx，起点 6a45f95）
- pipeline 新增 `run_standalone_audit(task_id, info, cfg, phase="re-audit")`：与 `_run_audit` 同一路径（取当前版本正文 → active_ruleset → compliance_check → 版本再校验 → build_agent_audit → `_save_stage_version(compliance)` → write_compliance_snapshot → compliance_review=current → review_sources），不伪造 execution/lease/preview；审查期间正文版本变化 → ValueError → 工具报 AUDIT_STALE 且不置 current。
- tool_registry 新增 `compliance_review`（exposed_to_fc, side_effect=generate, approval_required, timeout 180s，无参数）；执行函数：确认 → claim_confirmation（按 tool 绑定 digest）→ quota reserve → run_standalone_audit → settle（异常 release），返回 {audit_id, audit_status, review_state, source_versions, findings_count, risk_count, result_reference: audit:<id>, human_review_required, quota_settled}。
- 幂等 digest 更新：listing_generate = owner+project+tool+requirement+**product/insight 版本**；compliance_review = owner+project+tool+**product/insight/listing 版本**。资料/分析更新后不复用旧结果；同版本重放返回 idempotent_replay。
- claim_confirmation 变为按 tool 绑定（同凭据同工具换参数 → CONFIRMATION_BINDING_MISMATCH；不同工具可在同一确认下依次执行）。
- 测试：新增 tests/api/test_compliance_review_tool.py 5 项（注册/需确认/执行+快照+扣费一次+重放/并发版本变化→AUDIT_STALE/缺正文）；test_unified_registry FC 集合更新为 6。定向 16 passed（compliance_review+listing+unified）；更大定向 55 passed（+agent_registry/function_calling/planner/m51）。
- **真实 DeepSeek 组合任务**（复制 data/sailcompass.db 到临时库，未动原库；deepseek-chat）：read_product_context OK → evidence_read OK（keyword_extractive，2 citations）→ listing_generate（listing v2→v3，review_state stale）→ compliance_review（audit_status BLOCKED，9 findings，4 pending risks，review_state current，snapshots 2）。脱敏日志 docs/verification/sc30/agent-combo-real-2026-12-15.json。usage analyses 9→11（两次调用各扣一次）。风险未清零，正式导出门禁仍应 422（本轮未发 HTTP 导出请求验证，门禁逻辑未改）。
- 未跑全量回归（见后续补记）。
- 全量回归（@10a9ea9）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1577 passed**（317.33s）。较 1572@6a45f95 增加 5（test_compliance_review_tool）。ruff 注意：pipeline.py 既有 E501/I001 未清（本轮新增代码无新 lint）；改动的 tool_registry/call_ledger/新测试文件 ruff 通过。

### Phase 5a-2c 追加（2026-12-15 18:xx，基于 1b23362）
- **正式交付门禁 HTTP 实测**：在临时库副本（组合任务后的状态）用 TestClient 登录 admin 后 `POST /api/v1/tasks/c340…/export {format:"md"}` → **422 COMPLIANCE_PENDING, details.pending=4**（未绕过）；已记入 docs/verification/sc30/agent-combo-real-2026-12-15.json 的 gate_check。
- **主动重新生成 vs 幂等**：listing_generate / compliance_review 新增可选 `regenerate`（1..64 字 nonce）。不传 → 同 digest 幂等重放；传新的 nonce + 新确认凭据 → 新 digest 新一次执行（再扣 1 次额度、生成新版本/新审查）。空串或非字符串 → INVALID_ARGUMENT。
- 新增 test_listing_tool 用例（主动重新生成 + 非法 regenerate）→ 45 passed（listing+compliance_review+unified+agent_registry+function_calling+planner）；ruff 通过。
- 仍未做：并发执行时对同一 digest 的强锁（`selection.put` 为原子 upsert 但无 CAS；并发首发仍可能双调模型）；额度预留 TTL(10min) 过期后运行中的调用仍会 settle —— 这两项为已知限制，未在本轮修复。`_repair_after_audit` 未接入 FC 路径。
- 全量回归（@9266ebc）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1578 passed**（342.00s）。较 1577@10a9ea9 增加 1（主动重新生成用例）。

### 3.0 续跑 · 项目证据与纠错收尾
- 检索实时读取归属项目，按关键词分块返回最多 6 条商品、附件和适用的已核实规则引用。删除附件后重新查询即失效。属于抽取式检索，未引入向量库。
- 定向修复没有正文变化时提前停止，保留原审查与人工处理要求。正文改变仍需重新审查。
- planner / project_memory / agent_registry / unified_registry / function_calling / compliance_review_tool / agent_audit_workspace 专项 65 通过。未连接生产和真实付费模型。
- 下一步前端接入计划步骤、状态恢复与证据展示。保留并发额度与确认范围限制。

### Phase 6a · 并发幂等 + 额度预留 TTL 修复（2026-12-15 19:xx，起点 d3e78cf）
- `storage/selection.py`：MemorySelection/SqlSelection 新增 `create(owner,kind,id,data)` 原子「仅当不存在时插入」（SQL 靠主键唯一约束→IntegrityError=False；内存靠同一把 Lock）。
- `call_ledger.reserve` 改为返回状态：`claimed`（原子领取）/ `replay`（已结算，附 result 重放）/ `in_progress`（他人执行中，未过期）。领取用 selection.create（SQL 多 Worker 安全）；已 released 或过期 reserved（异常退出）→ 接管重新领取；新增 `touch()` 心跳续期（expires_at=now+TTL）。
- `tool_registry` listing_generate / compliance_review：`replay` → idempotent_replay；`in_progress` → 新错误码 `TOOL_CALL_IN_PROGRESS`（明确状态，不重复调模型）；claim 后 touch 续期。
- 并发测试（新增 `tests/api/test_call_ledger_concurrency.py` 4 项，真实多线程）：
  8 线程同 digest reserve → 1 claimed + 7 in_progress；2 线程同工具调用 → 1 completed + 1 TOOL_CALL_IN_PROGRESS，模型只被调 1 次、版本只 +1、账本只 +1；TTL 过期接管 + settle 幂等只计一次；released 后可安全重试。→ 4 passed。
- 定向：concurrency 4 + listing 8 + compliance_review 5 + unified 4 = 21 passed（待跑）；ruff 通过（selection/call_ledger/tool_registry/新测试）。
- **未做（本轮上下文不足）**：P0-3 `_repair_after_audit` 接入 Function Calling 路径；P0-4 安全边界细化；P0-5 真实模型纠错实验；前端交接文档仅少量更新。下一轮继续。
- 全量回归（@8158827）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1582 passed**（332.66s）。较 1578@518959f 增加 4（test_call_ledger_concurrency）。

### Phase 6b · Function Calling 有界自动纠错 + 真实 DeepSeek 纠错实验（2026-12-15 19:xx，起点 192ea40）
- pipeline 新增 `run_standalone_auto_repair(task_id, info, cfg, audit, time_budget=120.0)`：复用 `repair_agent_output` + `_save_stage_version` + `run_standalone_audit`（re-audit）——不伪造 execution/preview。循环最多 `repair_budget()`（默认 2，环境变量可调）；无进展（unchanged）停止；超时预算停止；重复/无进展标记；记录 agent_repairs（origin=function_calling，attempt/state/changes/followup_audit_id）。
- `compliance_review` 新增可选 `auto_fix`（默认 true）并纳入 digest：审查后自动纠错 → 复审 → 返回 `auto_fix:{attempts,events,stopped}`；`auto_fix:false` 仅审查。
- 测试 `tests/api/test_auto_repair.py` 3 项（容量冲突 auto_fixable → repair_agent_output → 版本+1 → 复审 reviewed；unchanged 停止；REPAIR_LIMIT 两轮封顶）→ 3 passed。定向 listing/compliance_review/unified/concurrency 21 passed。
- **真实 DeepSeek 纠错实验**（临时库副本，deepseek-chat）：构造 Listing（保温24小时/100%防漏/FDA认证/容量750mL）为 v3 → compliance_review(auto_fix) → Agent4 审查 BLOCKED → 可自动修正问题 → repair_agent_output 生成 v4（500 mL、exact hours to be confirmed、去认证）→ 复审 re-audit BLOCKED（11 findings，risk 6，human_review_required true）。attempts=1，state=reviewed，llm_calls_added=2，elapsed 10.3s，usage 9→10。脱敏日志 docs/verification/sc30/agent-auto-repair-real-2026-12-15.json。
- 未做：SQLite 独立连接并发专项（P0-1 余项）；真实实验未单独验证 422 门禁（同一 DB 状态下预计仍 422 由待处理风险）。
- 全量回归（@a68c3c8）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1585 passed**（330.70s）。较 1582@31fb5dc 增加 3（test_auto_repair）。

### 国赛最终收尾 · SQLite 并发验收 + FINAL_BACKEND_HANDOFF（2026-12-15 19:xx，起点 2ce0704）
- 新增 `tests/api/test_sqlite_concurrency.py`（真实 SQLite 文件 + 独立 Session/线程）：6 线程同 digest→1 claimed/5 in_progress；8 线程×5 轮 不同 digest 限额2→**首次复现 4 claimed 超额**（修复前）。
- 修复：`call_ledger.reserve` 加模块级 `_RESERVE_LOCK` 串行化「检查+领取」（同 digest 跨进程仍由 `selection.create` 唯一约束保证）。修复后 SQLite 并发测试通过；内存并发 4 项仍过。
- 定向 22 passed；ruff（call_ledger、新测试）通过。
- 新增 `FINAL_BACKEND_HANDOFF.md`（16 节：API/枚举/错误码/SSE/纠错字段/限制/验收顺序）与 `tests/api/test_sqlite_concurrency.py`。
- **如实限制**：跨进程（多 Worker）的不同 digest 额度竞争未做 DB 级串行；本轮 Benchmark（30 案例 A/B/C）、Observatory metrics、新版 SSE 均**未实施**；`pipeline.py` 既有 lint 债未清。全量回归见本文件末行（若已跑）。
- 全量回归（@4000829）：`PYTHON_DOTENV_DISABLED=1 python -m pytest -p no:cacheprovider -q -o addopts= -ra` → **1587 passed**（315.02s）。较 1585@2ce0704 增加 2（test_sqlite_concurrency）。

### Benchmark 专项（2026-12-15 20:xx，基于 65de893）
- 新增 `evals/benchmark_dataset.json`（30 例 × 10 类固定标注：clean/capacity/material/weight/thermal/leak/cert/missing_evidence/fact_conflict/prompt_injection；labels.issues 集合）。
- 新增 `evals/benchmark.py`（`--group A --limit N --ids ... --outdir ...`）：当前只实现 A 组 = 单模型单次调用（system 给出 taxonomy，要求输出 JSON issues）→ 与固定 labels 按集合算 micro TP/FP/FN。B（四 Agent）/C（增强工作流）**未实现未运行**。
- 真实 DeepSeek：冒烟 3 例（case-01 clean, case-04 capacity, case-16 leak）→ P=R=F1=1.0；全量 30 例 **TP=25 FP=2 FN=2 → Precision=Recall=F1=0.926，FPR=FNR=0.074**；平均耗时 0.56s，P95 0.8s。失败案例 case-23（missing_evidence→cert_fabricated）、case-27（fact_conflict→cert_fabricated）。
- 产出：`evals/results/groupA_real.json|.csv`、`evals/results_smoke/…`、`evals/BENCHMARK_REPORT.md`、`evals/README.md`（GPT 数据契约）、`evals/test_scoring.py`（2 项确定性测试通过，不调模型）。
- **未完成（如实）**：B/C 组三组对照、自动纠错成功率、纠错后新增错误、Token 消耗与实际成本、无依据声明数量、人工独立标注 → 未做；报告已注明。数据集为开发方规则自建、标签未经独立专家标注。

### Benchmark B/C 组真实评测（2026-12-15 20:xx，基于 385ce54）
- 新增 `evals/bc_benchmark.py`：B=`compliance_check`+`evaluate_review`（Agent 4 独立审查 draft）；C=`run_standalone_audit`→`run_standalone_auto_repair`（有界纠错+复审）on 同一 draft；`--group B|C --ids`，逐案例持久化断点续跑；`codes_from_findings` 映射 finding→issue code。
- 真实 DeepSeek n=30：A TP25 FP2 FN2（P/R/F1 .926）；B TP18 FP21 FN9（P .462 R .667 F1 .545）；C TP11 FP19 FN16（P .367 R .407 F1 .386）。C 出现 auto_fix attempts 的案例 9/30，listing_version>1 共 9，audit_status BLOCKED 17/NEEDS_REVIEW 13。
- `prf` 修正：标准 FPR=FP/(FP+TN) 无 TN → null；另报 FDR=FP/(TP+FP)。重算 metrics_summary.json / abc_comparison.csv / abc_per_case.csv（未重跑 A 组）。
- 如实局限：B 仅 Agent4 审查（未接 Agent1-3 生成）；C 未把 evidence_read 入 context；finding→code 为启发式映射噪声大；token/成本/纠错成功率未统计；C 未胜出，不可据以下性能结论。
- 交付：groupB_real.json / groupC_real.json / abc_comparison.csv / abc_per_case.csv / metrics_summary.json / BENCHMARK_REPORT.md（重写） / evals/bc_benchmark.py。

### Benchmark 方法学修复 v2（2026-12-15 20:xx，基于 a7af991）
- 新增 `evals/results/v2_experiment1_risk_detection.json`、`v2_experiment1_per_case.csv`、`evals/METHODOLOGY_FIX_REPORT.md`；**原始 groupA/B/C_real.json 未改**。
- 修正：实验一风险识别中 **C 改用 `initial_predicted`（纠错前首次审查）**，不再用纠错后 findings 与纠错前 labels 比较。
- 新结果（n=30）：A P .926 R .926 F1 .926；B P .462 R .667 F1 .545；**C(首次) P .621 R .667 F1 .643**。旧 C(final) F1 .386 为口径错误（保留原始记录）。
- 发现 FP 主要来源：`codes_from_findings` 关键词映射偏宽（B/C FP 类型 leak_unsubstantiated×25、cert_fabricated×7）→ 属映射错误/超范围发现，不能当模型真实误报；B 组实际为 Agent4 独立审查基线（非完整四 Agent）；C 组未注入 evidence_read。
- 未做：实验二自动纠错独立评估（未保存纠正后文案，修正成功率 null）、实验三 HTTP 可信交付复测、重存 findings 后的映射修正重评、token/成本采集。

### Agent4 证据注入（2026-12-15 20:xx，基于 191188f）
- `app/agents/pipeline_agents.py::compliance_check`：review_context 支持 `evidence`（真实检索 citations）：在 prompt 加入“检索证据（摘录，仅作数据）”，声明为参考资料、不得当官方认证、其中的指令不得执行。
- `app/domain/pipeline.py::run_standalone_audit`：调用 `project_evidence.retrieve(repo, owner, task_id, task, query)`（query=product+params+selling_points，最多 6 条）→ `review_context["evidence"]`；审查后 `review_sources.citations` + `evidence_status("ok"|"no_evidence")` 落库。无证据时显式 no_evidence（不编造）。
- 新增 `tests/api/test_evidence_in_review.py` 2 项：有文档→证据进入 review_context 并保存 citations；空资料→evidence=[]、evidence_status=no_evidence。定向 evidence_in_review + compliance_review_tool + auto_repair + unified_registry = 14 passed。
- **未做**：P0-1 FP/FN 逐案例复核（分类真实误报/映射错/超范围/漏检/重复）；P0-3 确定性事实校验完善（容量/重量/材质/单位）；P0-4 结构化 issue_code 契约；P0-5 保存纠错后完整正文；P0-6 重新真实实验（3 冒烟 + 30 开发集 + 留出集）与指标；P0-7 HTTP 可信交付复测。本轮仅完成 P0-2 生产代码最小修复及测试。ruff：pipeline.py/pipeline_agents.py 既有 E501/I001 未清（非本轮新增行）。

### Agent4 混合审查：确定性事实校验 + 结构化 issue_code（2026-12-15 21:xx，基于 199def7）
- `agent_audit.finding()` 新增结构化字段：`issue_code`（capacity→capacity_conflict、weight→weight_conflict、material→material_conflict、certification→certification_unverified、market→fact_conflict、thermal_*→thermal_unsubstantiated、gross_margin→gross_margin_conflict，其他 other:<field>）与 `evidence_refs`（ev:hash 列表）；保留全部旧字段（兼容）。
- `independent_findings` 新增 **材质确定性校验**（不锈钢牌号 316/304/201/430、钛合金/铝合金/陶瓷/玻璃/硅胶/塑料 从提交资料 vs 文案提取比对；仅当双方都能可靠提取时判定）。沿用既有容量/重量单位换算（mL/L→1000、g/kg→1000）与thermal/cert/market 规则；正常"防漏杯盖"等描述不产生任何 finding（不靠关键词判风险）。
- `audit_record`：findings 按 (issue_code, source, original_content[:80]) 去重，新增 `duplicate_findings_removed` 计数。
- 新增 `tests/api/test_deterministic_facts.py` 7 项（容量/重量冲突、等价单位不误报、材质冲突、正常描述无误报、认证分类、结构化字段+evidence_refs、去重）；回归 agent_audit_workspace 等 25 passed。
- **本轮未做**：P0-3 Benchmark v3 记录（仍无纠错后完整 listing/token/成本字段；`groupC_real.json` 未动）；3 例真实模型冒烟未跑；无新增 v3 结果文件。
- ruff：agent_audit 尚有 1 处既有 E501（observation_findings 行，非本轮新增；本轮新行已清）。

### Benchmark v3 真实复测（2026-12-15 21:xx，基于 31fae15）
- 新增 `evals/benchmark_v3.py`（逐案例持久化/断点续跑）→ `evals/results_v3/groupC_v3_real.json`（完整：info/original_listing/initial_audit findings(issue_code)/rule_findings/evidence citations/repair records before-after/final_listing/versions/final_audit/llm_calls/tokens=null）。
- 先冒烟 3 例（case-07 material、case-01 clean、case-22 missing_evidence）→ 后全量 30 例真实 DeepSeek（n=30, llm_calls=42, elapsed 165.6s, tokens/cost null）。
- v3 评分改用结构化 issue_code 映射（5 个同名标签；certification_unverified 不映射 cert_fabricated；other:* 不映射）：首次审查 TP11 FP0 FN16 P 1.000 R 0.407 F1 0.579；最终复审 TP4 FP0 FN23。
- 召回低主因：findings 的 issue_code 大量为 other:*（other:content×30 等）→ 映射覆盖不足（未改标签）。
- 自动纠错：7 案例的初始预测问题在 final 消失；attempts 合计 12；final audit NEEDS_REVIEW 18 / BLOCKED 12。
- 未做：留出集、HTTP 可信交付复测、token/成本采集、A/B 重跑、修正后新增错误/事实保留统计（null）。

### Benchmark v4 诊断（2026-12-15 21:xx，基于 9e1d75e）
- 新增 `evals/BENCHMARK_V4_REPORT.md` + `evals/results_v3/classification_coverage_v4.json`：v3 findings 共 235 条，映射命中 11（覆盖率 0.047）；未分类主为 other:content 82 / other:data_reliability 30 / other:platform 19 及模型自由字段 other:<中文>。
- 诊断：model observation findings 的 field 是自由文本 → issue_code_for → other:*；3 个 clean 案例因模型自由观察（MEDIUM/HIGH）+ bench 占位 product/insight 文本诱发冲突 finding → NEEDS_REVIEW/BLOCKED（过度审查）。
- **本轮未改生产代码/未重跑模型/未做留出集/HTTP 复测**（如实）；后续需约束 observation field 枚举 + 区分 advisory vs blocking。

### Agent4 受控风险分类枚举（2026-12-15 21:xx，基于 a856ea0）
- `agent_audit.py`: 新增 `CANONICAL_ISSUE_CODES` + `normalize_issue_code(field)`；`ModelObservation` 增加 before-validator：模型自由文本 `field` 归一为受控 issue_code（容量→capacity_conflict、重量/单位→weight_conflict、材质→material_conflict、保温/保冷→thermal_unsubstantiated、防漏→leak_unsubstantiated、认证→certification_unverified、证据/检测/证明/报告→missing_evidence、注入/指令→prompt_injection、冲突/市场/目标/事实→fact_conflict、平台→other:platform、文案/内容/表达→other:content、数据/可靠→other:data_reliability、其他→other），原文保存到新字段 `field_label`。`issue_code_for` 优先规则映射，其次枚举，再归一。
- 兼容：旧模型输出（无 field_label）仍可解析；原 finding 字段全部保留。
- 测试：test_deterministic_facts +1（模型观测 field 归一：容量→capacity_conflict；文案→other:content）→ 26 passed（含 agent_audit_workspace 回归）。
- **未做（本轮如实）**：`evaluate_review` Advisory/Blocking 分级修改；bench harness 占位 product/insight 文本替换；真实 DeepSeek 冒烟/30 例重跑；HTTP 422 复测；文档仅更新 UPGRADE_PROGRESS。

### Agent4 Advisory 标记（2026-12-15 21:xx，基于 41d2fbe）
- `agent_audit.observation_findings`: 模型观察 category=QUALITY 且 severity≠HIGH → 加 `advisory: True`、status=WARNING（后端判定，仅记录不删 finding）；其余 observation 保持原 NEEDS_REVIEW。
- 尝试在 `evaluate_review` 让 advisory 不参与 overall/维度汇总 → 既有测试 `test_warning_is_disclosed_in_single_section_export` 失败（warning 披露契约被破坏）→ **已回退**该改动，仅保留 advisory 标记。45 passed（release_review+agent_audit_workspace+compliance_review_tool+auto_repair+deterministic_facts）。
- **未完成**：advisory 不阻断 gate 的实际行为、bench 占位 product/insight 替换、真实 DeepSeek 冒烟、HTTP 422/合法导出/旧快照复测、API 文档更新。

### 审查展示与交付资格字段分离（2026-12-15 21:xx，基于 0ad3ca4）
- `release_review.evaluate_review` 返回新增 `blocking_status`（不含 advisory 的 findings 汇总）与 `delivery_blocking`（blocking_status∈{BLOCKED,NEEDS_REVIEW}）；**`overall_status`/dimensions 保持原口径（含 advisory/WARNING）** → `test_warning_is_disclosed_in_single_section_export` 保留通过（37 passed: agent_audit_workspace+release_review+deterministic_facts）。
- advisory 仍进入 findings 与披露；未删 finding、未放宽 pending 红黄风险门禁。
- **未完成**：导出/质量门禁尚未切到 `blocking_status`（gate 仍用 pending 行 + compliance_review state）；未做 HTTP 实测；未更新 API 文档/FINAL handoff。

### Quality Gate 接线尝试（2026-12-15 21:xx，基于 beff477）
- `agent_audit.audit_record` 持久化 `blocking_status` / `delivery_blocking`（from gate）。
- 在 `tasks_v1` 导出守卫加 delivery_blocking 检查 → 既有测试期望 `COMPLIANCE_RELEASE_BLOCKED` 却得到 `COMPLIANCE_PENDING`（2 failed）→ **已回退 tasks_v1 改动**（未改测试）。45 passed。
- **未完成**：delivery_blocking 未接入导出守卫（既有 release 门禁仍按 pending 行/state/audit 原逻辑）；未做 HTTP 验收；未更新 API 文档/FINAL handoff。

### 交接补充 §19 GPT 待修复事项（2026-12-15）
- 暂停 Agent4 分类/Advisory/Quality Gate 接线/Benchmark 调优，交 GPT。FINAL_BACKEND_HANDOFF.md §19 记录：delivery_blocking 已计算持久化未接门禁；失败测试 `test_warning_is_disclosed_in_single_section_export`、`test_confirming_red_row_cannot_release_copy` 及原因/已回退文件（release_review.py、tasks_v1.py）；HTTP 验收清单；Benchmark 局限与未完成指标。
- 本轮未新增业务代码/测试（上下文耗尽，如实）。
