# M28 v2 去掉 quality 段（product → insight → listing → compliance 四段，quality 并入末段）

## 1. Requirements

### R1: v2 阶段列表四段化
v2 流水线只产生四段，quality 的交叉质检职责已由 M27 合规末段核验承接。
- The system shall 定义 `PIPELINE_STAGES_V2 = ("product", "insight", "listing", "compliance")` 与对应前置表（product: ()、insight: ("product",)、listing: ("product", "insight")、compliance: ("product", "insight", "listing")）。
- While task.workflow_version = 1，the system shall 继续使用 `PIPELINE_STAGES`（insight/listing/compliance/quality）与旧前置表，行为逐字符不变（含 quality 段生成、改写、重算、快照）。
- When v2 任务执行流水线（demo 与真实），the system shall 不执行 quality 段，done 时 `progress = 4`。

### R2: 合规末段承载质检结论（v2）
- Where v2 任务，the system shall 在 compliance 段正文（详情、版本记录、导出）末尾追加「质检结论」小节：三检查汇总（各段 status 中文标签 + summary）+ 矛盾清单（checks 中 status=risk 的项）；`compliance_markdown(rows)` 不带 checks 参数时输出与现状逐字符一致（v1 全部调用点不变）。
- While review.state ≠ "current"（pending/stale），the system shall 详情正文只出风险表格不加质检结论小节（核验结论对应旧版本，避免误导）。
- When v2 compliance 段初次生成，the system shall 的版本记录（add_revision）内容与详情正文一致（含质检结论小节）。

### R3: 快照与导出的段集版本化
- The system shall 按任务版本选择快照段集：v2 快照 section_versions = ("product", "insight", "listing", "compliance")，v1 快照 = ("insight", "listing", "compliance", "quality")（M8c 契约不漂移）；流水线初次快照与 recheck 快照两端一致。
- When v2 任务导出指定 versions，the system shall 按任务版本的段集组装 effective 匹配快照；请求中出现 quality（sections/contents/versions）→ 400 VALIDATION_ERROR（field=sections.quality，message 明确「v2 流程没有 quality 段」）。
- While v1 任务，the system shall 导出行为与现状逐字符一致（五段白名单、旧四段快照匹配）。

### R4: API 与改写链路（v2 无 quality）
- When v2 任务查询详情，the system shall 的 sections 只返回 product/insight/listing/compliance（不含 quality 键）；v1 任务继续返回 quality。
- When v2 任务请求 from_stage="quality" 重试，the system shall 返回 400 VALIDATION_ERROR（stages_for 版本化白名单自动拦截，无需新代码，测试锁定）。
- When v2 任务请求改写/回退/删除版本/重算 quality 段（PATCH sections/quality、restore、revisions 删除、POST quality/recheck），the system shall 返回 400 VALIDATION_ERROR；v1 任务全部保持现状。
- Where SSE stream，the system shall 的 section 事件键只按 stages_for(version) 出现（既有版本化逻辑自动兼容，测试锁定）。

### R5: 测试适配、openapi 与验收
- The system shall 改造后全量测试通过（基线 1003），适配遵循 C-TEST-ADAPT@1：v1 语义测试种子降级 v1、v2 语义测试四段化，行为断言不放松，删除/改名的用例列清单写入日志。
- The system shall 新增 ≥12 用例覆盖：v2 四段与 progress=4、v2 详情无 quality 键、v2 流式只推四段、v2 导出选 quality 400、v2 from_stage=quality 400、v2 quality/recheck 400、v1 五段行为不变、compliance 段含质检结论、快照段集版本化（recheck 后快照四新段）。
- Where openapi 导出，the system shall 的 TaskDetailData.sections 说明更新（v2 四段/v1 五段），paths 数量不变。
- 验收（真实执行）：pytest 全绿；演示 v2（创建→done→sections 四段→progress=4→compliance 含质检结论）；v1 对照（quality 段正常、progress=4、导出/重试正常）；v2 导出选 quality → 400；日志 docs/codearts-log/M28-drop-quality-日期.md（含改造前后测试数变化 + 删改测试清单）。

## 2. Technical Design

### 2.1 Architecture and Implementation Boundaries

「删功能」类改造：v2 阶段列表从五段收窄为四段，quality 相关 v1 路径全部保留。三层变化：域层（阶段列表/步骤组装/快照段集/质检结论正文）、API 层（详情 sections 键集、导出 quality 拒绝、改写白名单版本化）、测试（v2 语义四段化 + v1 语义种子降级）。快照段集版本化是唯一有匹配风险的点：v2 快照四新段 ↔ v2 导出 effective 四新段必须两端一致；v1 快照旧四段 ↔ M8c 旧语义（种子降级 v1 保持）。

- 质检结论小节由后端从 compliance_review.checks 生成（非模型输出，提示词 M27 已含跨段矛盾检测，本步不改 prompt）。
- storage.commit_compliance_recheck 增加 section_versions 参数（调用方按版本组装，storage 不 import domain 的约束保持）。
- out of scope：前端任何文件（reportWorkflow.ts 的 REPORT_STAGES v2 本就是四段，本次后端对齐前端预期）、quality_check agent 函数（v1 保留）、SECTION_ORDER（共用，靠 _is_generated 过滤 quality）、旧 /api 路由。

### 2.2 Interface Contracts

#### C-V2-STAGES@1: 域层四段化（阶段列表 + 快照段集 + 质检结论正文）
- Provider / Consumers: domain + storage（T1 提供）；消费方 api/v1（T2）、tests（T3）
- Requirements: R1, R2, R3
- Public surface（精确）:
  - `backend/app/domain/pipeline.py`：
    - `PIPELINE_STAGES_V2 = ("product", "insight", "listing", "compliance")`；`STAGE_PREREQUISITES_V2` 去掉 quality 条目、compliance 前置 ("product", "insight", "listing")；`PIPELINE_STAGES` / `STAGE_PREREQUISITES`（v1）不动
    - 新增 `snapshot_sections_for(workflow_version: int) -> tuple[str, ...]`：2 → PIPELINE_STAGES_V2，其余 → `SECTION_NAMES`（domain/compliance 的 v1 四段）
    - `run_demo_pipeline`：steps 组装版本化——v1 保持现有四步（insight/listing/compliance/quality patch，含 data.get("quality")），v2 组装 (product, insight, listing, compliance) 四步且不含 quality patch；done 时 `progress=len(steps)`（v1=4、v2=4）；demo 的 compliance 步 add_revision 内容改为 `compliance_markdown(rows, checks=<本步 review 的 checks or None>)`（M27 的快照 checks 透传保持）
    - `run_pipeline`：v2 不执行 quality 分支（`elif stage == "quality"` 分支对 v2 不可达——stages_for 已不含 quality，分支保留供 v1）；v2 compliance 段 add_revision 内容改为 `compliance_markdown(rows, checks=review_checks or None)`；`write_compliance_snapshot` 内部段集改用 `snapshot_sections_for(version)`（读 task.workflow_version）
  - `backend/app/domain/compliance.py`：
    - `SECTION_NAMES`（v1 四段）不动；`recheck_compliance_business` 的 v2 分支快照段集改用 `snapshot_sections_for(task 版本)`（v1 分支仍用 SECTION_NAMES）
    - `compliance_markdown(rows: list, checks: dict | None = None) -> str`：checks=None 输出与现状逐字符一致；checks 为三检查 dict 时在表格后追加两行 `\n\n## 质检结论（合规末段核验）\n` + 每段一行 `- <段名中文>：<status 中文标签>——<summary>`（pass=未发现风险、risk=发现风险、manual_review=需人工核验；status=risk 的段再追加一行 `  - 矛盾提示：该段核验发现风险，见上表相关风险项`），空 checks 不追加小节
  - `backend/app/storage/repository.py`：`commit_compliance_recheck` 签名加第 7 参数 `section_versions: dict`（调用方按版本组装；内部不再使用 `_RECHECK_SNAPSHOT_SECTIONS` 常量，常量删除或保留均可但不被该方法引用）
- Ownership: T1 独写三个文件；T2、T3 只读
- Failure semantics: v1 路径（含质量段、旧快照、旧 markdown）零改动；快照段集不匹配仍走 MISSING_COMPLIANCE_SNAPSHOT 既有语义
- Status: READY

#### C-V2-API@1: API 层 v2 无 quality（详情 + 导出 + 改写链路）
- Provider / Consumers: api/v1（T2 提供）；消费方 tests（T3）
- Requirements: R3, R4
- Public surface（精确）:
  - `backend/app/api/v1/tasks_v1.py`：
    - `get_task_v1` 的 sections 组装版本化：workflow_version==2 时不含 `"quality"` 键（product/insight/listing/compliance 四键），compliance 值改为 `compliance_markdown(rows, checks=<review checks if state=="current" and checks 非空 else None>)`（review 取 `task.get("compliance_review")`）；v1 任务组装与现状逐字符一致（含 quality 键、不带 checks）
    - export 路由：v2 任务（workflow_version==2）请求的 `sections`、`versions`、`contents` 三处任一出现 quality → `ApiError("VALIDATION_ERROR", "v2 流程没有 quality 段，无法导出该段落", 400, {"field": "sections.quality"})`（versions 的 quality 校验在既有段合法性校验之前）；versions 分支的 effective 组装改用 `snapshot_sections_for(workflow_version)`（v2 四新段/v1 旧四段）；红黄门槛与 review 门槛（M27）顺序不变
    - v1 任务：三处均不加新校验（quality 照旧允许）
  - `backend/app/api/v1/sections_v1.py`：段合法性版本化——v2 任务的 PATCH /sections/{section}/revision、POST restore、DELETE revisions、POST quality/recheck 对 `section == "quality"` 一律 `ApiError("VALIDATION_ERROR", "v2 流程没有 quality 段", 400, {"field": "section"})`（在现有 WRITABLE/存在性校验之前判版本）；v1 任务全部现状
  - `backend/app/domain/revision.py`：`recheck_quality_business` 开头加版本校验——workflow_version==2 → 返回 `{"status": 400, "ok": False, "error": "v2 流程没有 quality 段"}`（路由层映射 VALIDATION_ERROR）；`SECTION_ORDER` 与 `_mark_downstream` 不动（quality 由 `_is_generated` 过滤，v2 任务不会误标）
- Ownership: T2 独写三个文件；T1、T3 只读
- Failure semantics: v2 的 quality 相关请求一律 400 零写入；v1 零改动
- Status: READY

#### C-TEST-ADAPT@1: 删功能场景的适配纪律
- Provider / Consumers: tests（T3 自律）；依据 R5
- 规则（精确）:
  - v1 语义测试（golden/test_demo_pipeline、test_v1_m8c 历史导出、test_persistence 等种子任务）用 `task_manager.update_task(task_id, workflow_version=1)` 显式降级保持旧四段/quality 语义（M24a/M27 先例），行为断言不放松
  - v2 语义测试（test_v1_m24a_workflow_v2、test_m24a_pipeline、test_v1_m27_compliance_review 的 demo 流程用例）四段化：五段断言改四段、progress=5 改 4、quality 段内容断言删除或改「无 quality 键」、stub 的 quality_check 调用断言改「v2 不调用」
  - 快照段集相关的 M27 用例（demo_snapshot_carries_checks、快照四段循环）改用 `snapshot_sections_for(2)` 段集
  - 改名/删除的用例逐条列清单（原名 → 新名或「删除+理由」）写入日志，不悄悄删
  - `test_llm_call.py` 的段上下文序列 v2 期望改为四段（product/insight/listing/compliance）
- Status: READY

#### C-OPENAPI@1: openapi 重导出
- Provider / Consumers: T3 执行导出；消费方验收（T5）与 docs
- Requirements: R5
- Public surface: 仓库根 `python scripts/export_openapi.py` 重写 `docs/api/openapi.json`；paths 保持不变（无新端点）；`TaskDetailData.properties.sections.description` 更新说明（v2 四段 product/insight/listing/compliance、v1 另含 quality）
- Ownership: T3 独写 docs/api/openapi.json（生成物）
- Failure semantics: 导出失败即验收失败，不手动改 JSON
- Status: READY

### 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| tasks_v1 详情/导出 (T2) | domain/compliance (T1) | `compliance_markdown(rows, checks=None)` | 同进程同步调用，无事务 | 无锁（纯函数） | 只读幂等 |
| domain/pipeline (T1) | repository (T1) | `add_compliance_snapshot(..., section_versions=<版本化段集>)` | 沿用仓储单写者语义 | 与现状一致 | 快照不可变追加 |
| domain/compliance recheck (T1) | repository (T1) | `commit_compliance_recheck(..., section_versions=<版本化段集>)` | 单锁/单 session 原子（M27 契约保持） | 无嵌套锁 | 重复 recheck 追加新快照 |
| sections_v1 (T2) | domain/revision (T2) | `recheck_quality_business` / 改写段校验 | 同文件/既有语义 | 与现状一致 | v2 请求 400 零写入 |

开放决策（已定案）：
1. v2 导出请求中出现 quality（sections/contents/versions）一律 400 VALIDATION_ERROR（明确拒绝优于静默忽略，与 from_stage=quality 400 语义一致）；v1 不变。
2. 快照段集函数 `snapshot_sections_for(workflow_version)`：2 → ("product","insight","listing","compliance")，其余 → SECTION_NAMES（v1 四段）；写入端（流水线/recheck）与查询端（导出 effective）共用该函数。
3. 质检结论小节仅 review.state=="current" 且 checks 非空时追加（pending/stale 不加，防旧版本结论误导）；小节标题「## 质检结论（合规末段核验）」，三行汇总 + 矛盾项（status=risk 的段列出）。
4. M8c 等历史版导出语义测试的种子任务显式降级 v1（快照旧四段匹配旧查询），v2 语义的历史导出用例新建。
5. 详情 sections 组装：v2 任务不含 quality 键（前端 LEGACY_STAGES 才读 quality）；v1 保持含 quality（缺失为 ""）。