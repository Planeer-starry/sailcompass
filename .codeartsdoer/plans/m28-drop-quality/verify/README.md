# M28 验收脚本集（verify/）

供 T5「验收执行与交付日志」直接执行。脚本依据 design.md §1 R5 验收标准与 §2.2 冻结契约
（C-V2-STAGES@1 / C-V2-API@1 / C-TEST-ADAPT@1 / C-OPENAPI@1）派生；每条判定行
`CHECK <契约ID> <子句>: PASS/FAIL — 证据`，脚本以退出码 0/1 汇总。

## 执行方式（T5）

```bash
# 一键编排（推荐）：全量 pytest → 演示 v2 四段链 → v1 对照链 → openapi → 结构检查
bash .codeartsdoer/plans/m28-drop-quality/verify/run_all.sh
```

或单步执行（均可从任意工作目录运行；pytest 除外，见下）：

| 脚本 | 覆盖 | 说明 |
| --- | --- | --- |
| `run_pytest.sh` | R5 全量测试 | 必须 `cd backend` 执行；`pyproject` addopts 已含 `-q`，命令行不得再叠加 `-q`；日志落盘 `pytest_last_run.log` |
| `demo_v2_four_stage_flow.py` | R1–R5 主链 | 创建→done→sections 四段（无 quality 键）→progress=4→compliance 含质检结论→导出选 quality 400（sections/contents/versions 三入口）→改写/回退/删除/重算/重试 400→零写入确认→红黄处理+recheck→versions 四新段导出 200 |
| `v1_control_flow_check.py` | R1/R3/R4/R5 对照 | 种子降级 v1（C-TEST-ADAPT@1）→done progress=4→sections 含 quality 键→quality 改写/重算/导出（五段白名单）/versions（旧四段快照）/from_stage=quality 重试全部正常 |
| `check_openapi.sh` | C-OPENAPI@1 / R5 | 先跑 `python scripts/export_openapi.py` 重导出（禁止手动改 JSON），再校验 paths=80 不变 + TaskDetailData.sections.description 更新 |
| `contract_checks.sh` | §2.2 四契约 | 结构性 grep 检查（低误报锚点）；语义/行为契约标注 NEEDS_DYNAMIC_VERIFICATION 由行为脚本与 pytest 覆盖 |
| `run_all.sh` | 全部 | 上列五步编排，任一步 FAIL 总判定 FAIL |

## 关键语义依据（脚本断言的来源，防误报）

- demo 流水线 done 时 `progress=len(steps)`：v1 旧四步=4、M28 后 v2 四步=4（R1）。
- demo 三检查：product=pass、insight/listing=manual_review，version 初次均=1（M27 规则生成）。
- 质检结论小节标题 `## 质检结论（合规末段核验）`，pass→未发现风险、manual_review→需人工核验；
  demo 无 risk 段，不应出现「矛盾提示」行（R2/C-V2-STAGES@1）。
- 快照匹配取最新（`max(created_at)`）：versions 导出须在「红黄行处理 + compliance/recheck」之后
  才能命中携带处理状态的 recheck 快照（初次快照行全「待处理」会 422 COMPLIANCE_PENDING，属既有语义非缺陷）。
- `compliance/recheck` 不递增段落版本（append_result 语义）；PATCH quality 与 quality/recheck 各递增
  quality 版本——v1 链因此把 versions 导出安排在改写/重算之前。
- v2 `quality/recheck` 400 由 `recheck_quality_business` 返回 dict、路由 `raise_domain_error` 映射
  VALIDATION_ERROR（无 field details）；其余 v2 quality 400 均有精确 field/message（契约冻结）。
- export versions 分支的 pending 统计来自快照行（`_pending_from_rows`），当前版分支来自 repo 行。

## 已知局限（写入 T5 日志的素材）

- 行为脚本走 fastapi.testclient 进程内真实执行（复用 tests/conftest.py 隔离），不含 SSE 流式链路
  （流式四段事件断言由 T3 的 pytest 用例覆盖）。
- `contract_checks.sh` 在实现合入前运行必然大量 FAIL（预期）；结构锚点若与实现措辞有出入，
  以 design.md §2.2 契约原文为准判定是实现缺失还是 grep 误报。
- pytest 总 passed 数以适配后实际为准（1003 + 新增 − 删改），变化须在交付日志列清单。