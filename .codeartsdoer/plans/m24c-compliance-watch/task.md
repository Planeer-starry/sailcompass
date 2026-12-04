# M24c 任务分解（feat/m24c-compliance-watch @ m24c-wt）

项目根：`E:/dev/SailCompass-6.0/m24c-wt`（worktree，基于 d5404fe）。所有路径相对项目根。规划文档：同目录 design.md（§2.2 五合同已冻结 READY）。

**纪律（所有任务适用）**：不 commit、不切分支、不改 `.env`、不触碰 `m24c-wt` 之外的任何目录；不跑全量测试套件（T5 除外——其任务就是测试；T7 为验收）；文件命名/变量英文、注释中文；技术术语保留英文。

## T1: 存储层——6 张新表与双仓储方法

- **Objective**: 实现 M24c 全部数据表与 Memory/Sql 双仓储读写方法。
- **Requirement_ids**: R1, R3, R4
- **Write_set**: backend/app/storage/models.py, backend/app/storage/repository.py
- **Provides**: C-STORAGE@1（design.md §2.2）
- **Consumes**: 无
- **Blocked_by**: none
- **Deliverable**: `backend/app/storage/models.py` 新增 ComplianceScan / ComplianceChange / SkillUpdateCandidate / SkillLifecycle / SkillSourceSnapshot / SkillUpdateAudit 六个 SQLModel 表类（含 UniqueConstraint）；`backend/app/storage/repository.py` Protocol + MemoryRepository + SqlRepository 各新增 C-STORAGE@1 列出的 18 个方法（含 `update_skill_import_content`，Memory/Sql 行为一致、list 类确定性排序）；`db.py` 仅在现有索引清单模式需要时追加索引，其余不动。

## T2: 合规扫描域层——抓取、状态机、投影、apply

- **Objective**: 实现官方源配置与扫描域层（抓取/哈希比对/LLM 提取注入点/候选生成红线/Check 投影/apply 事务）。
- **Requirement_ids**: R1, R2, R3
- **Write_set**: backend/app/compliance_sources.py, backend/app/domain/compliance_watch.py
- **Provides**: C-WATCH-DOMAIN@1（design.md §2.2）
- **Consumes**: C-STORAGE@1（design.md §2.2，repo 方法按合同签名调用，不读 T1 源码实现）
- **Blocked_by**: none
- **Deliverable**: `backend/app/compliance_sources.py` 暴露 `COMPLIANCE_SOURCES`（4 个官方公开 HTTPS 源：eur-lex.europa.eu GPSR / fcc.gov / cnca.gov.cn / commission.europa.eu GPSR，字段 id/kind/title/url/market/skill_keywords）；`backend/app/domain/compliance_watch.py` 提供 ScanManager（start_scan 幂等 / _execute 状态机 / set_injectables / apply_updates）、build_check_payload（含 stale 投影）、default_fetch（复用 security_net.safe_fetch_page）、default_extract（参考 brand_operations_v1 的模型调用先例自行探索入口，不可用返回 None）、7 个错误类；抓取失败红线在域层强制（失败源不写快照不产生 change、warnings 非空）。

## T3: Skill 生命周期域层与 manifest id

- **Objective**: 实现 lifecycle 惰性读取/乐观锁变更/运行时发现聚合，并给 manifest 条目补稳定 id。
- **Requirement_ids**: R4
- **Write_set**: backend/app/domain/skills_lifecycle.py, scripts/gen_skills_manifest.py, backend/app/skills_manifest.json
- **Provides**: C-LIFECYCLE-DOMAIN@1（design.md §2.2）
- **Consumes**: C-STORAGE@1（design.md §2.2，get_skill_lifecycle / upsert_skill_lifecycle / list_skill_imports 按合同签名调用）
- **Blocked_by**: none
- **Deliverable**: `backend/app/domain/skills_lifecycle.py` 提供 current_lifecycle（读不写库，无行默认 enabled=True/revision=1）、set_enabled（归属校验/乐观锁/revision+1）、4 个错误类、runtime_skill_view（过滤停用，运行时发现唯一权威入口）；`scripts/gen_skills_manifest.py` 每条目输出 `id`=技能目录名并重新生成 `backend/app/skills_manifest.json`（`--check` 幂等语义保持）。

## T4: API 层——6 新路径与既有投影改造

- **Objective**: 实现合规检查 4 端点、Skill 生命周期 2 端点，改造 GET /skills 与 GET/POST /imports 投影，更新 openapi。
- **Requirement_ids**: R1, R3, R4
- **Write_set**: backend/app/api/v1/compliance_watch_v1.py, backend/app/api/v1/skill_lifecycle.py, backend/app/api/v1/skills.py, backend/app/api/v1/skill_imports.py, backend/app/api/v1/__init__.py, docs/api/openapi.json
- **Provides**: C-API-WATCH@1, C-API-LIFECYCLE@1（design.md §2.2）
- **Consumes**: C-WATCH-DOMAIN@1, C-LIFECYCLE-DOMAIN@1, C-STORAGE@1（design.md §2.2，全部按合同签名调用，不读 T2/T3 源码实现）
- **Blocked_by**: none
- **Deliverable**: `backend/app/api/v1/compliance_watch_v1.py` 4 端点（admin-only 四态鉴权、202 扫描、404 SCAN_NOT_FOUND、apply 错误映射）；`backend/app/api/v1/skill_lifecycle.py` 2 个 PATCH 端点（401/403/404 隔离/409 乐观锁/400 VALIDATION_ERROR）；`backend/app/api/v1/skills.py` 投影增加 id/lifecycle/can_manage（降级行为保持）；`backend/app/api/v1/skill_imports.py` 增加 can_manage、items 与 POST 201 item 的 lifecycle；`__init__.py` 注册两个新路由模块；执行 `python scripts/export_openapi.py` 产出 `docs/api/openapi.json`（paths 70→77：新增 6 + 补导出基线漂移的 M23 admin/usage 1，已核实非本次引入）。

## T5: 测试——≥35 新用例与既有测试演进

- **Objective**: 为 6 个新路径与红线/幂等/隔离语义补齐 ≥35 用例，演进 M17/M18 精确键集断言，测试全 mock 不联网。
- **Requirement_ids**: R1, R2, R3, R4, R5
- **Write_set**: backend/tests/api/test_v1_m24c_watch.py, backend/tests/api/test_v1_m24c_lifecycle.py, backend/tests/api/test_v1_m17_skills.py, backend/tests/api/test_v1_m18_skill_imports.py
- **Provides**: 无合同（测试产物）
- **Consumes**: C-API-WATCH@1, C-API-LIFECYCLE@1, C-WATCH-DOMAIN@1, C-LIFECYCLE-DOMAIN@1, C-STORAGE@1（design.md §2.2）
- **Blocked_by**: T1（证据：测试需在 MemoryRepository 上真实跑通 repo 方法）；T2（证据：需注入 ScanManager 的 fetcher/extractor 与 reset_scan_manager 才能触发扫描终态）；T3（证据：PATCH/lifecycle 投影断言依赖 set_enabled/current_lifecycle 行为）；T4（证据：测试经 TestClient 打 6 个新路径与改造后的 /skills、/imports）
- **Deliverable**: `backend/tests/api/test_v1_m24c_watch.py`（≥20 用例：4 端点权限四态、POST 幂等、轮询 queued→succeeded、GET latest、apply 成功 revision+1/幂等重复提交/409 四类冲突/404 两类/400、抓取失败红线——失败≠确认无变化且 warnings 非空、来源必须 HTTPS+有 url、首扫建基线空数组、stale 投影）；`backend/tests/api/test_v1_m24c_lifecycle.py`（≥15 用例：GET /skills 投影 can_manage+lifecycle、GET/POST /imports lifecycle、PATCH project 管理员成功/非 admin 403/409 版本冲突/404 未知 id、PATCH imports 所有者成功/他人 404 隔离/409、停用仍在清单 enabled=false、重新启用恢复、项目 Skill 与导入副本 lifecycle 独立、runtime_skill_view 停用排除与恢复）；`test_v1_m17_skills.py` 与 `test_v1_m18_skill_imports.py` 中断言精确键集的用例按新投影演进（语义不放松）。抓取与 LLM 一律通过 set_injectables/monkeypatch mock，禁止真实网络。

## T6: 验证准备（verification-preparation）

- **Objective**: 从 design.md 派生检查项、准备验证脚本与环境可行性结论。
- **Requirement_ids**: R5
- **Write_set**: .codeartsdoer/plans/m24c-compliance-watch/verify/（check_items.json, build.sh, contract_checks.sh, env_check.json）
- **Provides**: 验证脚本与 env_check.json（供 T7 执行）
- **Consumes**: design.md §1/§2.2（R5 验收标准与全部合同）
- **Blocked_by**: none（design.md 已冻结）
- **Deliverable**: `.codeartsdoer/plans/m24c-compliance-watch/verify/` 下的 check_items.json（合同+验收派生的检查项）、build.sh（py_compile 全量后端改动文件，轻量编译检查）、contract_checks.sh（openapi paths 77 断言、新模块导入冒烟、pytest 定向文件收集数统计）、env_check.json（环境可行性判定，含「测试不联网、真实抓取仅 T7 执行」约束）。

## T7: 验证执行（verification-execution）

- **Objective**: 独立执行全部检查并出具 VERDICT。
- **Requirement_ids**: R5
- **Write_set**: .codeartsdoer/plans/m24c-compliance-watch/verify/verdict.md, .codeartsdoer/plans/m24c-compliance-watch/verify/acceptance_evidence.md
- **Provides**: 最终 VERDICT（PASS/FAIL）与验收证据
- **Consumes**: T6 的脚本与 env_check.json；design.md §1/§2.2
- **Blocked_by**: T1, T2, T3, T4, T5, T6（证据：verdict 必须在全部实现与测试就位、准备脚本就绪后出具；build.sh/contract_checks.sh 由 T6 产出）
- **Deliverable**: `verdict.md`（PASS/FAIL + 各检查项结果）；`acceptance_evidence.md`（真实执行证据：全量 pytest 统计与计数对比 baseline 867、openapi paths=76 断言输出、演示模式真实执行——POST scans 202 → 轮询 succeeded → changes 有数据 → apply 后 revision+1 → PATCH 停用 → GET /skills 仍显示 enabled=false → runtime 排除、真实抓取至少 1 个官方源的一次运行记录（如失败则如实记录 warnings，不得谎报无变化）、`docs/codearts-log/` 尚无日志的提示项移交 T8）。

## T8: 交付日志

- **Objective**: 依据验收证据撰写码道日志。
- **Requirement_ids**: R5
- **Write_set**: docs/codearts-log/M24c-compliance-watch-2026-12-03.md
- **Provides**: 里程碑日志
- **Consumes**: T7 的 verdict.md 与 acceptance_evidence.md（真实证据唯一来源）
- **Blocked_by**: T7（证据：日志必须引用 T7 的真实执行证据与 VERDICT，不得早于验收）
- **Deliverable**: `docs/codearts-log/M24c-compliance-watch-2026-12-03.md`（中文；覆盖交付范围、新增 6 路径 openapi 70→77（含 M23 admin/usage 基线漂移补导出说明）、测试计数（基线/新增/全量）、红线实现说明、局限如实说明——运行时无 Skill 内容注入执行路径故排除语义在发现层、审计表为设计补充、ruff 未执行等、未 commit 停等确认）。
---

# 新基线重建（2026-12-04）：T9

基线已推进至 a5ce9d9（1018 passed）。旧交付已 cherry-pick 为 `65a9db8`（重建过程见同目录 rebase-2026-12-04.md；冲突 repository.py 保留双方 / openapi.json 重导出 80→86；全量 1094 passed / 0 failed 已于 13:18 在主工作区验证——测试进程 import 先于并行 warehouse 改动写入，结论有效）。剩余唯一任务：

## T9: 新基线重建验收执行与交付日志

- **Objective**: 在隔离环境中对 `65a9db8` 交付状态执行完整验收（演示链 + 真实抓取 + 隔离全量 pytest），并依据证据撰写 12-04 交付日志。
- **Requirement_ids**: R5（同旧 design.md）
- **Write_set**: .codeartsdoer/plans/m24c-compliance-watch/verify/rebase_acceptance_evidence.md, docs/codearts-log/M24c-compliance-watch-2026-12-04.md
- **Provides**: 验收证据与 VERDICT、交付日志
- **Consumes**: rebase-2026-12-04.md（重建记录）；旧验收证据模板 verify/acceptance_evidence.md（§ 结构参考）；design.md §1/§2.2（合同与红线）
- **Blocked_by**: none（实现已全绿就位）
- **Deliverable**: `verify/rebase_acceptance_evidence.md`（真实执行证据：隔离 worktree 全量 pytest 统计与 1018+76=1094 对比、openapi paths=86 断言、演示模式真实执行链——POST scans 202 → 轮询 succeeded → changes 有数据（mock 来源）→ apply 后 skill revision+1 → PATCH 停用 → GET /skills 仍显示 enabled=false → runtime_skill_view 排除停用、真实抓取至少 1 个官方源的一次运行记录（成功记哈希；失败如实 warnings，不得谎报无变化）、VERDICT）；`docs/codearts-log/M24c-compliance-watch-2026-12-04.md`（中文；新基线重建交付：cherry-pick 冲突解决、openapi 80→86、全量计数、红线沿用声明、局限如实、未 commit 停等确认）。

**执行纪律（T9 专属）**：主工作区（SailCompass-code）存在并行 warehouse 未提交改动（backend warehouse_*、sales_forecast.py、models.py、repository.py、__init__.py、前端多文件）——**一律不触碰、不 stage、不 stash、不还原、不读取其内容作依据**；验收执行统一在临时 git worktree（如 `git worktree add E:/dev/SailCompass-6.0/m24c-verify-wt 65a9db8`）中进行，用毕删除；日志与证据文档写回主工作区（新增文件，与并行改动零冲突）；全程不 commit 停等用户确认。