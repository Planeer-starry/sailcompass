# M27 交付日志：compliance_review 模型辅助核验（feat/m27-compliance-review）

- 日期：2026-12-03
- 分支 / worktree：feat/m27-compliance-review / m27-wt（基线 a6b959f / 949 passed）
- 执行：T8 验收执行（真实运行 T7 验收脚本集 `.codeartsdoer/plans/m27-compliance-review/verify/`，env_check.json verdict=full）
- 一键编排：`bash .codeartsdoer/plans/m27-compliance-review/verify/run_all.sh`（本机 git-bash 实跑）

## 1. 总判定

**VERDICT: PASS** —— 全量 pytest 0 failed；行为验收（demo v2 全流程 state 链 20/0、v1 任务对照 7/0）全部通过；openapi 四项验收点实质通过（重导出成功、paths=79 不变、TaskDetailData 含 compliance_review、TaskDetailOut→TaskDetailData 引用链成立）。脚本输出中的 3 个 FAIL 经逐项调查均为脚本模式/平台问题（见 §8），非实现缺陷，不列为 bug。

## 2. 全量 pytest 结果（R6）

- 命令：`cd backend && python -m pytest tests --tb=short -p no:cacheprovider`（run_pytest.sh，日志落盘 `verify/pytest_last_run.log`）
- 结果：**977 passed, 0 failed, 0 errors**（274.66s）
- 判定行：`PYTEST: OK — passed=977 failed=0 errors=0`；`BUILD: SUCCESS`
- 构成：949 基线全绿 + T6 新增 28 个用例（`pytest --collect-only tests/api/test_v1_m27_compliance_review.py` 实测 collected 28，≥20 达标）
- C-TEST-ADAPT@1：既有用例按契约演进适配后行为断言不放松，全量 0 failed 证实

## 3. 真实 state 变化链（demo_v2_review_flow.py，20 passed / 0 failed）

演示模式 v2 全流程，fastapi.testclient 进程内真实执行（REPOSITORY_BACKEND=memory），每步均有一条 CHECK 证据行：

| # | 操作 | 实测结果 |
| --- | --- | --- |
| 1 | 仓储直建 v2 任务（不跑流水线）→ GET 详情 | compliance_review = `{"state": "pending", "checks": {}}` |
| 2 | POST export（pending） | **422**，`code=COMPLIANCE_REVIEW_PENDING`，message=「等待合规检测完成对前三步的核验」 |
| 3 | POST /api/v1/tasks（X-Force-Mode: demo）→ 流水线 done | workflow_version=2，status=done，state=**current** |
| 4 | 三 checks 结构 | product=pass，insight=manual_review，listing=manual_review；summary 全部非空中文；三段 version 均=1（demo 初次） |
| 5 | PATCH sections/listing 改写正文 | 200，state→**stale**，checks 保留原值（status/summary/version 逐项相等） |
| 6 | POST export（stale，红黄行仍待处理） | **422**，`code=COMPLIANCE_REVIEW_STALE`，message=「前三步内容已更新，请重新核验后导出」——红黄待处理时错误码仍为 REVIEW_STALE，证实 review 门槛先于红黄门槛（R5） |
| 7 | POST compliance/recheck | 200，响应保持 `{rows, preserved}` 形状；state→**current**；listing.checks.version=2 == 段当前版本 2（v_after 语义） |
| 8 | 红黄行全部置「已确认」→ POST export | pending_count=0，export **200**，content-type=text/markdown |
| 9 | PATCH sections/product 改写（M27 放开） | 200，state→**stale**（product 段可改写且触发核验失效） |
| 10 | 再 PATCH sections/insight（幂等） | 仍 stale，checks 不变（current→stale 单向，不重复写） |

## 4. v1 任务对照（v1_task_review_check.py，7 passed / 0 failed）

按 C-TEST-ADAPT@1 纪律：进程内 create_task 后 `update_task(workflow_version=1)` 显式降级，降级先于流水线，按 v1 四段（insight/listing/compliance/quality）执行：

- v1 任务 done 后详情 `compliance_review=None`（不产生任何 review 写入）
- v1 改写 listing 成功且 review 仍 None（改写路径不写 review）
- 红黄行处理完 → export **200**（v1 导出不受新门槛影响，content-type=text/markdown）
- v1 recheck 200，响应形状 rows/preserved 保持，review 仍 None（不生成 checks）
- v1 快照 `get_compliance_snapshot` 返回 dict 含 `checks` 键且为 None（checks_json 缺省语义）

## 5. OpenAPI 变化（C-OPENAPI-SCHEMA@1）

- 执行 `python scripts/export_openapi.py` 重导出 `docs/api/openapi.json`（生成物，未手动改 JSON）
- **paths=79，与重导出前及 M25 后基线一致**（M27 无新端点，recheck 为既有端点）
- `TaskDetailData.properties` 含 **compliance_review**；键集 = ['compliance_review', 'compliance_rows', 'created', 'demo', 'demo_notice', 'error', 'id', 'info', 'needs_review', 'opportunity_recommendation', 'opportunity_score', 'progress', 'sections', 'stage', 'status', 'workflow_version']
- `TaskDetailOut.properties.task.$ref = "#/components/schemas/TaskDetailData"`（引用链不变）

## 6. 按任务改动清单

| 任务 | 改动文件（write set） | 要点 |
| --- | --- | --- |
| T1 存储层 | backend/app/storage/models.py；backend/app/storage/db.py；backend/app/storage/repository.py | Task 加 `compliance_review_json` 列、ComplianceSnapshot 加 `checks_json` 列；db.py 两处幂等补列（M27 注释，sqlite ADD COLUMN / postgresql IF NOT EXISTS）；双仓储 get_task 返回 `compliance_review`（v2 列空默认 `{"state": "pending", "checks": {}}`、v1 None、脏 JSON 按 pending 回退且保留原始串记日志）、update_task 支持 compliance_review 键（dict 序列化存列 / None 置 NULL）、快照加 checks 参数与返回、新增 `commit_compliance_recheck` 组合方法（单锁/单 session 内 append+set_section_time+快照+review+清 compliance 待复核标记） |
| T2 核验生成 | backend/app/domain/pipeline.py；backend/app/agents/pipeline_agents.py；backend/app/agents/prompts/compliance.md；backend/app/demo/builder.py | compliance_check 加 `review_context` 参数与二元/三元组返回（解析失败降级 manual_review 不编造 pass）；compliance.md 保留 v1 数组格式段并新增「v2 逐段核验」输出格式；builder 新增纯函数 `demo_compliance_review`；pipeline 初次 compliance patch 带 review 写 current、重试 done 时对前三段单次 update_task 置 stale（失败吞并记日志不阻塞）；write_compliance_snapshot 透传 checks；v1 路径逐字符不变 |
| T3 recheck 改造 | backend/app/domain/compliance.py；backend/app/api/v1/compliance_v1.py | v2 分支 v_before/v_after 版本对比、409 `COMPLIANCE_RECHECK_CONFLICT` 零写入、demo 取 demo_compliance_review、成功经 commit_compliance_recheck 提交 review=current、前三段缺失 400；API 错误码映射加 409；响应保持 `{rows, preserved}` |
| T4 置 stale + product 放开 | backend/app/domain/revision.py；backend/app/api/v1/sections_v1.py | WRITABLE_SECTIONS 加 product（首位）；SECTION_ORDER 加 product 前缀；revise 成功路径经 `_stale_review` 共享辅助函数在同一次 update_task 中与 needs_review 一并置 stale；restore_business 成功路径置 stale；仅 current→stale（pending/stale/v1 幂等不写）；delete_revisions 不触发 |
| T5 API 详情 + 导出门槛 | backend/app/api/v1/tasks_v1.py；backend/app/api/v1/schemas.py | get_task_v1 详情加 `compliance_review` 键（v1 为 None）；TaskDetailData 加 `compliance_review: dict | None = None`；export 当前版分支先于红黄门槛加 pending/stale 两个 422（COMPLIANCE_REVIEW_PENDING / COMPLIANCE_REVIEW_STALE）；versions 分支与 v1 不加门槛 |
| T6 测试与 openapi | backend/tests/api/test_v1_m27_compliance_review.py（新增 28 用例）；既有用例适配；docs/api/openapi.json（重导出） | 覆盖初次 pending / 完成 current / 三 checks 结构 / 改写三段各自置 stale / 回退置 stale / 重试重算置 stale / recheck 恢复 current / recheck 期间版本变化 409 / 跨段矛盾入风险明细 / 导出 pending·stale 422 / current+红黄未处理 422 / v1 任务不受影响 / 演示模式有 review / product 改写放开 |

**T6 实施中发现并修复的两个实现缺陷（如实记录）**：

1. **repository.py 双仓储 `append_result` 未识别 `compliance_review` 键**。根因：`run_demo_pipeline` 初次核验是把 review 并入 compliance steps 的 append patch 一次性写入（`append_result(compliance=..., compliance_raw=..., ..., compliance_review=...)`），而存储层 append 路径只把未知键落入 result，未写任务级列——demo 任务 done 后 review 丢失。修复：memory/sql 双仓储 `_apply_append` 补 `elif key == "compliance_review"` 分支，与 update_task 同语义写 `compliance_review_json` 列（dict 深拷贝/序列化、None 置 NULL），不落 result/meta_result（repository.py 约 1055-1057 / 2041-2045 行，M27 注释）。
2. **pipeline.py demo 快照未透传 checks**。根因：demo 路径快照写入沿用 `write_compliance_snapshot(task_id, rules_version=...)` 旧签名调用，v2 初次核验的三 checks 没有随快照落库，违反 R1「三个检查结果对应到快照的 section_versions」。修复：demo compliance 段写入后取 `compliance_patch["compliance_review"]["checks"]` 作为 `snapshot_checks` 透传 `write_compliance_snapshot(..., checks=snapshot_checks)`，与真实路径一致（pipeline.py 约 178-182 行，M27 注释）。

两处修复均由 T6 用例（演示模式有 review / 三 checks 结构与快照对应）锁定，全量 pytest 977 passed 覆盖。

## 7. 契约遵循情况（design.md §2.2 七契约）

| 契约 | 结构检查 | 动态验证 | 结论 |
| --- | --- | --- | --- |
| C-REVIEW-STORE@1 | 8/8 PASS（双仓储同形状：`"compliance_review"` 9 处、`commit_compliance_recheck` 3 处、`checks_json` 4 处） | pending 默认结构 / v1 None / v1 快照 checks=None / commit 原子提交（recheck→current）实测通过 | 遵循 |
| C-REVIEW-GEN@1 | 8/8 PASS | demo 初次 current、三 checks 结构与 version=1、重试置 stale（pytest）、解析失败降级 manual_review（pytest） | 遵循 |
| C-REVIEW-RECHECK@1 | 3/3 PASS | recheck→current、v_after 语义、rows/preserved 形状、409（pytest mock 版本变化） | 遵循 |
| C-REVIEW-STALE@1 | 2/3 PASS；`revision-stale-writes` FAIL 为 grep 计数误报（见 §8） | 改写 listing/product→stale、checks 保留、stale 幂等、回退置 stale（pytest）、v1 不写 | 遵循 |
| C-REVIEW-API@1 | 4/4 PASS | pending/stale 422 原文、门槛先于红黄、current 200、v1 null 且导出不受影响 | 遵循 |
| C-OPENAPI-SCHEMA@1 | 重导出校验 3/4 PASS；`taskdetailout-ref` FAIL 为校验脚本 allOf 结构假设误报（见 §8） | paths 79 不变、TaskDetailData 含 compliance_review、$ref 直接引用成立 | 遵循 |
| C-TEST-ADAPT@1 | ——（纪律性契约） | 全量 977 passed 0 failed；v1 显式降级先例复用 | 遵循 |

## 8. 脚本 FAIL 项调查记录（均为脚本问题，非实现缺陷）

1. **check_openapi.sh 在本机 git-bash 下 FAIL**（`[Errno 2] No such file or directory: '/e/dev/.../openapi.json'`）：脚本内嵌 `python -c` 把 git-bash 的 `$ROOT`（MSYS 格式 `/e/dev/...`）展开进 Windows 原生 Python，原生 Python 无法识别 MSYS 路径——T7 脚本的 win32/git-bash 路径转换缺陷。处理：不改 T7 脚本，按脚本原逻辑等效真实执行（原生路径读基线 paths=79 → 仓库根实跑 `python scripts/export_openapi.py` → `check_openapi_impl.py` 传原生路径与基线 79），四项验收点全部落到实际执行。
2. **`taskdetailout-ref-taskdetaildata` FAIL**（$ref=''）：校验脚本假设 `TaskDetailOut.properties.task` 为 `allOf[0].$ref` 结构；实际 openapi.json 为直接引用 `{"$ref": "#/components/schemas/TaskDetailData"}`（已读产物确认）。引用链实质成立，判脚本结构假设误报。
3. **`C-REVIEW-STALE@1 revision-stale-writes` FAIL**（revision.py 中 `"stale"` 仅 1 处，要求 ≥2）：实现把「构造 stale review」抽成共享辅助函数 `_stale_review`（仅 current→stale、幂等、checks 保留），revise 成功路径（经 `_mark_downstream` 与 needs_review 同一次 update_task）与 restore_business 成功路径（其成功序列无 needs_review 写操作，单独一次 `update_task(compliance_review=stale)` 即唯一写操作）均调用该函数。字面量计数不反映两条路径覆盖，行为已由动态验证证实（改写/回退置 stale、幂等），判 grep 计数模式误报。

## 9. 诚实声明

**compliance_review 是模型辅助核验，不是人工认证。** 三段检查（product/insight/listing）由演示规则或语言模型按提示词生成，仅作辅助参考：

- 演示模式按固定规则生成：product=pass、insight=manual_review「演示数据无来源标注」、listing=manual_review「演示模式未接模型」，不调用模型、不编造 pass；
- 真实模型路径：证据不足一律 manual_review、不编造 pass；模型无法输出结构化核验结果时对应段降级 manual_review + 说明性 summary（解析失败也不编造 pass）；
- 状态门（pending/stale → 导出 422）只保证「核验动作已发生且对应最新内容」，不保证核验结论正确；pass 结论仍需人工复核后使用。

## 10. 局限说明

1. **ruff 未执行**：本阶段验收不含 lint（T7 环境未配置 ruff，验收范围以 pytest + 行为脚本 + 结构检查为准）。
2. **真实模型路径用 stub 验证**：真实模型生成路径的核验生成/降级/解析失败分支在 pytest 中以 stub 输出验证，未接入真实 LLM 服务；409（recheck 期间版本变化）同样由 mock 制造版本变化覆盖，单线程验收脚本无法自然制造竞态。
3. **`commit_compliance_recheck` 无独立单测**：该组合方法经 recheck 端到端路径（demo 全流程 + pytest recheck 用例）覆盖，未单独直接单测其回滚分支。
4. `check_openapi.sh` 的 MSYS 路径缺陷与 `check_openapi_impl.py` 的 allOf 结构假设未回改（不在 T8 write set），后续在本机 git-bash 直接重跑该脚本仍会失败，等效执行方式见 §8。

## 11. 停等人工确认

以上为 M27（compliance_review 模型辅助核验）全部验收项的真实执行结果，VERDICT: PASS。按任务要求停等人工确认后，方可进入合入流程。