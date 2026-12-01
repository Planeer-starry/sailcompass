# M10 合规规则库 · 任务清单

## T1: 规则存储层（表、版本表、快照字段、仓储方法）

- **Objective**: 新增规则表与规则集版本表，扩展快照字段，并在 Memory/Sql 两种仓储实现中提供规则读写方法。
- **Requirements**: R1, R4
- **Write set**: `backend/app/storage/models.py`, `backend/app/storage/repository.py`
- **Provides**: C-RULE-STORE@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: `models.py` 中新增 `ComplianceRule` 与 `ComplianceRuleVersion` 两张 SQLModel 表、`ComplianceSnapshot.rules_version` 字段；`repository.py` 的 `TaskRepository` Protocol 及 `MemoryRepository`、`SqlRepository` 中新增 `list_compliance_rules`、`get_compliance_rule`、`create_compliance_rule`、`update_compliance_rule`、`get_rules_version`、`bump_rules_version` 六个方法，且 `add_compliance_snapshot` 接受 `rules_version` 关键字参数并原样落库。

## T2: 领域规则层（校验、查重、CRUD 编排、规则驱动词库查询）

- **Objective**: 新建规则领域模块，并把词库查询改为优先使用启用规则、无适用规则时回退既有 JSON。
- **Requirements**: R1, R3, R4
- **Write set**: `backend/app/domain/rules.py`, `backend/app/domain/tools.py`
- **Provides**: C-RULE-DOMAIN@1, C-RULESET-CONSUMER@1 (design.md §2.2)
- **Consumes**: C-RULE-STORE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `domain/rules.py` 提供 `RULE_KINDS`、`RuleValidationError`、`DuplicateRuleError`、`RevisionConflictError`、`RuleNotFoundError`、`normalize_rule_fields`、`rule_id_for`、`duplicate_key`、`list_rules`、`create_rule`、`update_rule`、`active_ruleset`；`domain/tools.py` 的 `check_text`、`certifications_for`、`category_risks` 接受 `ruleset` 参数并优先走规则库、自动回退 `compliance_words.json`。

## T3: 规则库 API（三端点、只读开关、错误码映射）

- **Objective**: 提供规则库读取/新建/修改三个 v1 端点，并接入只读权限与统一错误映射。
- **Requirements**: R3
- **Write set**: `backend/app/api/v1/compliance_rules_v1.py`, `backend/app/api/v1/schemas.py`, `backend/app/api/v1/__init__.py`, `backend/app/settings.py`
- **Provides**: C-RULE-API@1 (design.md §2.2)
- **Consumes**: C-RULE-DOMAIN@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `compliance_rules_v1.py` 提供 `GET /api/v1/compliance/rules`、`POST /api/v1/compliance/rules`、`PATCH /api/v1/compliance/rules/{rule_id}` 三个端点并映射 400 `VALIDATION_ERROR`、403 `FORBIDDEN`、404 `NOT_FOUND`、409 `RULE_DUPLICATE`、409 `RULE_REVISION_CONFLICT`；`schemas.py` 新增 `RuleWriteRequest`；`api/v1/__init__.py` 注册该路由；`settings.py` 新增 `compliance_rules_read_only` 开关。

## T4: 生成链路接入（体检固定规则集版本 + 快照引用）

- **Objective**: 让生成报告与重新体检在一次体检内固定使用同一规则集版本，并把该版本写入不可变快照。
- **Requirements**: R4
- **Write set**: `backend/app/domain/pipeline.py`, `backend/app/domain/compliance.py`, `backend/app/demo/builder.py`
- **Provides**: C-SNAPSHOT-RULES-VERSION@1 (design.md §2.2)
- **Consumes**: C-RULE-DOMAIN@1, C-RULESET-CONSUMER@1, C-RULE-STORE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `pipeline.py` 的 `write_compliance_snapshot` 接受并透传 `rules_version`，演示与真实流水线的合规段各自取一次 `active_ruleset()` 后调用 `tools.check_text(..., ruleset=ruleset)`；`compliance.py` 的 `recheck_compliance_business` 在重算前取一次规则集并在写快照时传版本；`demo/builder.py` 的 `build_demo_result` 接受 `ruleset` 并向下传递。

## T5: 迁移脚本与依据映射

- **Objective**: 提供独立可执行、可重复执行的词库迁移入口，并为每条规则写入可追溯依据。
- **Requirements**: R1, R2
- **Write set**: `scripts/migrate_compliance_rules.py`, `backend/app/compliance_rule_sources.json`
- **Provides**: C-MIGRATION@1 (design.md §2.2)
- **Consumes**: C-RULE-DOMAIN@1, C-RULE-STORE@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `scripts/migrate_compliance_rules.py` 从 `compliance_words.json` 生成 244 条规则并输出新增/跳过/verified/unverified 统计与 unverified 清单，重复执行条数不变；`backend/app/compliance_rule_sources.json` 提供 `by_platform`、`by_value`、`by_certification`、`by_category_risk`、`defaults` 五类依据映射，仅使用 design.md §2.2 C-MIGRATION@1 白名单中的 7 个 URL 标记 `verified=true`，其余 `verified=false` 且 `note` 以「待核实：」开头。

## T6: M10 用例（CRUD / 冲突 / 重复 / 权限 / 迁移幂等 / 规则接入）

- **Objective**: 为规则库、迁移与链路接入补齐不少于 20 个用例，并保证既有 332 个用例不受影响。
- **Requirements**: R5, R1, R2, R3, R4
- **Write set**: `backend/tests/unit/test_m10_rules.py`, `backend/tests/api/test_v1_m10.py`
- **Provides**: none
- **Consumes**: C-RULE-STORE@1, C-RULE-DOMAIN@1, C-RULESET-CONSUMER@1, C-RULE-API@1, C-SNAPSHOT-RULES-VERSION@1, C-MIGRATION@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3, T4, T5
- **Deliverable**: `backend/tests/unit/test_m10_rules.py` 覆盖字段校验、重复判定、版本冲突、规则驱动词库与回退、快照 `rules_version` 与旧快照不变、迁移幂等；`backend/tests/api/test_v1_m10.py` 覆盖 GET/POST/PATCH 成功路径、400 字段路径、403 只读、404、409 两种冲突与 `can_edit` 取值。