# M27 任务清单（分支 feat/m27-compliance-review，worktree m27-wt，基线 a6b959f / 949 passed）

工程根目录：`E:\dev\SailCompass-6.0\m27-wt`（pytest 在 backend 下执行：`python -m pytest tests --tb=short -p no:cacheprovider`；不要叠加 -q，pyproject addopts 已含 -q）。
契约定义：design.md §2.2（C-REVIEW-STORE@1 / C-REVIEW-GEN@1 / C-REVIEW-RECHECK@1 / C-REVIEW-STALE@1 / C-REVIEW-API@1 / C-OPENAPI-SCHEMA@1 / C-TEST-ADAPT@1）。
契约来源文档：docs/design/backend-ui-handoff.md 第 5 章（77-107 行）。

## T1: 存储层 review 列与快照 checks

- **Objective**: task 表加 compliance_review_json 列、快照表加 checks_json 列，双仓储提供 review 读写与 recheck 原子提交方法。
- **Requirements**: R1, R3
- **Write set**: backend/app/storage/models.py; backend/app/storage/db.py; backend/app/storage/repository.py
- **Provides**: C-REVIEW-STORE@1 (design.md §2.2)
- **Consumes**: -
- **Blocked by**: none
- **Deliverable**: models.py 两列（Task.compliance_review_json / ComplianceSnapshot.checks_json）、db.py 两处幂等补列（M27 注释）、双仓储 get_task 返回 compliance_review（v2 列空默认 pending 结构 / v1 None / 脏 JSON 按 pending 回退）、双仓储 update_task 支持 compliance_review 键、双仓储 add_compliance_snapshot 加 checks 参数与 get_compliance_snapshot 返回 checks、双仓储新增 commit_compliance_recheck 组合方法（单锁/单 session 完成 append+set_section_time+快照+review+清 compliance 待复核标记）。

## T2: 流水线核验生成（初次写 current + 重试置 stale）

- **Objective**: v2 初次生成 compliance 段时逐段核验并写 review（演示规则生成/真实模型生成），重试前三段置 stale，提示词扩展结构化核验输出。
- **Requirements**: R2, R3
- **Write set**: backend/app/domain/pipeline.py; backend/app/agents/pipeline_agents.py; backend/app/agents/prompts/compliance.md; backend/app/demo/builder.py
- **Provides**: C-REVIEW-GEN@1 (design.md §2.2)
- **Consumes**: C-REVIEW-STORE@1（update_task 的 compliance_review 键、get_current_version）
- **Blocked by**: none（契约已冻结）
- **Deliverable**: pipeline_agents.compliance_check 的 review_context 参数与三元组返回（降级 manual_review 不编造 pass）、prompts/compliance.md 的 v2 逐段核验输出格式段落、builder.demo_compliance_review 纯函数与 build_demo_result 的 compliance_review 键、pipeline.py 的 run_demo_pipeline/run_pipeline 初次-重试双语义（初次 compliance patch 带 review 并写 current、重试 patch 不带且 done 时对前三段重算任务单次 update_task 置 stale）、write_compliance_snapshot 的 checks 参数透传、v1 路径行为逐字符不变。

## T3: recheck 接口改造（409 冲突 + 同事务提交）

- **Objective**: v2 recheck 重新读前三段当前版本生成三检查，与风险行/快照/review 同事务保存，核验期间版本变化返回 409 且零写入。
- **Requirements**: R4
- **Write set**: backend/app/domain/compliance.py; backend/app/api/v1/compliance_v1.py
- **Provides**: C-REVIEW-RECHECK@1 (design.md §2.2)
- **Consumes**: C-REVIEW-STORE@1（commit_compliance_recheck）、C-REVIEW-GEN@1（compliance_check 三元组签名）
- **Blocked by**: none（契约已冻结）
- **Deliverable**: recheck_compliance_business 的 v2 分支（v_before/v_after 版本对比、409 COMPLIANCE_RECHECK_CONFLICT 零写入、demo 取 demo_compliance_review、成功经 commit_compliance_recheck 提交 review=current、前三段缺失 400、v1 现状行为）、compliance_v1.py 的 409 错误码映射、响应保持 {rows, preserved}。

## T4: 改写/回退置 stale 与 product 改写放开

- **Objective**: 前三段改写/回退在同一次 update_task 中置 stale（幂等），放开 product 段改写。
- **Requirements**: R3
- **Write set**: backend/app/domain/revision.py; backend/app/api/v1/sections_v1.py
- **Provides**: C-REVIEW-STALE@1 (design.md §2.2)
- **Consumes**: C-REVIEW-STORE@1（get_task 的 compliance_review、update_task 键）
- **Blocked by**: none（契约已冻结）
- **Deliverable**: WRITABLE_SECTIONS 加 product、SECTION_ORDER 加 product 前缀、revise 与 restore_business 成功路径的同调用置 stale（仅 v2 且 state==current 时，checks 保留）、delete_revisions 不触发、v1/pending/stale 幂等不写。

## T5: API 详情返回 + 导出门槛

- **Objective**: 任务详情返回 compliance_review（v1 为 null），v2 当前版导出加 pending/stale 422 门槛。
- **Requirements**: R1, R5
- **Write set**: backend/app/api/v1/tasks_v1.py; backend/app/api/v1/schemas.py
- **Provides**: C-REVIEW-API@1 (design.md §2.2)
- **Consumes**: C-REVIEW-STORE@1（get_task 的 compliance_review）
- **Blocked by**: none（契约已冻结）
- **Deliverable**: get_task_v1 的 compliance_review 键、TaskDetailData 的 optional 字段、export 当前版分支的 review 门槛（COMPLIANCE_REVIEW_PENDING/COMPLIANCE_REVIEW_STALE 两 422 码、先于红黄门槛）、versions 分支与 v1 不加门槛。

## T6: 新增用例、既有测试适配与 openapi 重导出

- **Objective**: 新增 ≥20 个 M27 用例覆盖 R1-R5 验收点，按 C-TEST-ADAPT@1 适配 v2 默认任务引起的语义漂移，重导出 openapi。
- **Requirements**: R6
- **Write set**: backend/tests/（新增 backend/tests/api/test_v1_m27_compliance_review.py；按需适配既有用例）; docs/api/openapi.json
- **Provides**: -
- **Consumes**: C-REVIEW-STORE@1, C-REVIEW-GEN@1, C-REVIEW-RECHECK@1, C-REVIEW-STALE@1, C-REVIEW-API@1, C-OPENAPI-SCHEMA@1, C-TEST-ADAPT@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3, T4, T5（evidence: 用例断言的是实现落地后的运行行为——详情 review 结构、stale 传播、409、422 导出门槛等，只有五个实现任务合入后行为才存在）
- **Deliverable**: 新测试文件（≥20 用例：初次 pending/完成 current/三 checks 结构/改写 product·insight·listing 各置 stale/回退置 stale/重试 from listing 置 stale/recheck 恢复 current/recheck 期间版本变化 409/跨段矛盾入风险明细/导出 pending·stale 422 正确 message/current+红黄未处理 422/v1 任务无 review 且导出不受影响/演示模式有 review/product 段改写放开）；被适配用例按契约演进恢复；docs/api/openapi.json 的 TaskDetailData 含 compliance_review 且 paths 不变。

## T7: 验收准备（脚本与环境）

- **Objective**: 从 design.md 与验收标准派生检查项，准备可执行验收脚本与可行性结论（不判定结果）。
- **Requirements**: R6
- **Write set**: .codeartsdoer/plans/m27-compliance-review/verify/
- **Provides**: 验收脚本集（verify/ 目录）
- **Consumes**: design.md §1（R6 验收标准）
- **Blocked by**: none
- **Deliverable**: verify/ 下的验收执行脚本（全量 pytest、演示模式 v2 全流程 state 链验收：创建→current→改写 listing→stale→导出 422→recheck→current→导出 200、v1 任务对照脚本、openapi 检查）与环境可行性说明，供 T8 直接执行。

## T8: 验收执行与交付日志

- **Objective**: 真实执行全部验收项，产出 M27 交付日志（含「模型辅助核验」声明），停等人工确认。
- **Requirements**: R6
- **Write set**: docs/codearts-log/M27-compliance-review-2026-12-03.md
- **Provides**: -
- **Consumes**: T7 的 verify/ 脚本集；design.md §1 验收标准
- **Blocked by**: T1, T2, T3, T4, T5, T6, T7（evidence: 验收执行要求全部实现与测试就绪后才能得出整体结论；脚本由 T7 产出）
- **Deliverable**: docs/codearts-log/M27-compliance-review-2026-12-03.md 记录：全量 pytest 结果（须 0 failed）；真实 state 变化链（创建→pending→done 后 current、改写 listing→stale、导出 422 原文、recheck→current、导出 200）；v1 任务对照结果；openapi 变化；改动清单；诚实声明「compliance_review 是模型辅助核验，不是人工认证；证据不足标 manual_review，解析失败降级不编造 pass」；局限说明（如 ruff 未执行、真实模型未配置时的降级路径）。