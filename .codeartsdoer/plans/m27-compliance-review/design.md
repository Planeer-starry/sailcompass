# M27 合规核验（compliance_review）：末段 compliance 核验前三段实际正文与版本

## 1. Requirements

### R1: compliance_review 数据结构与存储
任务详情新增 compliance_review，记录末段对前三段的逐段核验结果。
- The system shall 在 task 详情返回 `compliance_review: {state: "pending"|"current"|"stale", checks: {product|insight|listing: {status: "pass"|"risk"|"manual_review", summary: <非空中文>, version: <正整数>}}}`。
- When v2 任务创建且尚未核验，the system shall 返回 `state="pending"`、`checks={}`。
- When 三个检查均有有效结论且对应当前段落版本，the system shall 返回 `state="current"`。
- When 前三段任一正文被改写/回退/重试重算，the system shall 返回 `state="stale"`（checks 保留原值）。
- Where 存储，the system shall 用 task 表新列 `compliance_review_json`（TEXT，JSON 序列化；选列而非新表的理由：review 是任务级单值当前状态、随任务删除、详情一次读取无 JOIN、双仓储实现最简）。
- Where 合规快照，the system shall 在 ComplianceSnapshot 增加 `checks_json` 列，使三个检查结果可对应到快照的 section_versions。
- While task.workflow_version = 1，the system shall 详情返回 `compliance_review: null` 且不产生任何 review 写入。

### R2: 末段 compliance 段核验生成（v2）
- When v2 任务初次生成 compliance 段（流水线新建路径），the system shall 读取前三段当前版本实际正文，逐段核验（product 规格与用户提交资料一致性 / insight 结论来源或假设标记 / listing 卖点承诺可核验依据），生成三个检查并写入 compliance_review（state="current"，version=各段当前版本），跨段矛盾写入风险明细。
- While 演示模式，the system shall 用规则生成三检查（product=pass、insight=manual_review「演示数据无来源标注」、listing=manual_review「演示模式未接模型」），不调用模型、不编造 pass。
- If 模型无法输出结构化核验结果，the system shall 降级为对应段 manual_review + 说明性 summary，绝不编造 pass。
- While task.workflow_version = 1 或重试路径，the system shall compliance 段行为与现状一致（不生成核验）。

### R3: 改写/回退/重试后置 stale（同事务）
- When 前三段任一被改写（PATCH 段落正文）、回退版本或重试重算（from_stage ∈ product/insight/listing）成功，the system shall 在同一次写操作内将 compliance_review.state 置为 "stale"（checks 保留）并保持 compliance 段既有 needs_review 标记逻辑。
- While state 已为 "stale" 或 "pending"，the system shall 重复触发为幂等（不降级、不重复写）。
- Where v2 新版，the system shall 放开 product 段改写（WRITABLE_SECTIONS 加 product；SECTION_ORDER 加 product 前缀），downstream 待复核标记按新顺序正确传播。
- While task.workflow_version = 1，the system shall 改写/回退/重试行为与现状逐字符一致。

### R4: 重核验接口（POST /api/v1/tasks/{id}/compliance/recheck）
- When v2 任务调用 recheck，the system shall 重新读取前三段当前版本正文与生效规则集，重新生成三检查，并与风险行、四段版本快照（含 checks_json）一起在同一事务保存，state 置 "current"。
- While 核验期间任一输入版本变化，the system shall 保持原 state 不落库并返回 409（code="COMPLIANCE_RECHECK_CONFLICT"）。
- The system shall 按既有 row_key 稳定识别同一风险，只有含义未变才复用处理状态（既有逻辑保持）。
- The system shall recheck 响应保持 `{rows, preserved}` 形状不变。
- While v1 任务，the system shall recheck 行为与现状一致（不生成 checks/review）。

### R5: v2 导出门槛
- When v2 任务导出（不传 versions 的当前版导出），the system shall 先校验 compliance_review.state：pending → 422 COMPLIANCE_REVIEW_PENDING「等待合规检测完成对前三步的核验」；stale → 422 COMPLIANCE_REVIEW_STALE「前三步内容已更新，请重新核验后导出」；校验先于既有红黄待处理门槛。
- Where versions 指定（历史版导出），the system shall 以匹配历史快照为准（既有 MISSING_COMPLIANCE_SNAPSHOT 逻辑），并继续红黄待处理校验；不强制 state="current"。
- While v1 任务，the system shall 导出行为与现状一致（无新门槛）。

### R6: 测试、openapi 与验收
- The system shall 现有 949 个测试全绿。
- The system shall 新增 ≥20 用例覆盖：初次 pending、完成后 current、三 checks 结构、改写三段各自置 stale、回退置 stale、重试重算置 stale、recheck 恢复 current、recheck 期间版本变化 409、跨段矛盾入风险明细、导出 pending/stale 422 正确 message、导出 current+红黄未处理 422（既有）、v1 任务不受影响、演示模式有 compliance_review。
- Where openapi 导出，the system shall 的 task 详情 schema 含 compliance_review（paths 数量不变）。
- 验收（真实执行）：pytest 全绿；演示模式 v2 全流程（创建→current→改写 listing→stale→导出 422→recheck→current→导出 200）；v1 任务无 review 且导出不受影响；日志 docs/codearts-log/M27-compliance-review-日期.md 记录真实 state 变化与「compliance_review 是模型辅助核验，不是人工认证」声明。

## 2. Technical Design

### 2.1 Architecture and Implementation Boundaries

分层沿用既有结构：storage（models/db/repository）→ domain（pipeline/compliance/revision）→ agents → api/v1。compliance_review 是任务级单值当前状态，存 task 表列（非新表）：快照表（ComplianceSnapshot）承载不可变历史并扩展 checks_json 列；review 列承载当前 state。核验生成只有两个入口：流水线初次生成 compliance 段（demo 规则生成 / 真实模型生成）与 recheck 接口；改写/回退/重试只做状态退化（stale），不重新核验。

- 触发点矩阵：初次生成→current；recheck→current；revise(前三段)/restore(前三段)/retry(from 前三段)→stale（幂等：仅 current→stale）；pending 任务以上操作均保持 pending。
- product 改写放开：WRITABLE_SECTIONS 加 "product"（handoff 第 5 章 104 行「复用改写接口，增加 product 段支持」）；SECTION_ORDER 加 product 前缀使 downstream 标记正确。
- v1 兼容：所有 review 读写路径以 `task.workflow_version == 2` 为前提；v1 任务的 compliance_check 不传 review_context（prompt 走旧数组格式），详情返回 null，导出无新门槛。
- out of scope：quality 段合并进 compliance（四段变五段标签属后续步）、chat/ask 扩展、前端任何文件（ComplianceReview.vue / reportWorkflow.reviewBlockReason 已就绪）。

### 2.2 Interface Contracts

#### C-REVIEW-STORE@1: review 列与快照 checks（存储层）
- Provider / Consumers: storage 层（T1 提供）；消费方 domain/pipeline（T2）、domain/compliance（T3）、domain/revision（T4）、api/v1（T5）、tests（T6）
- Requirements: R1, R3
- Public surface（精确）:
  - `backend/app/storage/models.py`：`Task` 加列 `compliance_review_json: Optional[str] = Field(default=None, sa_column=Column(Text))`；`ComplianceSnapshot` 加列 `checks_json: Optional[str] = Field(default=None, sa_column=Column(Text))`
  - `backend/app/storage/db.py`：init_db 幂等补列 `task.compliance_review_json TEXT` 与 `compliance_snapshot.checks_json TEXT`（sqlite 直接 ADD COLUMN，postgresql 带 `IF NOT EXISTS`，注释标注 M27）
  - `backend/app/storage/repository.py`（双仓储同形状）：
    - `get_task` 返回 dict 加键 `"compliance_review"`：workflow_version==2 时为 `json.loads(compliance_review_json)` 或列空时默认 `{"state": "pending", "checks": {}}`；v1 时为 `None`；解析失败（脏 JSON）时按 pending 处理并保留原始串不吞异常
    - `update_task(**kwargs)` 支持键 `"compliance_review"`：value 为 dict 时序列化存列、为 None 时置 NULL
    - `add_compliance_snapshot(self, task_id: str, section_versions: dict, rows: list, rules_version: int = 0, checks: dict | None = None) -> int`：checks 为 dict 时存 checks_json
    - `get_compliance_snapshot(self, task_id: str, versions: dict) -> Optional[dict]`：返回 dict 加键 `"checks"`（解析 checks_json，缺省 None）
    - 新增 `commit_compliance_recheck(self, task_id: str, rows: list, raw: str, checks: dict | None, ruleset_version: int, review: dict) -> None`：单锁（memory）/单 session（sql）内依次完成 `append_result(task_id, compliance=rows, compliance_raw=raw)` + `set_section_time(task_id, "compliance")` + `add_compliance_snapshot(四段 section_versions, 落库后合规行, ruleset_version, checks)` + `update_task(task_id, compliance_review=review, needs_review=<清除 compliance 标记后的清单>)`，任一步失败整体回滚
- Ownership: T1 独写 models.py / db.py / repository.py；T2、T3、T4、T5 只读
- Failure semantics: 脏 JSON 不抛异常按 pending 回退；commit_compliance_recheck 失败时 review/快照/合规行三者均不落库
- Status: READY

#### C-REVIEW-GEN@1: 核验生成（流水线初次 + 提示词 + 演示）
- Provider / Consumers: pipeline + agents + demo（T2 提供）；消费方 domain/compliance（T3 recheck 复用 compliance_check 新签名）、tests（T6）
- Requirements: R2, R3
- Public surface（精确）:
  - `backend/app/agents/pipeline_agents.py`：`compliance_check(info: dict, listing: str, cfg=None, word_result=None, review_context: dict | None = None) -> tuple[list, str] | tuple[list, str, dict]`——review_context=None 时行为与现状一致（旧「纯 JSON 数组」prompt + `_parse_compliance_rows`，返回二元组）；review_context={"product": str, "insight": str}（listing 正文经 listing 参数已有，product/insight 正文拼入 user prompt 的核验区）时返回三元组 (rows, raw, checks)；checks 只含 `{"product": {"status","summary"}, "insight": {...}, "listing": {...}}`（不含 version，version 由调用方按当前段落版本填充）；解析失败或结构非法时对应段降级 `{"status": "manual_review", "summary": "<说明解析失败，需人工核验>"}`，绝不生成 "pass"
  - `backend/app/agents/prompts/compliance.md`：保留现有「只输出一个 JSON 数组」格式段落（v1/重试路径用）；新增「v2 逐段核验」段落——输入含三段正文时输出单一 JSON 对象 `{"rows": [...], "checks": {...}}`（英文键、中文值；status ∈ pass/risk/manual_review；summary 非空中文；跨段矛盾要求写入 rows 行且对应 check 置 risk；证据不足一律 manual_review、不编造 pass）
  - `backend/app/demo/builder.py`：新增 `demo_compliance_review(info: dict) -> dict` 返回 `{"state": "current", "checks": {"product": {"status": "pass", "summary": <中文说明规格与提交资料一致>}, "insight": {"status": "manual_review", "summary": <中文说明演示数据无来源标注>}, "listing": {"status": "manual_review", "summary": <中文说明演示模式未接模型、承诺依据需人工确认>}}}`（不含 version，纯函数、无 IO）；`build_demo_result` 返回 dict 加键 `"compliance_review"`（取 demo_compliance_review(info)）
  - `backend/app/domain/pipeline.py`：
    - `run_demo_pipeline(task_id, from_stage=None)`：from_stage is None（初次）时 compliance steps patch 追加键 `"compliance_review"`（值取 `data.get("compliance_review")` 且三 checks 填充 version=对应段当前版本，demo 初次均为 1）；from_stage 显式（重试）时 compliance patch 不含该键，且若任务 workflow_version==2、start 段 ∈ {"product","insight","listing"}、review 存在且 state=="current"，任务完成（done）时单次 `update_task(task_id, compliance_review={"state": "stale", "checks": <原 checks>})`
    - `run_pipeline(task_id, info, cfg=None, from_stage=None)`：初次且 workflow_version==2 时 compliance 段调 `compliance_check(..., review_context={"product": <result 正文>, "insight": <result 正文>})` 取三元组，checks 填 version=当前段版本，现有 append/set_section_time/set_current_version/add_revision/snapshot 链后追加单次 `update_task(task_id, compliance_review={"state": "current", "checks": <checks>})`；重试语义与 demo 相同（stale 单次调用）；write_compliance_snapshot 签名扩展 `checks: dict | None = None` 并传入（v1 不传）
    - v1 任务（workflow_version==1）：所有路径行为与现状逐字符一致
- Ownership: T2 独写四个文件；T1、T3、T4、T5、T6 只读
- Failure semantics: 初次核验生成失败沿用 per-stage 失败语义（failed_stage=compliance），不写 review；重试 stale 写入失败不阻塞任务完成（异常吞并记日志）
- Status: READY

#### C-REVIEW-RECHECK@1: recheck 改造
- Provider / Consumers: domain/compliance + api/v1/compliance_v1（T3 提供）；消费方 tests（T6）
- Requirements: R4
- Public surface（精确）:
  - `backend/app/domain/compliance.py` 的 `recheck_compliance_business(task_id: str, demo: bool, cfg=None) -> dict`：
    - workflow_version==2 且 result 含非空 product/insight/listing：记 `v_before = {sec: repo.get_current_version(task_id, sec) for sec in ("product", "insight", "listing")}`；demo 时 checks 取 `demo_compliance_review(info)["checks"]`、非 demo 时调 `compliance_check(..., review_context={"product": ..., "insight": ...})` 取三元组；生成后重读版本对比，任一不一致 → 返回 `{"status": 409, "ok": False, "error": "核验期间前三段内容已变化，请重试", "code": "COMPLIANCE_RECHECK_CONFLICT", "details": {"versions": v_before}}` 且零写入
    - 成功 → row_key 保留逻辑不变 → `checks` 三段填充 version=v_after → `review = {"state": "current", "checks": checks}` → `repo.commit_compliance_recheck(task_id, final_rows, raw, checks, ruleset["version"], review)` → 返回 `{"rows": ..., "preserved": ...}`（内部键不变）
    - workflow_version==2 但前三段任一缺失 → 返回 `{"status": 400, "ok": False, "error": "前三段还没有生成，无法核验"}`（product 缺失也拦）
    - workflow_version==1：现状行为（不生成 checks、不写 review、快照 checks=None、SECTION_NAMES 四段 section_versions 不变）
  - `backend/app/api/v1/compliance_v1.py` 的 recheck_compliance_v1：status→错误码映射加 `{400: "VALIDATION_ERROR", 404: "NOT_FOUND", 409: "COMPLIANCE_RECHECK_CONFLICT"}`；响应保持 `{"rows": ..., "preserved": ...}` 不变
- Ownership: T3 独写两个文件；T1、T2、T4、T5、T6 只读
- Failure semantics: 409 零写入（review 保持 pending/stale）；commit 失败由仓储整体回滚（C-REVIEW-STORE）
- Status: READY

#### C-REVIEW-STALE@1: 改写/回退置 stale + product 改写放开
- Provider / Consumers: domain/revision + api/v1/sections_v1（T4 提供）；消费方 tests（T6）
- Requirements: R3
- Public surface（精确）:
  - `backend/app/api/v1/sections_v1.py`：`WRITABLE_SECTIONS = ("product", "insight", "listing", "quality")`（product 加入首位）
  - `backend/app/domain/revision.py`：`SECTION_ORDER = ("product", "insight", "listing", "compliance", "quality")`（product 加前缀；_mark_downstream 的 downstream 计算随新序自动正确，insight 的 downstream 仍为 listing/compliance/quality）
  - `revise(...)` 成功路径：写 needs_review 的同一次 `update_task` 调用中，若 `task.workflow_version == 2` 且 `section ∈ ("product", "insight", "listing")` 且 `task.compliance_review` 存在且 `state == "current"`，一并传 `compliance_review={"state": "stale", "checks": <原 checks 保留>}`
  - `restore_business(...)` 成功路径：同样在同一次 update_task 中置 stale（条件同上）
  - `delete_revisions_business`：不触发 stale（任务书未列）
  - v1 任务 / state=="pending" / state=="stale"：不写 review（幂等，pending 无核验可失效）
- Ownership: T4 独写两个文件；T1、T2、T3、T5、T6 只读
- Failure semantics: 置 stale 与 needs_review 在同一 update_task（memory 单锁 / SQL 单 session），失败整体不落库
- Status: READY

#### C-REVIEW-API@1: 详情返回 + 导出门槛
- Provider / Consumers: api/v1/tasks_v1 + schemas（T5 提供）；消费方 tests（T6）
- Requirements: R1, R5
- Public surface（精确）:
  - `get_task_v1` 详情 task dict 加键 `"compliance_review": task.get("compliance_review")`（v2 任务为结构 dict 或 pending 默认，v1 任务为 None）
  - `backend/app/api/v1/schemas.py`：`TaskDetailData` 加字段 `compliance_review: dict | None = None`
  - export 路由（tasks_v1.py 的 POST export）当前版分支（versions_req 为空）：在既有 pending_compliance_count 门槛之前加——`workflow_version == 2` 时取 review：`state == "pending"` → `ApiError("COMPLIANCE_REVIEW_PENDING", "等待合规检测完成对前三步的核验", 422, {"state": "pending"})`；`state == "stale"` → `ApiError("COMPLIANCE_REVIEW_STALE", "前三步内容已更新，请重新核验后导出", 422, {"state": "stale"})`；`state == "current"` 放行
  - versions 分支（历史版导出）：不加 state 校验（以匹配历史快照为准，快照缺失仍是 MISSING_COMPLIANCE_SNAPSHOT）
  - v1 任务：两个分支均不加新门槛
- Ownership: T5 独写 tasks_v1.py / schemas.py；T1、T2、T3、T4、T6 只读
- Failure semantics: 422 错误体走既有 ApiError 模型（error.code/message/details）
- Status: READY

#### C-OPENAPI-SCHEMA@1: openapi 重导出
- Provider / Consumers: T6 执行导出；消费方验收（T8）与 docs
- Requirements: R6
- Public surface: 仓库根 `python scripts/export_openapi.py` 重写 `docs/api/openapi.json`；paths 保持不变（无新端点，recheck 为既有端点）；TaskDetailOut/TaskDetailData.properties 含 compliance_review
- Ownership: T6 独写 docs/api/openapi.json（生成物）
- Failure semantics: 导出失败即验收失败，不手动改 JSON
- Status: READY

#### C-TEST-ADAPT@1: v2 默认任务的适配纪律
- Provider / Consumers: tests（T6 自律）；依据 R6
- 规则（精确）: 既有测试新建任务均为 v2（create_task 写 2），受影响面以全量 pytest 实跑为准；适配仅限契约演进必需——详情键集合断言加 compliance_review 键、「改写后不传 versions 导出 200」的既有序列需在改写后先 recheck 再导出或改走 versions 路径（行为断言本身不放松）；v1 行为断言用 `task_manager.update_task(task_id, workflow_version=1)` 显式降级（M24a 先例 C-TEST-ADAPT 同款纪律）
- Status: READY

### 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| domain/pipeline (T2) | repository (T1) | `update_task(compliance_review=...)` / `get_current_version` | 沿用仓储单写者语义（memory 锁 / SQL session） | 与现状一致 | stale 仅 current→stale，幂等 |
| domain/compliance (T3) | repository (T1) | `commit_compliance_recheck(...)` 组合方法 | 单锁/单 session 原子完成 append+快照+review+清标记 | 无嵌套锁 | recheck 重复调用产生新快照行 + review 覆盖 current |
| domain/revision (T4) | repository (T1) | `update_task(needs_review=..., compliance_review=...)` 单次调用 | 同一 update_task 内原子（满足「同一事务」） | 与现状一致 | 仅 current→stale，幂等 |
| tasks_v1 export (T5) | repository (T1) | `get_task`（读 review）只读 | 无写事务 | 无锁 | 只读幂等 |
| compliance_v1 recheck (T3) | domain/compliance (T3) | 同文件调用 | 409 时零写入，成功时单次 commit | 无嵌套 | 重复 recheck 覆盖 current |

开放决策（已定案）：
1. 存储选 task.compliance_review_json 列（理由见 R1），快照表加 checks_json 承载历史核验。
2. 核验只在初次生成与 recheck 两个入口写 current；重试路径的 compliance 段重算不做三检查（轻量风险行），前三段被重算时置 stale 引导 recheck。
3. v1 任务详情 compliance_review 返回 JSON null（响应模型 optional 字段，对前端 optional 类型等价于缺键）。
4. v2 当前版导出门槛顺序：review 门槛 → 红黄门槛；versions 分支不校验 state（历史版按快照）。
5. 409 错误码 COMPLIANCE_RECHECK_CONFLICT（核验期间版本变化，零写入）。