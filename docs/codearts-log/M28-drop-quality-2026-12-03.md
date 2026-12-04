# M28 交付日志：v2 去掉 quality 段（四段流水线，quality 并入合规末段核验）

- 分支：feat/m28-drop-quality（worktree m28-wt，基线 231a5b4 / 1003 passed）
- 日期：2026-12-03（执行于 2026-12-04）
- 任务链：T1 域层四段化 → T2 API 层 v2 无 quality → T3 测试适配与 openapi 重导出 → T4 验收准备 → T5 验收执行与交付日志（本文）
- 契约：design.md §2.2 C-V2-STAGES@1 / C-V2-API@1 / C-TEST-ADAPT@1 / C-OPENAPI@1
- 验收执行方式：真实执行 `.codeartsdoer/plans/m28-drop-quality/verify/run_all.sh` 一键编排（全量 pytest → 演示 v2 四段链 → v1 对照链 → openapi 重导出校验 → 结构性契约检查），全部脚本退出码 0。

## 一、验收总判定

```
run-all VERDICT: PASS — 全部验收步骤通过

1/4 全量 pytest:        PYTEST: OK — passed=1018 failed=0 errors=0（BUILD: SUCCESS，211s/215s 两次全量一致）
2/4 演示 v2 四段链:     demo-v2-four-stage-flow VERDICT: PASS — 21 passed, 0 failed
3/4 v1 对照链:          v1-control-flow-check VERDICT: PASS — 13 passed, 0 failed
4/4 OpenAPI 校验:       check-openapi VERDICT: PASS — 5 passed, 0 failed
结构契约检查:           contract-checks VERDICT: PASS — 23 passed, 0 failed（§2.2 四契约 23 个锚点）
```

最终 VERDICT：**PASS**（62 项 CHECK 全部 PASS，0 failed）。

## 二、全量 pytest 与改造前后测试数变化

- 命令：`cd backend && python -m pytest tests --tb=short -p no:cacheprovider`（日志落盘 `verify/pytest_last_run.log`）
- 结果：**1018 passed / 0 failed / 0 errors**（2 warnings 为既有依赖告警：anyio CallSpec2 弃用、fitz FutureWarning，与 M28 无关）
- 测试数变化：**1003（基线 231a5b4）→ 1018（改造后）**，净 +15 = 新增 16 − 删除 1
  - 改名不影响数量；参数化拆分（1 个函数 2 个参数实例 → 2 个函数）collect 后 item 数不变
  - 数量守恒核算：1003 − 1（删除 test_check_prerequisites_v2_quality_requires_full_chain）+ 16（新增 test_v1_m28_drop_quality.py）= 1018 ✓

## 三、真实 v2 主链执行记录（21 项全 PASS）

进程内真实执行（fastapi.testclient + MemoryRepository，隔离逻辑复制 tests/conftest.py）：

| 环节 | 实测结果 |
| --- | --- |
| 创建 | POST /api/v1/tasks（X-Force-Mode: demo）→ 200，workflow_version=2 |
| 完成 | status=done，**progress=4**（v2 四段 done=len(steps)=4） |
| 详情 sections | 键集 `['product', 'insight', 'listing', 'compliance']`，**无 quality 键**，四段均非空 |
| 质检结论小节 | compliance 正文含 `## 质检结论（合规末段核验）`；product=未发现风险（pass）、insight/listing=需人工核验（manual_review ×2）；demo 无 risk 段，无「矛盾提示」行 |
| review 状态 | state=current，checks={product: pass, insight: manual_review, listing: manual_review}，version=[1,1,1]（demo 初次均 1） |
| 版本记录一致性 | 版本记录 version=1 content 与详情 compliance 正文**逐字符一致**（均含质检结论小节） |
| 导出选 quality 400 | sections=[quality] / contents.quality / versions.quality 三入口均 400 VALIDATION_ERROR，field=sections.quality，message=「v2 流程没有 quality 段，无法导出该段落」；versions 校验先于既有段合法性校验 |
| 改写链 400 | PATCH sections/quality → 400 field=section；restore → 400；DELETE revisions → 400；POST quality/recheck → 400 VALIDATION_ERROR「v2 流程没有 quality 段」；retry from_stage=quality → 400 field=from_stage「不支持的起始段：quality」（stages_for 版本化白名单自动拦截） |
| 零写入 | 上述 400 系列后 review 仍 state=current、checks 逐项不变 |
| 快照段集版本化 | 红黄行全部已确认（pending_count=0）→ compliance/recheck 200 → export versions 四新段（product/insight/listing/compliance=1）→ 200 markdown（导出 effective=snapshot_sections_for(2) 与 v2 快照两端一致）→ 当前版导出 200 |

## 四、真实 v1 对照链执行记录（13 项全 PASS）

| 环节 | 实测结果 |
| --- | --- |
| 种子降级 | create_task（默认 v2）后 update_task(workflow_version=1) 生效，流水线执行前降级 |
| 完成 | status=done，**progress=4**（v1 旧四步 insight/listing/compliance/quality） |
| 详情 sections | 键集 `['product', 'insight', 'listing', 'compliance', 'quality']` 与现状逐字符一致，**quality 段正常生成**（411 字符） |
| 合规重算 | compliance/recheck → 200（v1 分支仍用 SECTION_NAMES 旧四段快照） |
| 导出 | versions 旧四段（insight/listing/compliance/quality=1）→ 200（M8c 契约不漂移）；export sections=[quality] → 200（v1 五段白名单 quality 照旧允许） |
| 改写/重算 | PATCH sections/quality → 200；POST quality/recheck → 200 |
| 重试 | retry from_stage=quality → 200，重试后 status=done、quality 非空（旧白名单含 quality，语义不变） |
| 快照段集 | v1 recheck 快照 section_versions 仍为旧四段 {insight:1, listing:1, compliance:1, quality:1} |

## 五、openapi 变化

- 重导出命令：`python scripts/export_openapi.py`（仓库根转发脚本，重写 docs/api/openapi.json，未手动改 JSON）
- **paths 数量不变：80 → 80**（M27 后基线，M28 无新端点）
- **TaskDetailData.properties.sections.description 新增**：「段落正文：v2 任务为 product/insight/listing/compliance 四段（M28 起 v2 流程无 quality 段）；v1 任务为 product 空段占位 + insight/listing/compliance/quality 五段」（M28 前该字段无 description）
- TaskDetailOut.properties.task.$ref = `#/components/schemas/TaskDetailData`，引用链不变

## 六、按任务改动清单

### T1 域层四段化（C-V2-STAGES@1）

| 文件 | 改动 |
| --- | --- |
| backend/app/domain/pipeline.py | `PIPELINE_STAGES_V2` 收窄为 ("product", "insight", "listing", "compliance")，`STAGE_PREREQUISITES_V2` 删 quality 条目；v1 `PIPELINE_STAGES` / `STAGE_PREREQUISITES` 逐字符不动。新增 `snapshot_sections_for(workflow_version)`（2 → v2 四段，其余 → SECTION_NAMES）。`run_demo_pipeline`：v2 组装四步不含 quality patch、compliance 步版本记录改 `compliance_markdown(first_content, checks=review_checks or None)`；`write_compliance_snapshot` 段集按任务版本。`run_pipeline`：v2 compliance 段 add_revision 带 checks；v1 quality 分支保留。done 时 progress=len(steps) |
| backend/app/domain/compliance.py | `compliance_markdown(rows, checks=None)`：checks 为三检查 dict 时追加「质检结论（合规末段核验）」小节（三行状态汇总 + risk 段矛盾提示行）；**checks=None 输出与现状逐字符一致**。`recheck_compliance_business` 快照段集改用 snapshot_sections_for（v1 分支仍用 SECTION_NAMES） |
| backend/app/storage/repository.py | `commit_compliance_recheck` 加第 7 参数 `section_versions: dict`（Memory/Sql 两实现同步），快照段集由调用方按版本组装（storage 不 import domain 约束保持）；`_RECHECK_SNAPSHOT_SECTIONS` 常量删除 |

### T2 API 层 v2 无 quality（C-V2-API@1）

| 文件 | 改动 |
| --- | --- |
| backend/app/api/v1/tasks_v1.py | `get_task_v1` sections 版本化：v2 只出四键（无 quality）、compliance 值 `compliance_markdown(rows, checks=<review checks if state=="current" and checks 非空 else None>)`；v1 组装与现状逐字符一致。export 路由：v2 请求 sections/versions/contents 任一出现 quality → 400（field=sections.quality；versions 校验先于段合法性校验）；versions 分支 effective 改用 snapshot_sections_for(workflow_version)；v1 三处均不加校验 |
| backend/app/api/v1/sections_v1.py | 新增共享校验 `_reject_quality_for_v2(task)`：v2 → ApiError("VALIDATION_ERROR", "v2 流程没有 quality 段", 400, {"field": "section"})；PATCH sections/quality、restore、DELETE revisions、POST quality/recheck 四入口在既有 WRITABLE/存在性校验之前判版本 |
| backend/app/domain/revision.py | `recheck_quality_business` 开头加版本校验：workflow_version==2 → {"status": 400, "ok": False, "error": "v2 流程没有 quality 段"}（路由层映射 VALIDATION_ERROR）。`SECTION_ORDER` 与 `_mark_downstream` 未动 |

### T3 测试适配、新增用例与 openapi（C-TEST-ADAPT@1 / C-OPENAPI@1）

| 文件 | 改动 |
| --- | --- |
| backend/tests/api/test_v1_m28_drop_quality.py | **新增文件，16 个用例**（≥12 达标）：test_v2_demo_pipeline_writes_four_sections_and_progress_four、test_v2_detail_sections_exclude_quality_key_and_v1_includes_it、test_v2_detail_compliance_markdown_includes_review_conclusion、test_v2_pending_and_stale_review_detail_has_no_conclusion、test_v2_stream_emits_four_section_events、test_v2_export_rejects_quality_in_sections、test_v2_export_rejects_quality_in_versions_before_section_check、test_v2_export_rejects_quality_in_contents、test_v2_export_versions_matches_v2_snapshot_sections、test_v1_export_versions_keeps_legacy_snapshot_sections、test_v2_retry_from_quality_stage_rejected_400、test_v2_quality_revision_endpoints_rejected_400、test_v2_quality_recheck_endpoint_rejected_400、test_v1_degraded_demo_pipeline_keeps_legacy_four_stage_flow、test_v2_recheck_appends_snapshot_with_v2_sections、test_v1_recheck_keeps_legacy_snapshot_sections |
| backend/app/api/v1/schemas.py | TaskDetailData.sections 加 `Field(description=...)`——**纯文档元数据改动（C-OPENAPI@1 契约要求的说明源头），零行为变化**；openapi 重导出即由该 description 生成 |
| docs/api/openapi.json | 重导出生成物（见第五节） |

## 七、删改测试清单（C-TEST-ADAPT@1：逐条列出，不悄悄删）

### 删除（1 个）

| 原用例 | 理由 |
| --- | --- |
| backend/tests/unit/test_m24a_pipeline.py::test_check_prerequisites_v2_quality_requires_full_chain | M28 删除 STAGE_PREREQUISITES_V2 的 quality 条目，v2 无 quality 段，「quality 前置为四段全链」场景已不存在；等价验收点由新增用例 test_v2_retry_from_quality_stage_rejected_400（from_stage=quality → 400）承接 |

### 改名（2 个）

| 原名 | 新名 |
| --- | --- |
| test_v1_m24a_workflow_v2.py::test_v2_demo_run_writes_five_sections_with_progress_five | test_v2_demo_run_writes_four_sections_with_progress_four（断言同步：progress=4、四段、无 quality 键） |
| unit/test_m24a_pipeline.py::test_run_demo_pipeline_v2_writes_five_sections | test_run_demo_pipeline_v2_writes_four_sections（断言同步：progress=4、result/revisions 无 quality、快照四新段） |

### 参数化拆分（1 → 2）

| 原用例 | 拆分结果 |
| --- | --- |
| test_v1_m8b.py::test_retry_after_section_failure_keeps_previous_sections（参数化 fail_section=compliance/quality 两例） | test_retry_after_compliance_failure_keeps_previous_sections（v2 语义：只重跑 compliance）+ test_retry_after_quality_failure_keeps_previous_sections（v1 降级种子，旧四段语义保持，行为断言不放松） |

### 适配（T3 报告口径 22 处；本任务按 git diff 逐文件独立核对，12 个文件清单如下）

| 文件 | 适配内容 |
| --- | --- |
| backend/tests/api/test_sse.py | `_seed_task` 种子显式降级 v1（段序列断言保持旧四段语义） |
| backend/tests/api/test_v1_endpoints.py | test_v1_detail_and_compliance_export_flow 降级 v1 + 补 quality 段内容 |
| backend/tests/api/test_v1_m24a_workflow_v2.py | STAGES_V2 常量五段→四段；demo 用例断言 progress=5→4、新增无 quality 键断言（改名用例内部） |
| backend/tests/api/test_v1_m27_compliance_review.py | test_demo_snapshot_carries_checks 与 test_real_pipeline_writes_current_review 快照段集改 `snapshot_sections_for(2)`；test_revise_product_marks_stale 的 needs_review 改三段（无 quality） |
| backend/tests/api/test_v1_m4a.py | `_create_task` 降级 v1 + 补 quality 段 + 置版本 1（恢复 M4a 旧语义种子）；test_quality_recheck_clears_needs_review 空任务显式降级（「前两段未生成」400 是 v1 语义） |
| backend/tests/api/test_v1_m8b.py | test_retry_defaults_to_failed_stage 降级（failed_stage=quality 属 v1 语义）；insight 失败重试用例改三段断言（无 quality、详情无 quality 键）；listing 失败重试用例 spy.written 改两段；stream 用例断点从 quality 改 compliance、段序列改四段；test_real_mode_retry_resumes_from_failed_stage 加降级 wrapper（见第九节局限 2） |
| backend/tests/golden/test_demo_pipeline.py | 新增 autouse fixture `_golden_runs_as_v1`：旧 /api 入口的演示流水线执行前降级 v1（golden 断言旧四段语义，us_316 快照不漂移） |
| backend/tests/unit/test_compliance_snapshot.py | 新增 FULL_V2 常量；demo 快照与 recheck 快照断言改四新段（snapshot_sections_for(2)） |
| backend/tests/unit/test_llm_call.py | 段上下文序列期望改四段（product/insight/listing/compliance）；quality_check stub 断言 v2 不调用（quality_contexts == []） |
| backend/tests/unit/test_m10_rules.py | 快照段集断言改按任务版本（snapshot_sections_for(2) 四新段） |
| backend/tests/unit/test_m24a_pipeline.py | STAGES_V2 常量四段；前置表断言删 quality 条目并新增「quality not in」双断言；demo/真实流水线用例断言 progress=4、calls 不含 quality、快照四新段（另含上述 1 删除 + 1 改名） |
| backend/tests/unit/test_m4a_domain.py | quality 重算两个用例种子显式降级 v1（保持旧行为断言） |

说明：适配点粒度口径不同（单用例内多断言改动计 1 处或拆开计数），故 diff 独立核对结果与 T3 报告口径 22 处存在粒度差异；逐文件清单为准，覆盖点完全一致（v1 种子降级、v2 四段化、快照段集版本化、needs_review 三段、quality 不调用）。所有适配均为种子/断言目标调整，**无断言放松**：失败路径断言（400、错误文案、field）全部保留并新增，v1 旧行为断言经降级种子原样保持。

## 八、三条红线自检

### 红线 ①：v1 路径逐字符不变 — 通过

- 结构锚点：`PIPELINE_STAGES` / `SECTION_NAMES` / `SECTION_ORDER` / `WRITABLE_SECTIONS` 四个 v1 常量 grep 逐字符命中（contract_checks PASS）。
- 行为证据：v1 对照链 13 项全 PASS（quality 段生成、改写、重算、导出五段白名单、versions 旧四段快照、from_stage=quality 重试）。
- `compliance_markdown` checks=None 输出逐字符不变：v1 详情组装走不带 checks 的 else 分支、v1 全部调用点不变；golden（us_316 快照不漂移）与 M8c 历史导出测试全绿。

### 红线 ②：未为过测试改实现 — 通过

- 实现改动逐条对应 design.md §2.2 冻结契约（四段常量、snapshot_sections_for、质检结论小节、导出三入口 400、改写链 400、recheck 版本校验、section_versions 参数），无契约外行为变更。
- 测试侧只改种子与断言目标（C-TEST-ADAPT@1 纪律），新增 16 个用例断言的是契约行为本身（400 文案/field 冻结值、progress=4、四段键集、快照段集）。
- schemas.py 的 Field description 为 C-OPENAPI@1 契约要求（R5「sections 说明更新」），纯 schema 文档字段，无运行时行为。

### 红线 ③：删改清单完整 — 通过

- 删除 1、改名 2、参数化拆分 1→2、适配逐文件清单全部列于第七节，无悄悄删；测试数守恒核算（1003 − 1 + 16 = 1018）与 pytest 实测一致。

## 九、局限说明

1. **ruff 未执行**：本验收只运行 pytest 全量、行为脚本与结构检查，未运行 ruff/lint。
2. **golden/m8b 降级 wrapper 的 monkeypatch 方案**：golden 的 `_golden_runs_as_v1` autouse fixture 将 `legacy_tasks.run_demo_pipeline` monkeypatch 为 wrapper（执行前 `update_task(workflow_version=1)` 再调用原函数）；m8b 的 `test_real_mode_retry_resumes_from_failed_stage` 对 `tasks_v1.run_pipeline` 采用同模式 wrapper（首跑与重试各降级一次，重复 update 幂等无害）。方案只在测试进程内生效、不触碰生产代码路径，目的：旧 /api 与真实模式入口默认创建 v2，而这两组测试断言的是旧四段语义（golden 快照不漂移），须在流水线执行前降级种子。
3. **T4 验收脚本 3 处缺陷由 T5 执行中发现并修复**（修复均为脚本问题，非实现缺陷，修复后全部重跑）：
   - demo_v2_four_stage_flow.py：版本记录一致性断言字段选错（revisions 接口 `current=result[section]` 对 compliance 段是 rows 列表而非 markdown 字符串，恒不等）——改为以 history 中 version=1 的 content 比较（探针 `.resultverify/probe_revision_current.py` 真实执行证实实现正确：版本记录与详情正文逐字符一致）；httpx 0.28.1 的 `delete()` 不接受 json 正文 → 改 `request("DELETE", ...)`。
   - check_openapi.sh：git-bash 的 POSIX 路径（/e/...）Windows 原生 Python 无法打开 → `cygpath -m` 转换。
   - check_openapi_impl.py：`$ref` 结构假设错误（实际是直接 `$ref` 而非 `allOf[0].$ref` 包装）→ 两种结构兼容。
   - contract_checks.sh：5 个锚点与实现实际措辞有出入（类型注解、变量名 first_content/checks、共享校验函数 `_reject_quality_for_v2` 字面量 1 处、目录递归计数）→ 按实际实现措辞修正锚点，语义与契约一致。
4. **SSE 流式链路**不在行为脚本范围（testclient 不含流式断言），流式四段事件由 pytest 用例 test_v2_stream_emits_four_section_events / test_stream_reports_restored_section_events 覆盖。
5. pytest 2 个 warnings 为既有依赖告警（anyio CallSpec2、fitz FutureWarning），与 M28 无关。

## 十、停等人工确认

验收 VERDICT: PASS。工作区含 M28 全部改动（backend 7 个实现文件 + 10 个测试文件 + 1 个新增测试文件 + schemas.py 文档改动 + docs/api/openapi.json 重导出 + verify 验收脚本集），未 commit、未推送。等待人工确认后再合入。