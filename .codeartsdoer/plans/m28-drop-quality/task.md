# M28 任务清单（分支 feat/m28-drop-quality，worktree m28-wt，基线 231a5b4 / 1003 passed）

工程根目录：`E:\dev\SailCompass-6.0\m28-wt`（pytest 在 backend 下执行：`python -m pytest tests --tb=short -p no:cacheprovider`；不要叠加 -q，pyproject addopts 已含 -q）。
契约定义：design.md §2.2（C-V2-STAGES@1 / C-V2-API@1 / C-TEST-ADAPT@1 / C-OPENAPI@1）。
三条红线：① v1 路径逐字符不变（有测试守着）② 不为过测试改实现 ③ 删改的测试逐条列清单不悄悄删。

## T1: 域层四段化（阶段列表 + 快照段集 + 质检结论正文）

- **Objective**: PIPELINE_STAGES_V2 收窄为四段，v2 不执行 quality 段，快照段集版本化，compliance 正文承载质检结论小节。
- **Requirements**: R1, R2, R3
- **Write set**: backend/app/domain/pipeline.py; backend/app/domain/compliance.py; backend/app/storage/repository.py
- **Provides**: C-V2-STAGES@1 (design.md §2.2)
- **Consumes**: -
- **Blocked by**: none
- **Deliverable**: pipeline.py 的 V2 四段常量与前置表（v1 常量逐字符不动）、snapshot_sections_for 函数、run_demo_pipeline/run_pipeline 的 steps 版本化组装（v2 无 quality 步、done progress=len(steps)）、write_compliance_snapshot 段集版本化、v2 compliance 段 add_revision 用带质检结论的 markdown；domain/compliance.py 的 recheck 快照段集版本化与 compliance_markdown(rows, checks=None) 质检结论小节（checks=None 输出逐字符不变）；storage 的 commit_compliance_recheck 加 section_versions 参数。

## T2: API 层 v2 无 quality（详情 + 导出 + 改写链路）

- **Objective**: v2 详情 sections 无 quality 键且 compliance 正文含质检结论，v2 的 quality 相关请求一律 400，导出 effective 按版本段集匹配。
- **Requirements**: R3, R4
- **Write set**: backend/app/api/v1/tasks_v1.py; backend/app/api/v1/sections_v1.py; backend/app/domain/revision.py
- **Provides**: C-V2-API@1 (design.md §2.2)
- **Consumes**: C-V2-STAGES@1（compliance_markdown 的 checks 参数、snapshot_sections_for）
- **Blocked by**: none（契约已冻结）
- **Deliverable**: get_task_v1 的 sections 版本化组装（v2 四键、v2 compliance 带 current 质检结论、v1 逐字符不变）、export 路由的 v2 quality 三入口 400 与 effective 版本化、sections_v1 的 v2 quality 改写/回退/删除/重算 400、revision.recheck_quality_business 的 v2 400、SECTION_ORDER 不动。

## T3: 测试四段化适配、新增用例与 openapi 重导出

- **Objective**: v2 语义测试四段化、v1 语义测试种子降级、新增 ≥12 用例覆盖删功能验收点，重导出 openapi。
- **Requirements**: R5
- **Write set**: backend/tests/（按需适配与新增，新增用例集中到 backend/tests/api/test_v1_m28_drop_quality.py）; docs/api/openapi.json
- **Provides**: -
- **Consumes**: C-V2-STAGES@1, C-V2-API@1, C-TEST-ADAPT@1, C-OPENAPI@1 (design.md §2.2)
- **Blocked by**: T1, T2（evidence: 适配与新增用例断言的是实现落地后的运行行为——v2 四段流水线、详情无 quality 键、导出 400、快照新段集等，只有两个实现任务合入后行为才存在）
- **Deliverable**: 改造后的全量测试（v1 语义降级种子保持旧行为断言、v2 语义四段化断言）、新增 ≥12 用例（v2 四段/progress=4、详情无 quality、流式四段、导出选 quality 400、from_stage=quality 400、quality/recheck 400、v1 五段行为不变、compliance 含质检结论、快照段集版本化）、改名/删除用例清单（供日志）、docs/api/openapi.json 的 sections 说明更新且 paths 不变。

## T4: 验收准备（脚本与环境）

- **Objective**: 从 design.md 与验收标准派生检查项，准备可执行验收脚本与可行性结论（不判定结果）。
- **Requirements**: R5
- **Write set**: .codeartsdoer/plans/m28-drop-quality/verify/
- **Provides**: 验收脚本集（verify/ 目录）
- **Consumes**: design.md §1（R5 验收标准）
- **Blocked by**: none
- **Deliverable**: verify/ 下的验收执行脚本（全量 pytest、演示 v2 四段链：创建→done→sections 四段→progress=4→compliance 含质检结论→导出选 quality 400、v1 对照链：quality 段正常/progress=4/导出重试正常、openapi 检查）与环境可行性说明，供 T5 直接执行。

## T5: 验收执行与交付日志

- **Objective**: 真实执行全部验收项，产出 M28 交付日志（含改造前后测试数变化与删改测试清单、三条红线自检），停等人工确认。
- **Requirements**: R5
- **Write set**: docs/codearts-log/M28-drop-quality-2026-12-03.md
- **Provides**: -
- **Consumes**: T4 的 verify/ 脚本集；design.md §1 验收标准
- **Blocked by**: T1, T2, T3, T4（evidence: 验收执行要求全部实现与测试就绪后才能得出整体结论；脚本由 T4 产出）
- **Deliverable**: docs/codearts-log/M28-drop-quality-2026-12-03.md 记录：全量 pytest 结果（须 0 failed）；改造前后测试数变化（1003 → 改后总数）与删改测试清单；真实 v2 链（创建→done→四段→progress=4→质检结论→导出 quality 400）与 v1 对照链（quality 正常/progress=4/导出重试正常）；openapi 变化；三条红线自检（v1 逐字符不变/未为过测试改实现/删改清单完整）；局限说明（如 ruff 未执行）。