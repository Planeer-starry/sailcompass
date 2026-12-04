# M24c 合规监测（Compliance Watch）与 Skill 生命周期

## 1. Requirements

### R1: 合规变化检查接口（4 端点）
系统提供合规来源变化的检查入口：查询检查状态、发起检查、轮询检查结果、应用候选更新。
- When 管理员 GET /api/v1/compliance/watch, the system shall 返回 `{can_scan, can_apply, latest}`，已有检查时 `latest` 为完整 Check 对象。
- When 管理员 POST /api/v1/compliance/watch/scans（body `{}`）, the system shall 返回 202 + `{"scan": Check}`；同项目已有 queued/running 检查时 shall 返回同一 Check（幂等）。
- When 管理员 GET /api/v1/compliance/watch/scans/{id}, the system shall 返回 `{"scan": Check}`；id 不存在 404 SCAN_NOT_FOUND。
- When 管理员 POST /api/v1/compliance/watch/scans/{id}/apply, the system shall 校验并事务式写入候选更新，返回写入后的 Check。
- If 未登录访问任一检查端点, the system shall 返回 401 AUTH_REQUIRED（失效会话 SESSION_EXPIRED）；If 已登录但非管理员, the system shall 返回 403 FORBIDDEN。
- Check 对象形状：`{id, status: queued|running|succeeded|failed, checked_at, warnings, changes[], skills[]}`；changes 元素 `{id, kind: certification|requirement, title, summary, market, effective_date, sources[]}`；skills 元素 `{skill_id, name, revision, summary, change_ids[], status: ready|review_required|applied|stale}`；无数据时数组为空。

### R2: 来源可回查与抓取失败红线
- Where 一条变化被确认为已核验, the system shall 提供 ≥1 条官方 HTTPS 来源 `{title, url}`（url 必须 https:// 且非空），以及核查时间、市场与可确认的生效日期（无法确认时 effective_date=null）。
- If 官方来源不可用 / 内容不完整 / 相互冲突 / 只有二手资讯 / LLM 提取不可用, the system shall 记录 warnings（字符串数组）并将该源关联候选标为 review_required；抓取失败不得被记录为「确认没有变化」（红线：失败场景 warnings 非空且不产生「无变化」确认）。
- While 检查成功且无来源变化, the system shall 返回空 changes 与空 skills 且 warnings 为空（与失败可区分）。

### R3: 候选更新与应用事务
- Where 一条候选可直接更新, the system shall 保证其关联 ≥1 条已核验变化（change_ids 非空），内容由后端保存并绑定检查 id + 基准修订号。
- While 候选生成后其目标 Skill 修订号已变化且候选未应用, the system shall 将其投影为 stale。
- When apply 收到 `{updates: [{skill_id, expected_revision}]}`, the system shall 仅接受服务端已生成且 status=ready 的候选；校验检查状态、候选状态、Skill 当前修订号与启用状态；任一项冲突返回 409 且保留旧内容（先全量校验后写入）。
- When 同一批候选（相同 skill_id 集合）重复提交且已成功应用, the system shall 返回已有结果（幂等，200）。
- When apply 成功, the system shall Skill 修订号 +1、保存旧版内容、来源快照、操作者与审计记录；新调用使用更新后的 Skill 内容，历史报告保留当时内容与版本。

### R4: Skill 生命周期（停用/启用）
- 现有 GET /api/v1/skills 与 GET /api/v1/skills/imports 响应增加 `can_manage`，每个可管理条目增加 `lifecycle: {id, enabled, revision}`；导入成功响应（201）的新条目也含 lifecycle。
- When 管理员 PATCH /api/v1/skills/project/{id}/lifecycle（body `{enabled, expected_revision}`）, the system shall 返回 `{lifecycle: {id, enabled, revision(+1)}}`；仅管理员（非管理员 403 FORBIDDEN）。
- When 导入所有者 PATCH /api/v1/skills/imports/{id}/lifecycle, the system shall 同上；If 操作他人导入, the system shall 返回 404 NOT_FOUND（跨账号隔离）。
- If expected_revision 与当前不一致, the system shall 返回 409 LIFECYCLE_REVISION_CONFLICT；If id 不存在, the system shall 返回 404 NOT_FOUND。
- While Skill 处于停用状态, the system shall 仍在清单中显示（enabled=false）且运行时发现排除该 Skill；重新启用后恢复。停用项目 Skill 不得改变用户导入的独立副本的 lifecycle。
- 项目内置 Skill 的稳定 id 为技能目录名（skills_manifest.json 条目新增 `id` 字段）。

### R5: 验收与日志
- 现有测试全绿（baseline 867）；新增 ≥35 用例覆盖：4 接口权限/幂等/轮询/apply、抓取失败≠确认无变化、来源 HTTPS、apply 乐观锁 409/幂等/回滚、生命周期（管理员/所有者/越权/409）、停用运行时排除、跨账号隔离。
- 抓取与 LLM 全部 mock（测试不联网）；openapi 更新（M24c 新增 6 路径，另补导出基线漂移的 M23 /api/v1/admin/usage 1 路径，70→77）；日志 docs/codearts-log/M24c-compliance-watch-2026-12-03.md；真实抓取至少 1 个官方源（抓不到如实 warnings）。

## 2. Technical Design

### 2.1 Architecture and Implementation Boundaries

分层沿用既有约定：storage（SQLModel 表 + Memory/Sql 双仓储）→ domain（纯逻辑 + repo 调用）→ api/v1（薄适配）。本里程碑新增：

- **存储**（T1）：6 张新表 ComplianceScan / ComplianceChange / SkillUpdateCandidate / SkillLifecycle / SkillSourceSnapshot / SkillUpdateAudit（审计为设计补充，用户清单 5 张 + 审计 1 张，日志如实说明）。双仓储 Protocol + Memory + Sql 实现，`db.py` 无需改动（SQLModel.metadata 建表已覆盖新表，若 init_db 有显式索引清单则按现有模式追加）。
- **抓取与扫描域**（T2）：`backend/app/compliance_sources.py` 源配置（官方 HTTPS 公开页：eur-lex GPSR / fcc.gov / cnca.gov.cn / eu commission GPSR，含 kind、market、skill_keywords）；`backend/app/domain/compliance_watch.py` 扫描状态机（进程内 queued→running→succeeded/failed，线程池单 worker）+ 抓取（复用 security_net.safe_fetch_page）+ sha256 快照比对 + LLM 提取（可注入，默认实现参考现有文本模型调用先例，不可用降级 warning）+ 候选匹配（skill_keywords 匹配 manifest id 与导入 skill）+ Check 投影 + apply 事务。抓取失败红线在域层强制。
- **生命周期域**（T3）：`backend/app/domain/skills_lifecycle.py` lifecycle 惰性初始化（无行默认 enabled=true/revision=1，读不写库）、PATCH 校验、运行时发现 `runtime_skill_view`（聚合 manifest + 导入，过滤停用）；`scripts/gen_skills_manifest.py` 条目新增 id 字段并重新生成 `backend/app/skills_manifest.json`。
- **API 层**（T4）：新路由 `compliance_watch_v1.py`（4 端点）与 `skill_lifecycle.py`（2 PATCH）；改造 `skills.py`（can_manage + 条目 id + lifecycle）与 `skill_imports.py`（can_manage + 条目 lifecycle + POST 返回 lifecycle）；`__init__.py` 注册；跑 `scripts/export_openapi.py` 更新 docs/api/openapi.json（70→77 路径：M24c 新增 6 + 基线漂移补导出 M23 admin/usage 1）。
- **测试**（T5）：新增 test_v1_m24c_watch.py 与 test_v1_m24c_lifecycle.py（≥35 用例，抓取/LLM 全 mock），演进 test_v1_m17_skills.py 与 test_v1_m18_skill_imports.py 中断言精确键集的用例（契约演进，M13 先例）。
- **验证**（T6 两阶段 verifier）+ **日志**（T7）。

边界与不做的事：不改前端；不动 SSE /stream 与既有 v1 契约形状；不做真实付费/登录页抓取；运行时当前无 Skill 内容注入路径（M17 已确认运行时不读 skills 目录），「运行时排除」以 domain 发现层 `runtime_skill_view` + 测试锁定实现，日志如实说明该局限；项目内置 Skill 的 apply 生效形式为 revision+1 与审计记录（manifest 只读，无内容实体），导入 Skill 的 apply 真实更新 content；不 commit，完成后停等确认。

### 2.2 Interface Contracts

#### C-STORAGE@1: 存储层表与仓储方法
- Provider / Consumers: T1 提供；T2（扫描域）、T3（生命周期域）、T4（API）、T5（测试）消费；Requirements: R1, R3, R4
- Public surface（exact，backend/app/storage/models.py 新增 6 个 SQLModel 表类；repository.py Protocol + MemoryRepository + SqlRepository 各新增同名方法）：
  - 表 `ComplianceScan(__tablename__="compliance_scan")`：`id: str PK`（形如 `"scan-"+uuid4().hex[:16]`）、`status: str`（queued|running|succeeded|failed）、`checked_at: float|None = None`（终态 UTC 时间戳；queued/running 为 None）、`warnings_json: str = "[]"`、`applied_keys_json: str = "[]"`（apply 幂等键列表）、`created_at: float`
  - 表 `ComplianceChange(__tablename__="compliance_change")`：`id: str PK`（`"change-"+uuid4().hex[:16]`）、`scan_id: str = Field(index=True)`、`kind: str`（certification|requirement）、`title: str`、`summary: str = Field(default="", sa_column=Column(Text))`、`market: str = ""`、`effective_date: str|None = None`（ISO 日期字符串或 None）、`sources_json: str = "[]"`（`[{"title":..., "url":...}]`）、`created_at: float`
  - 表 `SkillUpdateCandidate(__tablename__="skill_update_candidate")`：`id: str PK`（`"cand-"+uuid4().hex[:16]`）、`scan_id: str = Field(index=True)`、`skill_id: str`、`scope: str`（project|import）、`revision: int`（生成时的基准修订号）、`summary: str = Field(default="", sa_column=Column(Text))`、`change_ids_json: str = "[]"`、`status: str`（ready|review_required|applied|stale）、`proposed_patch: str = Field(default="", sa_column=Column(Text))`（候选补充正文）、`applied_at: float|None = None`、`applied_by: str|None = None`、`created_at: float`
  - 表 `SkillLifecycle(__tablename__="skill_lifecycle")`：`skill_id: str`、`scope: str`、`__table_args__=(UniqueConstraint("skill_id","scope"),)`、`owner_id: str = ""`（scope=project 时为空）、`enabled: bool = True`、`revision: int = 1`、`updated_at: float`
  - 表 `SkillSourceSnapshot(__tablename__="skill_source_snapshot")`：`url: str PK`、`content_hash: str`、`body_hash: str`、`fetched_at: float`（按 url 幂等覆盖 upsert）
  - 表 `SkillUpdateAudit(__tablename__="skill_update_audit")`：`id: str PK`（`"audit-"+uuid4().hex[:16]`）、`scan_id: str`、`candidate_id: str`、`skill_id: str`、`scope: str`、`old_revision: int`、`new_revision: int`、`old_content: str = Field(default="", sa_column=Column(Text))`（scope=import 时保存旧正文全文；scope=project 为空串）、`operator_id: str`、`sources_json: str = "[]"`、`applied_at: float`
  - repo 方法（Memory 与 Sql 行为一致，返回 dict）：
    `create_compliance_scan(scan_id: str, status: str, created_at: float) -> dict`；`get_compliance_scan(scan_id: str) -> dict | None`；`list_compliance_scans() -> list[dict]`（created_at 倒序）；`update_compliance_scan(scan_id: str, **fields) -> dict`
    `create_compliance_change(change_id: str, scan_id: str, kind: str, title: str, summary: str, market: str, effective_date: str | None, sources_json: str, created_at: float) -> dict`；`list_compliance_changes(scan_id: str) -> list[dict]`（created_at 升序）
    `create_skill_update_candidate(candidate_id: str, scan_id: str, skill_id: str, scope: str, revision: int, summary: str, change_ids_json: str, status: str, proposed_patch: str, created_at: float) -> dict`；`get_skill_update_candidate(candidate_id: str) -> dict | None`；`list_skill_update_candidates(scan_id: str) -> list[dict]`；`update_skill_update_candidate(candidate_id: str, **fields) -> dict`
    `get_skill_lifecycle(skill_id: str, scope: str) -> dict | None`；`upsert_skill_lifecycle(skill_id: str, scope: str, owner_id: str, enabled: bool, revision: int, updated_at: float) -> dict`（存在则覆盖 enabled/revision/updated_at）；`list_skill_lifecycles(scope: str | None = None) -> list[dict]`
    `upsert_skill_source_snapshot(url: str, content_hash: str, body_hash: str, fetched_at: float) -> dict`；`get_skill_source_snapshot(url: str) -> dict | None`
    `create_skill_update_audit(audit_id: str, scan_id: str, candidate_id: str, skill_id: str, scope: str, old_revision: int, new_revision: int, old_content: str, operator_id: str, sources_json: str, applied_at: float) -> dict`；`list_skill_update_audits(scan_id: str) -> list[dict]`
    `update_skill_import_content(import_id: str, content: str) -> dict`（skill_import 表双仓储更新；id 不存在抛 `SkillImportNotFoundError`，T1 定义于 repository.py）
    `get_skill_import(import_id: str) -> dict | None`（按 id 读导入行，返回含 content/name 的行 dict，未命中 None）【backward-compatible 补充，T2 apply 读取旧正文与 name 所需】
    `list_all_skill_imports() -> list[dict]`（跨账号全部导入行，按 id 升序确定性排序）【backward-compatible 补充，T2 候选生成匹配 scope=import 目标所需】
- Ownership: T1 写 `backend/app/storage/models.py`、`backend/app/storage/repository.py`；消费者不写这两个文件
- Failure semantics: Sql 侧重复 PK / 唯一约束冲突抛既有 `DuplicateError` 系（若无可复用则新增 `DuplicateComplianceRecordError`，两个仓储同名同名语义）；所有查询未命中返回 None/[]（不抛错）
- Interaction semantics / status: 双仓储对同一操作序列输出逐字段一致（对齐 M23 的确定性组序教训：list 类输出按确定键排序）；READY

#### C-WATCH-DOMAIN@1: 合规扫描域层（抓取、状态机、投影、apply）
- Provider / Consumers: T2 提供；T4（API 路由）、T5（测试）消费；Requirements: R1, R2, R3
- Public surface（exact，backend/app/domain/compliance_watch.py）：
  - 模块级单例状态机：`get_scan_manager() -> ScanManager`、`reset_scan_manager() -> None`（测试隔离用）
  - `ScanManager.start_scan(repo) -> dict`：若存在 status∈{queued,running} 的 scan 则原样返回该 scan dict（幂等）；否则创建 queued scan（`scan-<uuid16>`、created_at=now）并提交后台线程执行 `_execute`，立即返回该 scan dict
  - `ScanManager._execute(repo, scan_id, fetcher, extractor) -> None`：queued→running→succeeded/failed；终态时写 checked_at=now
  - fetcher 注入点：`FetchFn = Callable[[str], tuple[str, str]]`，参数 url，返回 `(text, content_type)`；默认实现 `default_fetch(url)` 调 `app.security_net.safe_fetch_page`（默认参数，仅 HTTPS）；测试注入 mock，不联网
  - extractor 注入点：`ExtractFn = Callable[[str, dict], dict | None]`，参数 (抓取正文, source 配置)，返回 `{"title": str, "summary": str, "market": str, "effective_date": str|None}` 或 None；默认实现 `default_extract` 尝试调用现有文本模型客户端（参考 backend/app/api/v1/brand_operations_v1.py 的单次请求先例自行探索调用入口），未配置/失败返回 None
  - `ScanManager.set_injectables(fetcher: FetchFn | None = None, extractor: ExtractFn | None = None) -> None`：全局注入（默认 None = 真实实现）；`reset_scan_manager()` 同时清空注入
  - `build_check_payload(repo, scan_row: dict) -> dict`：返回完整 Check dict——`{"id", "status", "checked_at"(ISO 8601 UTC "…Z" 或 None), "warnings"(json 解析列表), "changes"(该 scan 的 change 行投影: {"id","kind","title","summary","market","effective_date","sources"(解析列表)}), "skills"(该 scan 的候选行投影: {"skill_id","name","revision","summary","change_ids"(解析列表),"status"})}`；候选 status 投影规则：DB 为 applied → "applied"；DB 为 ready/review_required 且 `candidate.revision != 当前 lifecycle revision（无 lifecycle 行按 1）` → "stale"（ready→stale 仅投影层改写，DB 不写）；否则原值；name 来源：scope=project 从 skills_manifest.json 条目取 name，scope=import 经 `get_skill_import(skill_id)` 取 name，行缺失兜底 skill_id【批复 T2 处置】
  - `ScanManager.apply_updates(repo, scan_id: str, updates: list[dict], operator_id: str) -> tuple[dict, int]`：返回 `(check_payload, http_status)`；语义见下
- Scan 执行语义（域层强制）：逐源处理 COMPLIANCE_SOURCES——fetch 失败（UnsafePageError/UnsafeDownloadError/任何异常）→ `warnings` 追加 `"<source_id>: fetch failed (official source unavailable)"` 且该源不产生 change、不产生 ready 候选；该源命中且已有历史 ready 候选关联同源的场景不适用首轮（候选按 scan 生成）；正文 sha256 与 SkillSourceSnapshot.url 的 content_hash 相同 → 无变化（不产生 change）；不同或首扫（无快照行）→ 首扫写快照且不产生 change（建基线，warnings 不加），已有快照且哈希变化 → extractor 提取：None → warnings 追加 `"<source_id>: llm unavailable, requires review"` 并跳过该源候选生成，且不写快照（保留旧快照，下次扫描可重试）【批复 T2 处置】；成功 → create_compliance_change（kind/title/summary/market/effective_date 来自 extractor + source.kind；sources=[{"title": source.title, "url": source.url}]）并写快照。候选生成：source.skill_keywords 与「manifest skill id（scope=project）+ 当前所有导入 skill id（scope=import）」匹配（id 或 name 含关键字，大小写不敏感），每命中一个 Skill 生成一条候选：`revision=get_skill_lifecycle 当前值（无行=1）`、change_ids=[新 change id]、status="ready"（有已核验 change 关联）、proposed_patch=extractor.summary。**红线不变量（测试锁定）：任何 scan 终态若 warnings 非空，则不得存在「该 scan 无 warnings 记录的确认无变化」结论——实现上即：fetch 失败的源不写快照、不产生 change**。failed 终态仅在 repo 写入异常时使用。
- apply_updates 语义（域层强制，先全量校验后写入）：
  1. scan 不存在 → `ScanNotFoundError`（API 映射 404 SCAN_NOT_FOUND）
  2. scan.status != "succeeded" → `ScanNotCompletedError`（409）
  3. updates 为空或元素缺 skill_id/expected_revision 或类型不符 → `ApplyValidationError`（400）
  4. 幂等键 = `",".join(sorted(u["skill_id"] for u in updates))`；若已在 scan.applied_keys_json 中 → 直接返回 `(build_check_payload(repo, get_compliance_scan(scan_id)), 200)`
  5. 逐条校验（任一失败抛错，全量校验发生在任何写入之前）：候选 `get_skill_update_candidate` 不存在或 candidate.scan_id != scan_id → `CandidateNotFoundError`（404）；status != "ready" → `CandidateNotReadyError`（409）；lifecycle 当前 revision（无行=1）!= expected_revision → `LifecycleRevisionConflictError`（409）；lifecycle 存在行且 enabled=False → `SkillDisabledError`（409）
  6. 全部通过后写入：scope=import → 读 skill_import.content，`new_content = content + "\n\n<!-- compliance-update " + scan_id + " -->\n" + proposed_patch`（通过 repo 既有 update 路径或新增 `update_skill_import_content(import_id: str, content: str) -> dict`，T1 一并实现）；scope=project → 不写内容实体；lifecycle upsert enabled 不变、revision+1；candidate update status="applied"/applied_at=now/applied_by=operator_id；create_skill_update_audit（old_content=导入旧正文或 ""、old/new revision、operator_id、sources_json=关联 change 的 sources 合并）；scan.applied_keys_json 追加幂等键
  7. 写入阶段按固定顺序（lifecycle → candidate → audit → scan keys）执行，先算后写；异常直接冒泡（API 层 500 INTERNAL_ERROR）；Memory 侧先算后写天然原子；Sql 侧原子性依赖 repo 方法级事务，域层不做跨方法事务【批复 T2 处置，原「Sql 单事务回滚（同一 engine.connect().begin() 内完成）」据此修订】
- 错误类（域层定义，API 层映射状态码）：`ScanNotFoundError`、`ScanNotCompletedError`、`ApplyValidationError`、`CandidateNotFoundError`、`CandidateNotReadyError`、`LifecycleRevisionConflictError`、`SkillDisabledError`（均继承 `ComplianceWatchError(Exception)`）
- 源配置：`backend/app/compliance_sources.py` 暴露 `COMPLIANCE_SOURCES: list[dict]`，每项 `{"id": str, "kind": "certification"|"requirement", "title": str, "url": str(https:// 开头), "market": str, "skill_keywords": list[str]}`；初始 4 源均为官方公开页（eur-lex.europa.eu GPSR / fcc.gov / cnca.gov.cn / commission.europa.eu GPSR），不含登录/付费页
- Ownership: T2 写 `backend/app/compliance_sources.py`、`backend/app/domain/compliance_watch.py`；T4 只调用不写
- Failure semantics: 抓取异常收敛为 warning（不冒泡到 API）；repo 异常 → scan failed + warning `"<scan_id>: repository error"`
- Interaction semantics / status: start_scan 幂等（同项目仅一个进行中 scan）；apply 幂等（重复提交同 skill_id 集合返回已有结果）；READY

#### C-LIFECYCLE-DOMAIN@1: Skill 生命周期域层与运行时发现
- Provider / Consumers: T3 提供；T4（API）、T5（测试）、T2（C-WATCH-DOMAIN 的 revision 读取经 repo，不直接依赖本模块）消费；Requirements: R4
- Public surface（exact，backend/app/domain/skills_lifecycle.py）：
  - `DEFAULT_ENABLED: bool = True`、`DEFAULT_REVISION: int = 1`
  - `current_lifecycle(repo, skill_id: str, scope: str) -> dict`：无行返回 `{"id": skill_id, "enabled": True, "revision": 1, "owner_id": ""}`（读不写库）；有行返回 `{"id", "enabled", "revision", "owner_id"}`
  - `set_enabled(repo, skill_id: str, scope: str, enabled: bool, expected_revision: int, operator_id: str, owner_id: str | None) -> dict`：owner_id 非 None 时校验归属（scope=import 且行/导入记录 owner != owner_id → `LifecycleOwnershipError`）；当前 revision（无行=1）!= expected_revision → `LifecycleRevisionConflictError`；写入 upsert（enabled、revision+1、updated_at=now、owner_id 落库）；返回 `{"id", "enabled", "revision"(新值), "owner_id"}`
  - 错误类：`SkillLifecycleError(Exception)` 基类；`LifecycleNotFoundError`（skill 不存在，API 404）、`LifecycleOwnershipError`（API 404 跨账号隔离）、`LifecycleRevisionConflictError`（API 409）、`LifecycleValidationError`（API 400）
  - `runtime_skill_view(repo, manifest_skills: list[dict], import_rows: list[dict]) -> dict`：聚合 `{"skills": [{"id","name","scope","enabled","revision"}]}`——manifest 条目 scope=project、import 行 scope=import；过滤 enabled=False 的条目（含通过 current_lifecycle 判定无行默认启用）；此为「运行时发现排除停用 Skill」的唯一权威入口
- manifest id 规则：`scripts/gen_skills_manifest.py` 为每个条目输出 `id` = 技能目录名（.codeartsdoer/skills/<id>/SKILL.md）；重新生成 `backend/app/skills_manifest.json`（M17 `--check` 幂等测试继续成立）；GET /api/v1/skills 投影新增 id 键
- Ownership: T3 写 `backend/app/domain/skills_lifecycle.py`、`scripts/gen_skills_manifest.py`、`backend/app/skills_manifest.json`
- Failure semantics: 校验错误全部以异常抛出由 API 映射；读路径（current_lifecycle）永不抛错
- Interaction semantics / status: PATCH 幂等策略 = 乐观锁 revision（expected_revision 匹配才写，重复提交同 revision 必 409，不返回相同结果）；READY

#### C-API-LIFECYCLE@1: Skill 清单/导入投影与生命周期端点
- Provider / Consumers: T4 提供；T5（测试）消费；Requirements: R4
- Public surface（exact）：
  - `GET /api/v1/skills`（backend/app/api/v1/skills.py，保持公开只读）：响应 `{"skills": [{"id", "name", "description", "source", "used_in", "lifecycle": {"id","enabled","revision"}}], "total": int, "can_manage": bool, "generated_at": str}`；`can_manage = auth.principal(request) == "admin"`；条目 lifecycle = skills_lifecycle.current_lifecycle(repo, id, "project") 的 `{id,enabled,revision}`；降级行为不变（清单不可用 → `{"skills":[],"total":0,"can_manage":false}`，无 generated_at）；headers 仍 `Cache-Control: no-cache`
  - `GET /api/v1/skills/imports`（backend/app/api/v1/skill_imports.py）：响应增加顶层 `"can_manage": true`（登录者管理自己的导入）；items 每项增加 `"lifecycle": {"id": item_id, "enabled", "revision"}`（scope="import"，current_lifecycle）
  - `POST /api/v1/skills/imports`（201）：`item` 内增加 `"lifecycle": {"id": 新导入 id, "enabled": true, "revision": 1}`（新建即启用，无 DB 行）
  - `PATCH /api/v1/skills/project/{id}/lifecycle`（backend/app/api/v1/skill_lifecycle.py 新路由模块）：body `{"enabled": bool, "expected_revision": int}`（缺/类型错 → 400 VALIDATION_ERROR）；仅 admin（visitor 未登录 401 AUTH_REQUIRED、失效 401 SESSION_EXPIRED、user/machine/legacy 403 FORBIDDEN）；id 必须存在于 skills_manifest.json 的条目 id，否则 404 NOT_FOUND；成功 200 `{"lifecycle": {"id", "enabled", "revision"}}`
  - `PATCH /api/v1/skills/imports/{id}/lifecycle`（同模块）：需登录（同上 401），owner = 当前 user_id；id 不存在或属于他人 → 404 NOT_FOUND（跨账号隔离）；admin 访问他人导入同样 404；成功 200 同上形状；expected_revision 不符 409 LIFECYCLE_REVISION_CONFLICT
  - 错误响应沿用 `{"error": {"code", "message", "details"}}`
- Ownership: T4 写 `backend/app/api/v1/skills.py`、`backend/app/api/v1/skill_imports.py`、`backend/app/api/v1/skill_lifecycle.py`（新）、`backend/app/api/v1/__init__.py`（仅追加两行注册）
- Failure semantics: PATCH 校验顺序 = 登录/权限 → 存在/归属 → body 校验 → 乐观锁（存在性先于 body 合法性）
- Interaction semantics / status: 停用后清单仍显示（enabled=false）；项目 Skill 与导入副本 lifecycle 行互不影响（UniqueConstraint(skill_id, scope) 区分）；READY

### 2.3 Service Interaction Matrix & Open Decisions

#### C-API-WATCH@1: 合规检查 4 端点
- Provider / Consumers: T4 提供；T5（测试）消费；Requirements: R1, R2, R3
- Public surface（exact，backend/app/api/v1/compliance_watch_v1.py 新路由模块，APIRouter 注册进 api/v1/__init__.py）：
  - `GET /api/v1/compliance/watch`：admin-only 四态（visitor 未登录 401 AUTH_REQUIRED / 失效 Cookie 401 SESSION_EXPIRED / user|machine|legacy 403 FORBIDDEN，与 admin_v1.py 同模式）；200 `{"can_scan": true, "can_apply": true, "latest": <Check|null>}`——latest 为最近一次 scan（list_compliance_scans 首个）的 build_check_payload，无任何 scan 时 null
  - `POST /api/v1/compliance/watch/scans`：admin-only 同四态；body 忽略（`{}`）；调用 `get_scan_manager().start_scan(repo)` → 202 `{"scan": <Check>}`（payload 来自 build_check_payload，queued 态 checked_at=None、changes/skills=[]）
  - `GET /api/v1/compliance/watch/scans/{id}`：admin-only 同四态；`get_compliance_scan(id)` 为 None → 404 SCAN_NOT_FOUND；200 `{"scan": <Check>}`（前端在 queued/running 期间轮询此端点）
  - `POST /api/v1/compliance/watch/scans/{id}/apply`：admin-only 同四态；body `{"updates": [{"skill_id": str, "expected_revision": int}]}`；调用 `get_scan_manager().apply_updates(repo, id, updates, operator_id=auth.current_user_id(request))`；域层错误映射：ScanNotFoundError→404 SCAN_NOT_FOUND、ScanNotCompletedError→409 SCAN_NOT_COMPLETED、ApplyValidationError→400 VALIDATION_ERROR、CandidateNotFoundError→404 CANDIDATE_NOT_FOUND、CandidateNotReadyError→409 CANDIDATE_NOT_READY、LifecycleRevisionConflictError→409 LIFECYCLE_REVISION_CONFLICT、SkillDisabledError→409 SKILL_DISABLED；成功返回域层给的 status（幂等 200 / 首次 200，均 `{"scan": <Check>}`）
  - 所有错误响应沿用 `{"error": {"code", "message", "details"}}`；四个端点均为写敏感操作，OriginGuardMiddleware 全局同源校验已覆盖（测试带 Origin 头）
- Ownership: T4 写 `backend/app/api/v1/compliance_watch_v1.py`、`backend/app/api/v1/__init__.py`；不改 C-LIFECYCLE 文件
- Failure semantics: 域层 ComplianceWatchError 之外异常按全局 unhandled handler 500 INTERNAL_ERROR
- Interaction semantics / status: POST scans 幂等（进行中返回同一 scan）；apply 幂等键见 C-WATCH-DOMAIN；READY

### 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| --- | --- | --- | --- | --- | --- |
| compliance_watch_v1 (T4) | ScanManager.start_scan (T2) | start_scan(repo) | scan 创建即提交（单行）；候选/change 由后台线程逐行写 | ScanManager 内 threading.Lock 保护进行中判定；线程内单 worker | 存在 queued/running 即复用同一 scan |
| ScanManager._execute (T2) | repo (T1) | create/list/update + snapshot upsert | 每源独立写入（无跨源事务）；failed 仅 repo 异常 | 源顺序处理（单线程） | snapshot 按 url upsert 覆盖 |
| compliance_watch_v1 (T4) | ScanManager.apply_updates (T2) | apply_updates(repo, id, updates, operator) | 先全量校验后写入；Sql 单事务回滚，Memory 先算后写 | 校验（读）→ 写入（lifecycle → candidate → audit → scan keys）固定顺序 | applied_keys_json 幂等键，重复提交返回已有 payload |
| skill_lifecycle (T4) | skills_lifecycle.set_enabled (T3) | set_enabled(repo, ...) | 单行 upsert（自包含事务） | 校验（读）→ upsert | 乐观锁：expected_revision 不符必 409，无「返回相同结果」幂等 |
| skills.py / skill_imports.py (T4) | skills_lifecycle.current_lifecycle (T3) | current_lifecycle(repo, id, scope) | 只读 | 无 | 纯函数式读，无行返回默认值不落库 |
| ScanManager._execute (T2) | skills_lifecycle (T3) | 不直接调用（经 repo get_skill_lifecycle 读 revision） | — | — | — |

开放决策（已定案，无 TODO）：检查/应用/生命周期变更均为 admin 或所有者专用，普通账号 403；「同项目」判定取全局（本系统单部署单项目）；运行时排除语义落在 domain 发现层 runtime_skill_view（当前系统无 Skill 内容注入执行路径，日志如实说明）；项目内置 Skill apply 生效形式 = revision+1 + 审计（manifest 只读）。