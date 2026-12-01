# M8c 任务计划

## T1: 合规快照表与仓储读写

- **Objective**: 新增 `ComplianceSnapshot` 表，并在 Memory/Sql 两种仓储实现中提供快照只增写入、按版本组合查询与按版本取正文的能力。
- **Requirements**: R1, R2, R4
- **Write set**: `backend/app/storage/models.py`, `backend/app/storage/repository.py`
- **Provides**: C-SNAPSHOT-STORE@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: `app.storage.models.ComplianceSnapshot`；`app.storage.repository` 的 `add_compliance_snapshot`、`list_compliance_snapshots`、`get_compliance_snapshot`、`get_section_content_by_version`（`TaskRepository` 协议 + `MemoryRepository` + `SqlRepository` 三处同步）。

## T2: 合规快照写入时机

- **Objective**: 在四段流水线写 compliance 段后与合规重跑后，写入当前版本组合的合规快照。
- **Requirements**: R1
- **Write set**: `backend/app/domain/pipeline.py`, `backend/app/domain/compliance.py`
- **Provides**: C-SNAPSHOT-WRITE@1 (design.md §2.2)
- **Consumes**: C-SNAPSHOT-STORE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `run_pipeline`、`run_demo_pipeline` 在 compliance 写入完成后调用 `get_repository().add_compliance_snapshot(task_id, {四段当前版本}, get_compliance_rows(task_id))`；`recheck_compliance_business` 在合规行落库后写新快照。

## T3: 按版本导出与校验

- **Objective**: 为导出请求增加可选 `versions`，按版本取正文并用匹配快照校验 pending，缺失/不存在/待处理返回明确业务错误，同时保持不传 versions 的旧行为不变。
- **Requirements**: R2, R3, R4, R5
- **Write set**: `backend/app/api/v1/tasks_v1.py`, `backend/app/api/v1/schemas.py`
- **Provides**: C-EXPORT-VERSIONS@1 (design.md §2.2)
- **Consumes**: C-SNAPSHOT-STORE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `schemas.ExportRequest.versions`；`export_task_v1` 的按版本分支（`VERSION_NOT_FOUND` / `MISSING_COMPLIANCE_SNAPSHOT` / `COMPLIANCE_PENDING` 及 `_pending_from_rows`），以及不传 versions 时与旧实现逐字节一致的分支。

## T4: 快照与按版本导出验收用例

- **Objective**: 按 C-M8C-TESTS@1 覆盖 7 类验收场景与仓储/pipeline 快照单元，确保既有 316 测试不回归。
- **Requirements**: R1, R2, R3, R4, R6
- **Write set**: `backend/tests/api/test_v1_m8c.py`, `backend/tests/unit/test_compliance_snapshot.py`
- **Provides**: C-M8C-TESTS@1 (design.md §2.2)
- **Consumes**: C-SNAPSHOT-STORE@1, C-SNAPSHOT-WRITE@1, C-EXPORT-VERSIONS@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3 (evidence: 用例需导入并调用 `app.storage.repository.add_compliance_snapshot/get_compliance_snapshot/get_section_content_by_version`、`run_pipeline`/`recheck_compliance_business` 写快照逻辑与 `export_task_v1` 端点真实符号，并执行 `python -m pytest` 验证，这些在 T1/T2/T3 完成前不存在)
- **Deliverable**: `backend/tests/api/test_v1_m8c.py` 与 `backend/tests/unit/test_compliance_snapshot.py`，覆盖 C-M8C-TESTS@1 列出的 10 组场景（7 类验收 + 非法输入 + 仓储单元 + pipeline/recheck 写快照）。