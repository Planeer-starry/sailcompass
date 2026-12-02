# M16 · 市场机会指数 trend 重做

## T1: 安装市场机会评分 Skill 并写入运行时提示词

- **Objective**: 项目级安装两个真实 skill，并把机会评分方法论落成运行时提示词文件。
- **Requirements**: R1
- **Write set**: `backend/app/agents/prompts/opportunity_score.md`, `.codeartsdoer/skills/market-opportunity-scout/SKILL.md`, `.codeartsdoer/skills/agency-trend-researcher/SKILL.md`
- **Provides**: C-PROMPT@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: 执行 `npx skills add https://skills.rest/skill/market-opportunity-scout-labs21-dev --skill market-opportunity-scout -a codearts-agent` 与 `npx skills add https://skills.rest/skill/agency-trend-researcher-sammysparks000 --skill agency-trend-researcher -a codearts-agent`（失败重试 2 次），并在项目根写入 `backend/app/agents/prompts/opportunity_score.md`（含五维度、1-5 打分规则、严格 JSON 输出与禁止项）；产出真实安装输出供日志记录。

## T2: task 表新增机会评分列与仓储读写

- **Objective**: 为 task 增加 `opportunity_score`/`opportunity_reason` 专用列，Memory/Sql 仓储可读写，旧库幂等补列。
- **Requirements**: R2, R3, R5
- **Write set**: `backend/app/storage/models.py`, `backend/app/storage/repository.py`, `backend/app/storage/db.py`
- **Provides**: C-STORE@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: `Task` 模型新增 `opportunity_score`(Integer,nullable) 与 `opportunity_reason`(Text,default "")；`MemoryRepository`/`SqlRepository` 的 `get_task` 返回这两个键、`update_task` 将两者写入专用列而非 result；`db.init_db` 为旧 sqlite/postgres 幂等补列；`list_tasks` 返回结构不变。

## T3: 机会评分引擎（演示规则 + LLM）

- **Objective**: 提供确定性演示规则评分与文本模型评分函数。
- **Requirements**: R2, R3
- **Write set**: `backend/app/domain/opportunity.py`, `backend/app/agents/pipeline_agents.py`, `backend/app/agents/__init__.py`
- **Provides**: C-SCORE@2 (design.md §2.2)
- **Consumes**: C-PROMPT@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `domain.opportunity.demo_opportunity_score(insight)` 返回 `{score,reason,demo}`；`agents.pipeline_agents.opportunity_score(insight, info, cfg)` 读取提示词、调模型并严格解析 JSON，失败返回 None；`agents/__init__` 导出 `opportunity_score`。

## T4: pipeline 完成时计算并落库评分

- **Objective**: 真实/演示流水线在任务完成时计算一次机会评分并写库，失败不阻塞完成。
- **Requirements**: R2
- **Write set**: `backend/app/domain/pipeline.py`
- **Provides**: C-PIPE@2 (design.md §2.2)
- **Consumes**: C-STORE@1, C-SCORE@2 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `run_pipeline` 在 `status="done"` 前用 `opportunity_score(insight, info, cfg)` 计算并 `update_task` 写入，异常/None 置空且不改变 done；`run_demo_pipeline` 用 `demo_opportunity_score` 写入并在 reason 标注演示；已有非空评分时跳过。

## T5: 重写 _build_trend 与 demo_overview

- **Objective**: 以「当日已完成任务评分均值×20」重写市场机会指数聚合，演示概览复用同一公式。
- **Requirements**: R3
- **Write set**: `backend/app/domain/dashboard.py`
- **Provides**: C-TREND@2 (design.md §2.2)
- **Consumes**: C-STORE@1, C-SCORE@2 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `_build_trend` 仅统计非空评分、按业务时区自然日取均值×20、缺测日 None、全无评分返回 `[]`；`build_overview` 经 `get_task` 取 score 后聚合；`demo_overview` 基于演示评分用同一公式生成 points；TREND_LABEL/UNIT 与响应结构不变，docstring 写清定义。

## T6: 任务详情暴露 opportunity_score

- **Objective**: 任务详情响应新增 `opportunity_score` 字段。
- **Requirements**: R5
- **Write set**: `backend/app/api/v1/tasks_v1.py`
- **Provides**: C-DETAIL@1 (design.md §2.2)
- **Consumes**: C-STORE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `GET /api/v1/tasks/{task_id}` 的 `task` 对象新增 `opportunity_score`（取 `task.get("opportunity_score")`），其余字段与 openapi 结构不变。

## T7: 新增 M16 趋势与评分测试

- **Objective**: 为机会评分与市场机会指数聚合新增 ≥10 个测试用例。
- **Requirements**: R2, R3, R5
- **Write set**: `backend/tests/api/test_v1_m16_trend.py`
- **Provides**: none
- **Consumes**: C-STORE@1, C-SCORE@2, C-PIPE@2, C-TREND@2, C-DETAIL@1, C-PROMPT@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3, T4, T5, T6 (evidence: 用例需真实运行时——评分引擎/存储列/pipeline 落库/dashboard 聚合/详情响应/prompt 文件均须已实现才能断言)
- **Deliverable**: 新增测试文件覆盖：演示流水线 done 时写分（只算一次）、模型失败置空不阻塞、trend 均值×20（4/3/5 同日=80）、无评分日 null、全无评分空数组、演示规则给分范围 1-5、demo_overview 符合公式、详情响应含 opportunity_score。