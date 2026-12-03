# M27 验收脚本集（T7 产出，T8 执行）

平台：win32 + git-bash，Python 3.13.15 / pytest 9.2.0。环境可行性结论见 `env_check.json`（verdict: full）。

## 脚本清单

| 脚本 | 用途 | 验收依据 |
| --- | --- | --- |
| `run_all.sh` | 一键编排：按序执行下面全部脚本并汇总判定 | R6 全部 |
| `run_pytest.sh` | 全量 pytest（在 backend 下执行，日志落 `pytest_last_run.log`，判定 0 failed） | R6 / C-TEST-ADAPT@1 |
| `demo_v2_review_flow.py` | 演示模式 v2 全流程 state 链：创建→pending→done 后 current→改写 listing→stale→导出 422→recheck→current→导出 200→product 改写放开→stale 幂等 | R2/R3/R4/R5，C-REVIEW-STORE@1、C-REVIEW-GEN@1、C-REVIEW-RECHECK@1、C-REVIEW-STALE@1、C-REVIEW-API@1 |
| `v1_task_review_check.py` | v1 任务对照：详情 review=None、改写不写 review、导出 200 不受新门槛、recheck 无 checks、快照 checks 缺省 None | R1/R3/R4/R5，C-REVIEW-API@1、C-REVIEW-RECHECK@1、C-REVIEW-STALE@1、C-REVIEW-STORE@1 |
| `check_openapi.sh` | 重导出 OpenAPI（`python scripts/export_openapi.py`）并校验产物 | C-OPENAPI-SCHEMA@1 |
| `check_openapi_impl.py` | 上者的校验实现：paths 与重导出前一致且等于基线 79、TaskDetailOut→TaskDetailData 引用链、TaskDetailData 含 compliance_review | C-OPENAPI-SCHEMA@1 |
| `contract_checks.sh` | 结构性 grep 契约检查（每条注明契约 ID），须在实现合入后运行 | design.md §2.2 全部契约 |
| `_common.py` | 共享骨架：路径定位、conftest 同款环境隔离、TestClient、Checker 判定收集、checks 摘要对比、红黄行处理 | - |

## 执行方式

```bash
# 一键执行（推荐，T8 入口）：
bash .codeartsdoer/plans/m27-compliance-review/verify/run_all.sh

# 或逐个执行（均可在任意工作目录运行）：
python .codeartsdoer/plans/m27-compliance-review/verify/demo_v2_review_flow.py
python .codeartsdoer/plans/m27-compliance-review/verify/v1_task_review_check.py
bash .codeartsdoer/plans/m27-compliance-review/verify/run_pytest.sh
bash .codeartsdoer/plans/m27-compliance-review/verify/check_openapi.sh
bash .codeartsdoer/plans/m27-compliance-review/verify/contract_checks.sh
```

## 判定格式（机器可解析）

- 单条检查：`CHECK <契约ID> <检查项>: PASS|FAIL — <证据>`
- 脚本级结论：`<脚本名> VERDICT: PASS|FAIL — N passed, M failed`，退出码 0/1
- pytest 判定行：`PYTEST: OK|FAILED — passed=N failed=M errors=E` 与 `BUILD: SUCCESS|FAILURE`
- openapi 基线：重导出前 paths 数在 `check_openapi.sh` 中动态记录并与重导出后对比

## 注意事项

1. pytest 必须在 `backend/` 目录下执行（`pythonpath=["."]` 在 `backend/pyproject.toml`）——`run_pytest.sh` 已处理；且**不得叠加 `-q`**（addopts 已含 `-q`，叠加会抑制统计行），命令为 `python -m pytest tests --tb=short -p no:cacheprovider`。
2. 行为脚本通过 `fastapi.testclient` 进程内执行，隔离逻辑复制 `backend/tests/conftest.py`（先 load_dotenv 再清空外部键、固定内存仓储），不依赖外部数据库与 LLM。
3. 「创建→pending」前态在 TestClient 内无法经创建 API 观测（后台流水线随响应同步执行完），故用仓储直接建 v2 任务（不跑流水线）再走 GET 详情 / POST export 真实 API 层断言 pending 默认结构与 422。
4. 「导出 stale 422」断言特意安排在红黄行仍待处理时发起：错误码为 `COMPLIANCE_REVIEW_STALE` 而非 `COMPLIANCE_PENDING` 即同时证明 review 门槛先于红黄门槛（R5）。导出 200 前需先把红黄行全部置「已确认」。
5. recheck 409（核验期间版本变化零写入）与跨段矛盾入风险明细需要 mock 版本变化或模型输出，单线程验收脚本无法自然制造竞态，由 T6 的 pytest 用例覆盖；`contract_checks.sh` 的 `NEEDS_DYNAMIC_VERIFICATION` 注释已注明全部分工。
6. `contract_checks.sh` 为结构性检查；语义契约不得用 grep 臆造判定。本目录脚本只做验收执行与判定，不做实现修复；FAIL 项由 T8 如实记录进交付日志。
7. openapi 基线 paths=79（M25 后当前分支值）。若重导出后数量不等，先人工对照契约确认端点变化，再判定 PASS/FAIL。