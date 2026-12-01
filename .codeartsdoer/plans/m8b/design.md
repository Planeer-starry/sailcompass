# 1. Requirements

## 1.1 Requirement Areas

### R1: 按失败段恢复重试
- When 客户端调用 `POST /api/v1/tasks/{task_id}/retry` 且未传 `from_stage`，the 服务端 shall 从任务记录里的失败段（`failed_stage`，缺失时回退任务的 `stage`）恢复，而不是永远从首段重跑。
- When 客户端传入合法的 `from_stage`（`insight|listing|compliance|quality`），the 服务端 shall 从该段开始向后执行，且复用该段之前已完成的前置结果，不再重新生成。
- While 重跑后续段，the 服务端 shall 保留此前段落的正文（`result`）、版本历史（`revisions` / `current_versions`）、追问记录（`chat_message`）与生成时间（`section_times`）不变。

### R2: 前置缺失与非法输入
- If 起始段所需的前置结果缺失（例如 `from_stage=compliance` 但 `listing` 尚未生成），the 服务端 shall 返回 409，错误码 `MISSING_PREREQUISITE`，message 可直接展示。
- If `from_stage` 不在四个段落内，the 服务端 shall 返回 400，错误码 `VALIDATION_ERROR`，`details.field = "from_stage"`。

### R3: 演示与真实共用恢复规则
- The 演示模式（`X-Force-Mode: demo` 或文本模型未配置）与真实模式 shall 共用同一套起始段定位、前置校验、保留前置结果与失败段记录规则。
- When 任一段执行失败，the 服务端 shall 记录 `status="failed"`、`error` 与失败段 `failed_stage`，并保留此前已完成段落的结果。

### R4: 并发重复重试只启动一次
- While 同一任务已有一次重跑在执行，when 再次收到该任务的重试请求，the 服务端 shall 通过进程内锁/标记拒绝第二次启动，返回 409 `RETRY_IN_PROGRESS`（不依赖前端防抖）。
- When 一次重跑结束（成功或失败），the 服务端 shall 释放该任务的重跑标记，允许后续再次重试。

### R5: 进度推送兼容
- The 服务端 shall 继续通过既有 `GET /api/v1/tasks/{task_id}/stream` 报送 `status` / `section` / `done` 事件，事件格式不得改动。
- When 恢复完成某段，the stream shall 能观察到该段落的内容并推送对应的 `section` 完成事件。

### R6: 回归与验收证据
- 既有 283 个后端测试 shall 全部通过。
- The 变更 shall 新增 ≥8 个后端用例，覆盖四阶段失败恢复、前置缺失、非法起始段、并发重复点击、stream 事件与演示/真实共用规则。
- 验收结果 shall 记录在 `docs/codearts-log/M8b-2026-12-01.md`。
- 前端 shall 不改动（已有重试按钮）。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 恢复执行逻辑集中在 `backend/app/domain/pipeline.py`：`run_pipeline` 与 `run_demo_pipeline` 增加 `from_stage` 参数，只执行起始段及其后的段落，前置段只读复用；失败时写入 `failed_stage`；提供 `check_prerequisites` 供 HTTP 层同步前置校验。
- `failed_stage` 作为任务附加状态存放：`update_task(task_id, failed_stage=...)` 在 Memory 实现写入 `task["result"]`、Sql 实现写入 `meta_result`；经 `get_task()["result"]` 可读，不新增数据库列、不改 SQLModel。
- HTTP 层 `backend/app/api/v1/tasks_v1.py` 的 retry 端点负责：起始段解析、非法值 400、前置缺失 409、进程内并发标记、调度后台执行。请求模型 `RetryRequest` 仅更新注释。
- `backend/app/api/v1/stream.py` 不改：其轮询 `get_task()` 的 `result` 推送 section 事件，恢复后自动反映新结果。
- 演示/真实共用同一 `start` 定位与前置校验逻辑，只在“调用哪个执行体”上分流（`run_demo_pipeline` vs `run_pipeline`）。
- 并发控制为**进程内**标记（`threading.Lock` + `set`）；多进程部署的外部分布式锁不在本里程碑范围（在 §2.3 记录为开放决策）。
- 不在范围：前端改动、`/stream` 事件格式变更、P0 导出按版本核对、新增数据库列/迁移。

## 2.2 Interface Contracts

### C-RETRY-PIPELINE@1: 分段恢复执行
- Provider / Consumers: `backend/app/domain/pipeline.py` → `backend/app/api/v1/tasks_v1.py`、后端测试; Requirements: R1, R2, R3
- Public surface（module `app.domain.pipeline`）:
  - `PIPELINE_STAGES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")`
  - `STAGE_PREREQUISITES: dict[str, tuple[str, ...]] = {"insight": (), "listing": ("insight",), "compliance": ("listing",), "quality": ("insight", "listing", "compliance")}`
  - `class MissingPrerequisiteError(RuntimeError)`：`__init__(self, stage: str, missing: tuple[str, ...])`，属性 `stage: str`、`missing: tuple[str, ...]`；`str(exc)` 为可展示中文，形如 `缺少「compliance」的前置段落：listing；请先生成前置段落后再重试`
  - `def has_result(task: dict, section: str) -> bool`：`value=(task.get("result") or {}).get(section)`；`str` 去空白后非空、`list`/`dict` 非空、其它非 `None` 为 True
  - `def check_prerequisites(task: dict, start_stage: str) -> None`：遍历 `STAGE_PREREQUISITES.get(start_stage, ())`，任一 `not has_result(...)` 则 `raise MissingPrerequisiteError(start_stage, missing)`；未知 `start_stage` 视为无前置、不抛
  - `def run_pipeline(task_id: str, info: dict, cfg=None, from_stage: str = "insight") -> None`
  - `def run_demo_pipeline(task_id: str, from_stage: str = "insight") -> None`
- 执行语义（两个 run 函数一致）:
  - `start = from_stage if from_stage in PIPELINE_STAGES else PIPELINE_STAGES[0]`；`start_idx = PIPELINE_STAGES.index(start)`
  - 读取 `task = task_manager.get_task(task_id) or {}`；先 `check_prerequisites(task, start)`。若抛 `MissingPrerequisiteError`：`update_task(task_id, status="failed", error=str(exc), failed_stage=start)` 后 return（不向上抛，后台执行体不得抛 500）
  - 对每个 stage 索引 `i`：`i < start_idx` 时**只读** `task["result"]` 中的前置值，禁止对该段调用 `update_task(stage=...)` / `append_result` / `add_revision` / `set_current_version` / `set_section_time`；`i >= start_idx` 时执行并写入：`update_task(task_id, stage=stage, progress=i+1)` → 生成 → `append_result` → `set_section_time(stage)` → `set_current_version(stage, 1)` → `add_revision(stage, content, "首次直出", version=1)`
  - `insight` 执行 `market_insight(info, cfg=cfg)`；`listing` 执行 `localize_listing(info, insight, cfg=cfg)` 并用 `tools.check_text(listing, info.get("platform",""))` 得 `word_result`；`compliance` 执行 `compliance_check(info, listing, cfg=cfg, word_result=word_result)`；`quality` 执行 `quality_check(info, insight, listing, rows, cfg=cfg)`
  - 起始段为 `compliance` 时，`word_result` 由复用到的 `listing` 现算（纯工具，不调模型）；起始段为 `quality` 时，`rows` 复用 `task["result"]["compliance"]`，`insight`/`listing` 复用 `task["result"]`
  - 全部完成：`update_task(task_id, status="done", stage="", progress=4)`
  - 任一执行段异常：`update_task(task_id, status="failed", error=str(exc), failed_stage=<当前执行 stage>)` 后 return（不抛）
  - `run_demo_pipeline` 用 `build_demo_result(info)` 一次性得到四段数据，仅写入 `i >= start_idx` 的段；`set_llm_context` 不设置（演示不写 llm_call）
- 兼容：默认参数保持既有 `run_pipeline(task_id, info, cfg)`、`run_demo_pipeline(task_id)` 的“从 insight 全量执行”行为不变。
- Ownership: 仅 `backend/app/domain/pipeline.py`。

### C-RETRY-API@1: 重试端点与并发控制
- Provider / Consumers: `backend/app/api/v1/tasks_v1.py` → 前端重试按钮（既有）、后端测试; Requirements: R1, R2, R3, R4
- Public surface（module `app.api.v1.tasks_v1`）:
  - `RETRY_STAGES: tuple[str, ...] = ("insight", "listing", "compliance", "quality")`
  - `def try_begin_retry(task_id: str) -> bool`：模块级 `_retry_guard = threading.Lock()` 保护 `_retry_inflight: set[str]`；已存在返回 `False`，否则加入并返回 `True`（原子 check-and-set）
  - `def end_retry(task_id: str) -> None`：加锁 `discard(task_id)`
  - `POST /api/v1/tasks/{task_id}/retry`，body 复用 `app.api.v1.schemas.RetryRequest`（`from_stage: str | None = None`）
- 端点判定顺序（全部 `raise ApiError`）:
  1. `task = get_repository().get_task(task_id)`；`None` → `ApiError("NOT_FOUND", "任务不存在", 404)`
  2. `requested = (req.from_stage or "").strip()`；`requested` 非空且不在 `RETRY_STAGES` → `ApiError("VALIDATION_ERROR", f"不支持的起始段：{requested}", 400, {"field": "from_stage"})`
  3. `start = requested or str((task.get("result") or {}).get("failed_stage") or "").strip() or str(task.get("stage") or "").strip() or "insight"`；若 `start not in RETRY_STAGES` 则回退 `"insight"`
  4. `if not try_begin_retry(task_id)` → `ApiError("RETRY_IN_PROGRESS", "该任务正在重跑，请稍后再试", 409)`
  5. `try: check_prerequisites(task, start)`；`except MissingPrerequisiteError as exc:` 先 `end_retry(task_id)`，再 `raise ApiError("MISSING_PREREQUISITE", str(exc), 409, {"stage": exc.stage, "missing": list(exc.missing)})`
  6. `get_repository().update_task(task_id, status="running", error="", failed_stage="")`
  7. `forced = force_demo(request)`；`cfg = llm_config.resolve_llm_config(request)`；`info = task.get("info") or {}`
  8. `background_tasks.add_task(_run_retry, task_id, info, start, forced, cfg, agent_cfg(cfg))`
  9. `return {"task": _task_brief(task_id, get_repository().get_task(task_id)), "from_stage": start}`
  - `def _run_retry(task_id: str, info: dict, start: str, forced: bool, cfg: dict, cfg_for_agent) -> None`：`try:` `forced or not llm_config.text_ready(cfg)` 时 `run_demo_pipeline(task_id, from_stage=start)`，否则 `run_pipeline(task_id, info, cfg=cfg_for_agent, from_stage=start)`；`finally: end_retry(task_id)`
- 并发/幂等语义：同一 `task_id` 在任一时刻最多一个重跑；首请求后台执行期间到达的第二请求 → 409 `RETRY_IN_PROGRESS`；`_run_retry` 的 `finally` 释放标记，故执行结束（含失败）后可再次重试。标记不落库，进程重启即清空。
- Failure semantics：前置缺失与非法值均在**启动前**同步返回（409/400），不会启动后台任务；一旦启动，段级失败由 pipeline 记入 `status="failed"` + `failed_stage`，不向 HTTP 抛 500。
- Ownership: `backend/app/api/v1/tasks_v1.py`、`backend/app/api/v1/schemas.py`（仅改 `RetryRequest` docstring）。
### C-STREAM@1: 进度流复用（无代码改动）
- Provider / Consumers: `backend/app/api/v1/stream.py`（不改）→ 前端（既有）; Requirements: R5
- 事件契约保持：`event: status`（`{status, stage, progress}`）、`event: section`（`{section, chars}`）、`event: done`（`{status, error}`）；轮询间隔 0.3s、心跳 15s、总超时 600s 均不变。
- 恢复语义：新一轮 stream 连接初始 `sent_sections` 为空，读取 `get_task()["result"]`，对已有内容的段落（含保留的前置段与重跑段）推送 `section` 事件，任务结束推 `done`。
- Ownership: 无（禁止修改 `stream.py`）。

### C-M8B-TESTS@1: 新增验收用例
- Provider / Consumers: `backend/tests/api/test_v1_m8b.py` → 验收证据; Requirements: R1–R5
- 约定：默认用既有 `client` fixture（演示头）；“真实模式”用例用请求头 `{"X-Force-Mode": "", "X-LLM-Base-Url": "https://llm.invalid/v1", "X-LLM-Key": "k", "X-LLM-Model": "m"}` 使 `text_ready` 为真，并 `monkeypatch.setattr(app.domain.pipeline, "market_insight"|"localize_listing"|"compliance_check"|"quality_check", stub)` 控制成功/抛错，全程不访问真实模型。
- 覆盖清单（≥8 条，可再拆分）：
  1. 缺省无 `from_stage`：任务 `result.failed_stage="listing"` 时，retry 响应 `from_stage=="listing"`；
  2. `insight` 失败后 retry：只重生成 insight，其余三段内容与失败前一致；
  3. `listing` 失败后 retry：`insight` 的正文/`current_versions`/`section_times`/`revisions` 不变，listing 起重生成；
  4. `compliance` 失败后 retry：insight/listing 不变；
  5. `quality` 失败后 retry：前三段不变；
  6. 前置缺失：先创建/清空使 `listing` 未生成，`from_stage=quality` → 409 `MISSING_PREREQUISITE` 且 `details.missing` 含未生成的段；
  7. 非法 `from_stage="translate"` → 400 `VALIDATION_ERROR` 且 `details.field=="from_stage"`；
  8. 并发：`try_begin_retry(tid)` 首次 True、二次 False，`end_retry(tid)` 后再次 True；并预占标记后 POST retry → 409 `RETRY_IN_PROGRESS`；
  9. stream：恢复完成后逐条消费 `stream._event_stream(tid)`，存在 `section` 事件覆盖起始段且最终 `done` 事件；
  10. 演示模式共用：`run_demo_pipeline`/retry（demo 头）从 `from_stage=listing` 恢复，`insight` 内容与版本不变；
  11. 既有 `tests/api/test_v1_endpoints.py::test_v1_retry` 回归通过。
- Ownership: `backend/tests/api/test_v1_m8b.py`（如需纯函数用例可加 `backend/tests/unit/test_pipeline_retry.py`，同属本任务）。

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| `api/v1/tasks_v1.py::retry_task_v1` | `storage.repository.get_task` | `get_task(task_id)` | 只读短会话 | 无锁 | 只读、幂等 |
| `api/v1/tasks_v1.py::retry_task_v1` | `tasks_v1.try_begin_retry` | `try_begin_retry(task_id)` | 内存原子 check-and-set（`_retry_guard`） | 仅 `_retry_guard` 一把进程内锁 | 非幂等守卫：首次 True、并发/重复 False |
| `api/v1/tasks_v1.py::retry_task_v1` | `domain.pipeline.check_prerequisites` | `check_prerequisites(task, start)` | 纯读、无事务 | 无锁 | 纯函数、幂等 |
| `api/v1/tasks_v1.py::retry_task_v1` | `storage.repository.update_task` | `update_task(status="running", error="", failed_stage="")` | 单次写事务（每仓储方法独立提交） | 无 | 覆盖写，重复设置等价 |
| `api/v1/tasks_v1.py::_run_retry`（后台） | `domain.pipeline.run_pipeline` / `run_demo_pipeline` | `run_pipeline(..., from_stage=start)` / `run_demo_pipeline(..., from_stage=start)` | 每段 `append_result`/`set_section_time`/`add_revision` 各自短事务；段间非原子 | 无业务锁；仅重跑标记（已在本流程持有） | 重跑段覆盖同段 `result` 与 `version=1` revision；前置段零写入 |
| `domain.pipeline.run_pipeline` | `storage.repository.update_task` | `update_task(task_id, stage=..., failed_stage=<stage>)` | 单次写事务 | 无 | 覆盖写 |
| 前端（既有） | `GET /api/v1/tasks/{task_id}/stream` | SSE `status/section/done` | 只读轮询 | 无锁 | 只读、可重连 |

Open decisions（已定）：

- 并发保护采用**进程内** `threading.Lock + set` 标记；多进程/多实例部署需外部（Redis/DB）锁，属于后续部署议题，不在本里程碑。
- `failed_stage` 以任务附加状态存放（Memory→`result`，Sql→`meta_result`），不新增数据库列，避免迁移；`get_task()["result"]` 统一可读。
- 起始段是 `compliance` 时 `word_result` 由既有 `listing` 现算（纯本地工具，不调模型），保证不重跑 listing 也能做合规体检。
- 重跑段复用既有 `version=1` 覆盖语义（与旧“从首段重跑”一致）；前置段版本/时间/正文一律不写。