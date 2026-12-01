# M8b 任务计划

## T1: 流水线按失败段恢复

- **Objective**: 让 `run_pipeline` 与 `run_demo_pipeline` 支持从指定起始段恢复，前置段只读复用，并提供前置校验异常与失败段记录。
- **Requirements**: R1, R2, R3, R5
- **Write set**: `backend/app/domain/pipeline.py`
- **Provides**: C-RETRY-PIPELINE@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: `app.domain.pipeline` 的 `PIPELINE_STAGES`、`STAGE_PREREQUISITES`、`MissingPrerequisiteError`、`has_result`、`check_prerequisites`，以及带 `from_stage` 参数的 `run_pipeline` / `run_demo_pipeline`；失败时经 `update_task(..., failed_stage=<stage>)` 记录失败段，前置段零写入。

## T2: 重试端点与并发控制

- **Objective**: 重写 retry 端点，按失败段/显式起始段恢复，前置缺失 409、非法段 400，并用进程内标记保证同一任务只启动一次重跑。
- **Requirements**: R1, R2, R3, R4
- **Write set**: `backend/app/api/v1/tasks_v1.py`, `backend/app/api/v1/schemas.py`
- **Provides**: C-RETRY-API@1 (design.md §2.2)
- **Consumes**: C-RETRY-PIPELINE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `app.api.v1.tasks_v1` 的 `RETRY_STAGES`、`try_begin_retry`、`end_retry`、`_run_retry`，以及改造后的 `POST /api/v1/tasks/{task_id}/retry`（起始段解析、400/409、调度后台、响应含 `from_stage`）；`schemas.RetryRequest` 注释更新。

## T3: 重试恢复验收用例

- **Objective**: 按 C-M8B-TESTS@1 覆盖四阶段恢复、前置缺失、非法段、并发、stream 与演示/真实共用规则，新增 ≥8 个用例。
- **Requirements**: R1, R2, R3, R4, R5, R6
- **Write set**: `backend/tests/api/test_v1_m8b.py`, `backend/tests/unit/test_pipeline_retry.py`
- **Provides**: C-M8B-TESTS@1 (design.md §2.2)
- **Consumes**: C-RETRY-PIPELINE@1, C-RETRY-API@1, C-STREAM@1 (design.md §2.2)
- **Blocked by**: T1, T2 (evidence: 用例需导入并调用 `app.domain.pipeline.check_prerequisites`/`run_pipeline`/`run_demo_pipeline` 与 `app.api.v1.tasks_v1.try_begin_retry`/`end_retry`/retry 端点真实符号，并执行 `python -m pytest` 验证，这些符号在 T1/T2 完成前不存在)
- **Deliverable**: `backend/tests/api/test_v1_m8b.py`（及可选 `backend/tests/unit/test_pipeline_retry.py`），覆盖 C-M8B-TESTS@1 列出的 11 个场景。