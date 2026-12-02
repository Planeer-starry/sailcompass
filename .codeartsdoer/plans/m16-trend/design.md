# 1. Requirements

## 1.1 Requirement Areas

### R1: 安装并提炼市场机会评分方法论
项目级安装两个真实 skill，并把方法论提炼为**运行时提示词**（运行时不读 `.codeartsdoer/skills`）。
- When 项目级 skill 安装完成，the system shall 在 `.codeartsdoer/skills/market-opportunity-scout/SKILL.md` 与 `.codeartsdoer/skills/agency-trend-researcher/SKILL.md` 各存在一份 SKILL.md。
- The system shall 提供运行时提示词文件 `backend/app/agents/prompts/opportunity_score.md`，内容包含五个评分维度（需求信号/竞争空间/可验证性/证据质量/风险可控）、1-5 打分规则、严格 JSON 输出格式与禁止项。
- If skill 安装连续失败 2 次，the system shall 如实报告失败原因，不编造安装结果；提示词文件仍按给定内容写入。

### R2: 任务完成时计算机会评分（只算一次）
- When a task 状态变为 done，the system shall 在 pipeline 末尾用文本模型对 insight 段 + info 评估市场机会，写入 task 表 `opportunity_score`（int 1-5）与 `opportunity_reason`（text）。
- The system shall 每个任务最多计算一次；trend 查询直接读库，不重复调用 LLM。
- If 模型不可用或输出解析失败，the system shall 将 `opportunity_score` 置 null（`opportunity_reason` 置空），且不阻塞任务完成。
- Where 演示流水线，the system shall 用确定性规则（insight 条目数 + 关键词命中）给分，并在 reason 中标注演示。

### R3: 重写市场机会指数聚合
- When 生成首页趋势，the system shall 以「当日已完成任务中 opportunity_score 非空的平均分 × 20」作为当日市场机会指数（百分制点数）。
- If 某自然日无评分数据，the system shall 令该日 value 为 null（缺测）；If 全部无评分，the system shall 返回空数组 `[]`。
- The system shall 保持 trend field 结构不变，label=「市场机会指数」、unit=「点」。
- Where 演示概览，the system shall 用**同一聚合公式**基于演示评分生成，不再使用随机公式。

### R4: 首页说明文案
- The frontend shall 仅在 demo/示例场景保留「市场机会指数示意」的「示意」。
- The frontend shall 在趋势图补充 tooltip 说明「按已完成报告的机会评分均值统计」。

### R5: 兼容与测试
- The system shall 不改变 openapi 中 trend 字段结构；task 响应可新增 `opportunity_score`。
- The system shall 保持现有 639 个测试全绿，并新增 ≥10 个用例覆盖评分入库、失败置空不阻塞、聚合公式、空/缺测、演示规则给分。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 运行时提示词：`backend/app/agents/prompts/opportunity_score.md`（由 `load_prompt("opportunity_score")` 读取，与生图 skill 一样运行时不读 skills 目录）。
- 评分引擎：
  - `backend/app/domain/opportunity.py`：纯规则 `demo_opportunity_score(insight)`（无 IO，无打印）。
  - `backend/app/agents/pipeline_agents.py`：`opportunity_score(insight, info, cfg)` 调文本模型 + 严格 JSON 解析，经 `agents/__init__.py` 导出。
- 存储：`task` 表新增两列 `opportunity_score`（INTEGER, nullable）、`opportunity_reason`（TEXT, default ""）；Memory / Sql 仓储 `get_task` / `update_task` 支持；`list_tasks` **保持不变**（有严格 `LIST_KEYS` 断言）；`db.init_db` 幂等补列。
- 完成期评分：`domain/pipeline.py` 的 `run_pipeline`（真实，用 cfg）与 `run_demo_pipeline`（规则）在 `status=done` 前计算并落库；失败只置空不阻塞。
- 趋势：`domain/dashboard.py` 的 `_build_trend` 重写为「均值×20」，`build_overview` 经 `get_task` 取 score，`demo_overview` 复用同一公式。
- Task 详情：`api/v1/tasks_v1.py` 详情响应新增 `opportunity_score`。
- 前端：`TrendChart.vue` 仅加 `title` tooltip，`DashboardOverview.vue` 保留「示意」（demo/示例），不改响应式骨架。
- 范围外：不改 `/stream` 事件格式；不改 openapi trend 结构；不做真实云部署。

## 2.2 Interface Contracts

### C-PROMPT@1: 运行时机会评分提示词
- Provider / Consumers: T1（写）/ T2 的 `load_prompt("opportunity_score")` 与所有 coder 测试读取；Requirements: R1
- Public surface: 文件 `backend/app/agents/prompts/opportunity_score.md`，`load_prompt("opportunity_score")` 直接读取其文本（不渲染 catalog 占位符）。同时 `.codeartsdoer/skills/market-opportunity-scout/SKILL.md`、`.codeartsdoer/skills/agency-trend-researcher/SKILL.md` 存在。
- Ownership: T1 写 `backend/app/agents/prompts/opportunity_score.md` 与 `.codeartsdoer/skills/**`；其他任务只读。
- Failure semantics: skill 安装失败重试 2 次后如实报告；提示词文件必须始终写入（用需求给定内容）。
- Interaction semantics / status: READY

### C-STORE@1: task 机会评分列与仓储读写
- Provider / Consumers: T2（provider）；T4 pipeline、T5 dashboard、T6 detail、T7 tests 为消费者；Requirements: R2, R3, R5
- Public surface（精确）:
  - `storage/models.py` `Task` 新增字段：`opportunity_score: Optional[int] = None`；`opportunity_reason: str = Field(default="", sa_column=Column(Text))`。
  - `repository.update_task(task_id, **kwargs)` 当 `kwargs` 含 `opportunity_score` / `opportunity_reason` 时，写入**专用列**（Memory 存顶层 task dict 键；Sql `setattr(Task, ...)` 后 `session.add`），**不得**落入 `result` / `meta_result`。
  - `repository.get_task(task_id)` 返回 dict 必含键 `"opportunity_score"`（int|None）与 `"opportunity_reason"`（str），缺省 `None` / `""`。Memory 与 Sql 两实现一致。
  - `repository.list_tasks(...)` **返回结构不变**（保持键集合 `{id,status,stage,progress,created,info,error,demo}`）。
  - `storage/db.py` `init_db` 对 `task` 表补齐两列（幂等，仿现有 `owner_id` 补列）：`ALTER TABLE task ADD COLUMN [IF NOT EXISTS] opportunity_score INTEGER`、`... opportunity_reason TEXT DEFAULT ''`。
- Ownership: T2 写 `backend/app/storage/models.py`、`backend/app/storage/repository.py`、`backend/app/storage/db.py`。
- Failure semantics: 新列缺省 None；旧库补列失败不影响其它列；读写对未知 task 静默。
- Interaction semantics / status: 覆盖写（last-write-wins），单次调用单事务；重复写入幂等（同值覆盖）。READY

### C-SCORE@2: 机会评分引擎（规则 + LLM）
- Provider / Consumers: T3（provider）；T4 pipeline、T5 dashboard、T7 tests 为消费者；Requirements: R2, R3
- Public surface（精确）:
  - `domain/opportunity.py::demo_opportunity_score(insight: str) -> dict`：纯函数，返回 `{"score": int(1..5), "reason": str, "demo": True}`。规则：统计以 `"- "` 开头的洞察条目数 `n` 与关键词命中数 `hits`；`score = clamp(1,5, 1 + (2 if n>=6 else 1 if n>=3 else 0) + min(2, hits//3))`；`reason` 形如 `"演示规则评分：洞察要点 {n} 条，关键词命中 {hits} 个"`。
  - `agents/pipeline_agents.py::opportunity_score(insight: str, info: dict, cfg=None) -> dict | None`：`system=load_prompt("opportunity_score")`；`user="===== 产品信息 =====\n"+build_info_text(info)+"\n\n===== 市场洞察 =====\n"+(insight or "")`；`raw=call_llm(system,user,temperature=0,cfg=cfg)`；严格解析 JSON 返回 `{"score": int(1..5), "reason": str, "dimensions": dict}`；解析失败返回 `None`；LLM 调用异常可向上抛出（由调用方捕获）。
  - `agents/__init__.py` 在 `__all__` 导出 `opportunity_score`。
- Ownership: T3 写 `backend/app/domain/opportunity.py`、`backend/app/agents/pipeline_agents.py`、`backend/app/agents/__init__.py`。
- Failure semantics: 解析失败→None；越界分数夹取到 1..5。
- Interaction semantics / status: 纯函数/无状态；READY

### C-PIPE@2: 完成期评分落库（只算一次、失败不阻塞）
- Provider / Consumers: T4（provider）；T7 tests 为消费者；Requirements: R2
- Public surface（精确）:
  - `run_pipeline(task_id, info, cfg=None, from_stage="insight")`：在设置 `status="done"` 之前，若当前任务 `opportunity_score` 仍为 None，则：
    - `try: scored = opportunity_score(insight, info, cfg=cfg) except Exception: scored = None`
    - `scored["score"]` 为 int → `update_task(task_id, opportunity_score=scored["score"], opportunity_reason=scored.get("reason",""))`
    - 否则 / 异常 → `update_task(task_id, opportunity_score=None, opportunity_reason="")`
    - **绝不因评分异常把最终状态改为 failed**；评分在 `status="done"` 之前完成，随后照常 `status="done"`。
  - `run_demo_pipeline(task_id, from_stage="insight")`：在 `status="done"` 之前，若 `opportunity_score` 为 None 则 `scored = demo_opportunity_score(data["insight"])`，`update_task(task_id, opportunity_score=scored["score"], opportunity_reason=scored["reason"])`。
  - 幂等：读取任务已有 `opportunity_score` 非 None 时跳过重算。
- Ownership: T4 写 `backend/app/domain/pipeline.py`（新增 import `from ..agents import opportunity_score` 与 `from .opportunity import demo_opportunity_score`）。
- Failure semantics: 异常被捕获；task 仍 done；无评分=null。
- Interaction semantics / status: 每次完成只写一次；READY

### C-TREND@2: 市场机会指数聚合
- Provider / Consumers: T5（provider）；T7 tests 为消费者；Requirements: R3
- Public surface（精确）:
  - `_build_trend(done_tasks: list[dict], days: int) -> list[dict]`：任务 dict 可含 `"created"`(float ts) 与 `"opportunity_score"`(int|None)。仅保留 int 且 1≤score≤5 者；按 `BUSINESS_TZ` 自然日分组；`day_count=days if days in (7,30,90) else 7`；对最近 `day_count` 天输出 `{"date": "YYYY-MM-DD", "value": round(mean(scores)*20) if scores else None}`；若**没有任何**有效评分 → 返回 `[]`。
  - `build_overview(days, user_id, repo)`：对每个 done task 调 `repo.get_task(task["id"])` 读取 `opportunity_score`，组装 `{"created":..., "opportunity_score":...}` 列表传给 `_build_trend`；响应 trend 仍为 `{"label":"市场机会指数","unit":"点","points":...}`。
  - `demo_overview(days)`：构造最近 `day_count` 天的演示已完成任务（`created` 为业务时区当日时间戳、`opportunity_score` 来自 `demo_opportunity_score(示例 insight)`），`points=_build_trend(该列表, days)`；metrics 结构保持原样。
  - 文档字符串写明：`市场机会指数：当日已完成任务的机会评分均值 × 20（百分制）；无数据为 null`。
- Ownership: T5 写 `backend/app/domain/dashboard.py`。
- Failure semantics: 无评分→null 或 []；不抛异常。
- Interaction semantics / status: 纯聚合读；READY

### C-DETAIL@1: 任务详情暴露评分
- Provider / Consumers: T6（provider）；R5
- Public surface: `GET /api/v1/tasks/{task_id}` 的 `task` 对象新增 `"opportunity_score": task.get("opportunity_score")`（int|None）。不改其它字段。
- Ownership: T6 写 `backend/app/api/v1/tasks_v1.py`。
- Failure semantics: 缺失→None。
- Interaction semantics / status: 只读；READY

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| run_pipeline (T4) | agents.opportunity_score (T3) | 同步函数调用 | 无共享事务（纯读 insight + 模型调用） | 无锁（单线程后台任务） | 已有 opportunity_score 非 None 则跳过 |
| run_pipeline / run_demo_pipeline (T4) | repository.update_task (T2) | 方法调用 | 每次调用单事务（Memory 直接改 dict；Sql 一 session 提交） | 无 | 覆盖写，同值幂等 |
| run_demo_pipeline (T4) | domain.opportunity.demo_opportunity_score (T3) | 纯函数 | 无事务 | 无 | 确定性纯函数 |
| build_overview (T5) | repository.get_task (T2) | 只读 | 只读 | 无 | 只读 |
| demo_overview (T5) | demo_opportunity_score + _build_trend | 纯函数 | 无 | 无 | 确定性 |
| get_task_v1 (T6) | repository.get_task (T2) | 只读 | 只读 | 无 | 只读 |

Open decisions（均已在契约中收敛为单一选项）：
- 评分为任务完成后一次性落库，trend 只读库，不重复调 LLM。
- 评分失败统一 `opportunity_score=None` + `opportunity_reason=""`，不阻塞完成。
- `list_tasks` 结构冻结，评分读取走 `get_task`。
- 趋势按 `created` 的业务时区自然日聚合（现有实现无完成时间列，沿用 created）。