# 1. Requirements

## 1.1 Requirement Areas

### R1: 合规快照的生成与不可变存储
- The 系统 shall 以不可变（只增不改）方式持久化合规快照：每次合规生成/重跑时写入一条 `ComplianceSnapshot`，记录当时的各段版本号与合规行完整副本。
- When 四段流水线（真实或演示）写入 `compliance` 段成功，the 系统 shall 为当前任务写入一条合规快照。
- When 执行合规重跑（recheck），the 系统 shall 在更新合规行后写入一条新快照。

### R2: 按版本导出（新客户端）
- When 导出请求携带 `versions`（如 `{"listing": 2}`），the 服务端 shall 按 `task_id + section + version` 取正文，并找到与该版本组合匹配的最新合规快照，用快照的合规行计算红黄待处理。
- The 导出的正文与用于校验的合规快照 shall 来自同一次校验的同一组段版本，未在 `versions` 中指定的段使用其当前版本。
- If 所选版本在任务中不存在或不属于该任务，the 服务端 shall 返回 `VERSION_NOT_FOUND`（422），并在 `details` 指明 `section` 与 `version`。
- If 该版本组合缺少合规快照，the 服务端 shall 返回 `MISSING_COMPLIANCE_SNAPSHOT`（422），message 提示恢复该版本并重跑合规。
- If 快照中存在红黄且待处理的条目，the 服务端 shall 返回 `COMPLIANCE_PENDING`（422），`details.pending` 为待处理数。

### R3: 旧客户端行为完全不变
- When 导出请求不携带 `versions`（或为空），the 服务端 shall 保持现有行为：用当前版正文与当前 `compliance_rows` 计算 pending，拦截/导出逻辑与改动前完全一致。

### R4: 兼容与安全
- The 新增表 shall 兼容老数据：老任务无快照，导出历史版时返回 `MISSING_COMPLIANCE_SNAPSHOT`（预期行为）。
- The 服务端 shall 拒绝导出属于其他任务的版本正文。
- The 所有错误 shall 走统一错误模型（`{"error": {"code", "message", "details"}}`）。
- The `versions` 中的非法段名或非法版本值 shall 返回 400 `VALIDATION_ERROR`。

### R5: 前端与事件不变
- The 前端 shall 不改动（`ExportDialog` 后续接入 `versions`）。
- The 既有导出格式（docx/pdf/md）shall 保持支持。

### R6: 回归与验收证据
- 既有 316 个后端测试 shall 全部通过。
- The 变更 shall 新增覆盖下列 7 类场景的用例，且新增测试文件纳入回归。
- The OpenAPI 导出 shall 包含新的 `ExportRequest.versions` 字段。
- 验收结果 shall 记录在 `docs/codearts-log/M8c-2026-12-01.md`。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 新增表 `ComplianceSnapshot`（`backend/app/storage/models.py`），由 `backend/app/storage/repository.py` 的 Memory / Sql 两种实现共同支持只增写与按版本组合查询。
- 快照写入时机放在 `backend/app/domain/pipeline.py`（四段流水线写 `compliance` 后）与 `backend/app/domain/compliance.py`（`recheck_compliance_business` 重算后）；两者通过 `get_repository()` 调用 `add_compliance_snapshot`。
- 版本正文读取与快照查询作为仓储能力新增：`get_section_content_by_version`、`get_compliance_snapshot`、`list_compliance_snapshots`、`add_compliance_snapshot`。
- 导出按版本逻辑集中在 `backend/app/api/v1/tasks_v1.py::export_task_v1`；请求模型 `ExportRequest` 在 `backend/app/api/v1/schemas.py` 增加 `versions: dict[str, int] = {}`。
- 版本匹配语义（唯一决策）：`effective_versions = {sec: versions.get(sec) or repo.get_current_version(task_id, sec) for sec in ("insight","listing","compliance","quality")}`；快照匹配要求其 `section_versions` 与 `effective_versions` 完全相等，保证正文与快照来自同一次校验。导出结果正文 = 当前四段为基础，用 `versions` 指定段的历史正文覆盖。
- 不在范围：前端改动、旧 `contents` 语义改变（旧客户端不传 `versions` 时 `contents` 行为完全保留）、快照清理/压缩策略、数据库迁移工具（新表由 `create_all` 建立）。

## 2.2 Interface Contracts

### C-SNAPSHOT-STORE@1: 合规快照表与仓储
- Provider / Consumers: `backend/app/storage/models.py` + `backend/app/storage/repository.py` → `backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py`、`backend/app/api/v1/tasks_v1.py`、后端测试; Requirements: R1, R2, R4
- Public surface（`app.storage.models`）:
  - `class ComplianceSnapshot(SQLModel, table=True)`：`__tablename__ = "compliance_snapshot"`；字段
    - `id: Optional[int] = Field(default=None, primary_key=True)`
    - `task_id: str = Field(index=True)`
    - `section_versions: dict = Field(default_factory=dict, sa_column=Column(JSON))`
    - `rows: list = Field(default_factory=list, sa_column=Column(JSON))`
    - `created_at: float = 0.0`
- Public surface（`app.storage.repository`，`TaskRepository` / `MemoryRepository` / `SqlRepository` 三方同步新增）:
  - `def add_compliance_snapshot(self, task_id: str, section_versions: dict, rows: list) -> int`：`created_at=time.time()`；深拷贝入参；`section_versions` 值统一 `int`；`rows` 原样深拷贝（每行至少含 `item`、`risk_level`、`basis`、`action`、`need_verify`、`action_status`、`row_key`）。返回新快照 id（Memory 用自增 `_snapshot_seq`，Sql 用自增主键）。只增不改；任务不存在时仍允许写入（不加外键约束），但正常调用方保证任务存在。
  - `def list_compliance_snapshots(self, task_id: str) -> list[dict]`：返回该任务全部快照，按 `created_at` 升序；每项 `{"id": int, "task_id": str, "section_versions": dict, "rows": list, "created_at": float}`。
  - `def get_compliance_snapshot(self, task_id: str, versions: dict) -> Optional[dict]`：候选 = 该任务快照中 `{k:int(v) for k,v in snap["section_versions"].items()} == {k:int(v) for k,v in versions.items()}` 成立者；无候选返回 `None`；否则返回 `created_at` 最大者（并列取 `id` 最大）。返回结构同 `list_compliance_snapshots` 的单项。
  - `def get_section_content_by_version(self, task_id: str, section: str, version: int) -> Optional[str]`：在 `SectionRevision`（Memory 为 `task["revisions"][section]`）中查找 `task_id`、`section`、`version` 完全相等者，返回其 `content`；找不到返回 `None`。**绝不**跨任务命中。
- Failure semantics: 只读方法在任务不存在时返回 `None` / 空列表；写入方法不吞异常。
- Ownership: 仅 `backend/app/storage/models.py`、`backend/app/storage/repository.py`。

### C-SNAPSHOT-WRITE@1: 快照写入时机
- Provider / Consumers: `backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py` → 仓储 `add_compliance_snapshot`; Requirements: R1
- 写入约定（两处一致）:
  - `section_versions = {sec: repo.get_current_version(task_id, sec) for sec in ("insight", "listing", "compliance", "quality")}`
  - `rows = repo.get_compliance_rows(task_id)`（含 `row_key` 与 `action_status`）
  - 调用 `repo.add_compliance_snapshot(task_id, section_versions, rows)`；`repo = get_repository()`
- 触发点:
  - `pipeline.run_pipeline`：`compliance` 分支中，**在** `append_result(compliance=..., compliance_raw=...)`、`set_section_time`、`set_current_version(compliance,1)`、`add_revision` 全部完成**之后**调用。
  - `pipeline.run_demo_pipeline`：`steps` 中 `compliance` 段写入（append_result/set_section_time/set_current_version/add_revision）完成后调用。
  - `compliance.recheck_compliance_business`：在 `repo.append_result(compliance=final_rows, compliance_raw=raw)` 与 `repo.set_section_time` 之后调用。
- 副作用语义：每条快照对应一次合规结果落库；重跑追加新快照，旧快照保留（不可变）。快照写入异常向上抛出（由 pipeline 的失败分支记录为任务失败；recheck 由调用方处理）。
- Ownership: `backend/app/domain/pipeline.py`、`backend/app/domain/compliance.py`。

### C-EXPORT-VERSIONS@1: 按版本导出
- Provider / Consumers: `backend/app/api/v1/tasks_v1.py` + `backend/app/api/v1/schemas.py` → 前端 `ExportDialog`（后续接入）、后端测试; Requirements: R2, R3, R4, R5
- Public surface（`app.api.v1.schemas`）:
  - `class ExportRequest(BaseModel)` 增加字段 `versions: dict[str, int] = {}`（保留 `format`、`sections`、`contents`）。
- Public surface（`app.api.v1.tasks_v1`）:
  - 模块常量 `PENDING_STATUSES` 复用 `app.storage.repository.PENDING_STATUS`、`RISKY_LEVELS`（从仓储导入，不重复定义）。
  - 辅助 `def _pending_from_rows(rows: list) -> int`：`sum(1 for r in rows if r.get("risk_level") in RISKY_LEVELS and (r.get("action_status") or PENDING_STATUS) == PENDING_STATUS)`。
- `POST /api/v1/tasks/{task_id}/export` 判定（`repo=get_repository()`；任务不存在 → 404 `NOT_FOUND`）:
  1. `versions_req = dict(req.versions or {})`
  2. 校验：对每个 `sec, ver`，`sec not in ALLOWED_SECTIONS` → `ApiError("VALIDATION_ERROR", f"不支持的段落：{sec}", 400, {"field": f"versions.{sec}"})`；`not isinstance(ver, int) or isinstance(ver, bool) or ver < 1` → `ApiError("VALIDATION_ERROR", f"段落 {sec} 的版本号非法", 400, {"field": f"versions.{sec}"})`
  3. **若 `versions_req` 为空（旧行为，完全不变）**：
     - `pending = repo.pending_compliance_count(task_id)`；`> 0` → `ApiError("COMPLIANCE_PENDING", f"还有 {pending} 项红黄风险待处理", 422, {"pending": pending})`
     - `result = dict(task.result)`；`req.contents` 覆盖 `ALLOWED_SECTIONS` 内的段；`picked` 同旧逻辑；按 `format` 导出（docx/pdf/md），行为与改动前逐字节一致。
  4. **若 `versions_req` 非空（新行为）**：
     - `historic: dict[str,str] = {}`；对每个 `sec, ver`：`content = repo.get_section_content_by_version(task_id, sec, ver)`；`None` → `ApiError("VERSION_NOT_FOUND", f"段落 {sec} 的版本 {ver} 不属于该任务或不存在", 422, {"section": sec, "version": ver})`；否则记入 `historic[sec]`。
     - `effective = {sec: int(versions_req.get(sec) or repo.get_current_version(task_id, sec)) for sec in ("insight","listing","compliance","quality")}`
     - `snap = repo.get_compliance_snapshot(task_id, effective)`；`None` → `ApiError("MISSING_COMPLIANCE_SNAPSHOT", "该版本缺少合规快照，请恢复该版本并重跑合规", 422, {"versions": effective})`
     - `pending = _pending_from_rows(snap["rows"])`；`> 0` → `ApiError("COMPLIANCE_PENDING", f"还有 {pending} 项红黄风险待处理", 422, {"pending": pending})`
     - `result = dict(task.result)`；`result.update(historic)`（仅覆盖 `versions` 指定段，其余段保持当前版）；**忽略 `req.contents`**（版本与快照优先，避免内容与快照脱节）；`picked` 同旧逻辑；按 `format` 导出。
  5. format 判定顺序与旧实现一致：`docx`→`pdf`→`md`，其余 → `ApiError("VALIDATION_ERROR", "不支持的导出格式", 400)`；导出器抛 `ValueError` → `ApiError("VALIDATION_ERROR", str(e), 400)`。
- Failure semantics: 所有校验与快照校验在生成文件前完成；不产生部分写入（导出只读）。`VERSION_NOT_FOUND`/`MISSING_COMPLIANCE_SNAPSHOT`/`COMPLIANCE_PENDING` 均为 422，`details` 携带前端所需字段。
- Ownership: `backend/app/api/v1/tasks_v1.py`、`backend/app/api/v1/schemas.py`。
### C-M8C-TESTS@1: 验收用例
- Provider / Consumers: `backend/tests/api/test_v1_m8c.py`、`backend/tests/unit/test_compliance_snapshot.py` → 验收证据; Requirements: R1–R4
- 构造约定：测试用`get_repository()` 在 Memory 后端直接搭建任务数据——`create_task` → `append_result(insight/listing/compliance/quality)` → 对每段 `add_revision(version=1)` + `set_current_version(sec,1)`；用 `add_compliance_snapshot(task_id, {"insight":1,"listing":1,"compliance":1,"quality":1}, rows)` 造历史快照；再 `add_revision("listing", content_b, version=2)` + `set_current_version("listing",2)` + `append_result(listing=content_b)` 造当前新版本。
- 覆盖清单（7 类 + 附加）:
  1. 当前版合规通过（当前 `compliance` 行 pending=0）但历史版快照 pending>0 → 导出 `versions={"listing":1}` → 422 `COMPLIANCE_PENDING`；
  2. 历史版无快照 → 422 `MISSING_COMPLIANCE_SNAPSHOT`，message 含「重跑合规」；
  3. `versions={"listing":99}` → 422 `VERSION_NOT_FOUND` 且 `details={"section":"listing","version":99}`；
  4. 版本属于其他任务（在另一 task 建 listing v1，本 task 查同版本）→ 422 `VERSION_NOT_FOUND`；
  5. 历史版成功导出（历史快照 pending=0）→ 200 且 `format="md"` 下载正文包含历史版内容、不包含当前新版内容；
  6. 快照含红黄待处理（pending>0）→ 422 `COMPLIANCE_PENDING` 且 `details.pending>0`；
  7. 旧客户端（不传 `versions`，走当前版）→ 与改动前一致：pending=0 时 200 且正文含当前版；pending>0 时 422 `COMPLIANCE_PENDING`；
  8. `versions` 非法段名 → 400 `VALIDATION_ERROR`；非法版本值（0 / 字符串）→ 400；
  9. 快照仓储单元：`add_compliance_snapshot` 只增、`list_compliance_snapshots` 升序、`get_compliance_snapshot` 精确匹配与取最新、`get_section_content_by_version` 跨任务不命中；
  10. pipeline 写 compliance 后确有快照（Memory 后端的 `list_compliance_snapshots` 非空、`section_versions` 正确）；recheck 后新增一条快照。
- Ownership: `backend/tests/api/test_v1_m8c.py`、`backend/tests/unit/test_compliance_snapshot.py`。

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| `domain/pipeline.py::run_pipeline`（compliance 分支） | `storage.repository.add_compliance_snapshot` | `add_compliance_snapshot(task_id, section_versions, rows)` | 独立写事务（append 一行，与段落写入同函数内顺序执行） | 无 | 追加式，非幂等（每次合规生成必记一行） |
| `domain/pipeline.py::run_demo_pipeline`（compliance 步） | 同上 | 同上 | 同上 | 无 | 同上 |
| `domain/compliance.py::recheck_compliance_business` | 同上 | 同上 | 同上（在 append_result/set_section_time 之后） | 无 | 同上 |
| `api/v1/tasks_v1.py::export_task_v1` | `storage.repository.get_section_content_by_version` | `get_section_content_by_version(task_id, section, version)` | 只读短会话 | 无 | 只读、幂等 |
| `api/v1/tasks_v1.py::export_task_v1` | `storage.repository.get_compliance_snapshot` | `get_compliance_snapshot(task_id, effective)` | 只读短会话 | 无 | 只读、幂等 |
| `api/v1/tasks_v1.py::export_task_v1` | `storage.repository.get_current_version` | `get_current_version(task_id, sec)`（四段） | 只读短会话 | 无 | 只读、幂等 |
| `api/v1/tasks_v1.py::export_task_v1` | `exporters.{docx,pdf,markdown}.build_report_*` | `build_report_*(result, info, picked)` | 纯内存生成，无事务 | 无 | 纯函数、幂等 |

Open decisions（已定）：

- 版本匹配采用 **effective_versions（四段完整）整字典相等**：未指定段用 `get_current_version` 当前版本，确保「正文与合规快照来自同一次校验」。仅指定 1 段时，其余段版本须恰为该快照中的版本，否则按缺快照处理。
- 传 `versions` 时忽略 `req.contents`（版本+快照优先），避免历史正文与快照脱节；不传 `versions` 时 `contents` 语义与旧实现逐字节一致。
- `VERSION_NOT_FOUND` 同时覆盖「版本不存在」与「版本属于其他任务」，message 统一为「不属于该任务或不存在」，从语义上拒绝跨任务导出。
- 快照 `rows` 直接存 `get_compliance_rows` 的完整行（含 `row_key`、`action_status`），导出时复用 `_pending_from_rows` 计算待处理数，规则与 `pending_compliance_count` 一致（`RISKY_LEVELS` + `PENDING_STATUS`）。
- 老数据无快照：历史版导出返回 `MISSING_COMPLIANCE_SNAPSHOT`（预期）；当前版旧客户端导出不受影响。