# M24a 验收脚本集（T5 产出，T6 执行）

平台：win32 + git-bash，Python 3.13.15。环境可行性结论见 `env_check.json`（verdict: full）。

## 脚本清单

| 脚本 | 用途 | 验收依据 |
| --- | --- | --- |
| `run_all.sh` | 一键编排：按序执行下面全部脚本并汇总判定 | R5 全部 |
| `run_pytest.sh` | 全量 pytest（在 backend 下执行，日志落 `pytest_last_run.log`，判定 0 failed） | R5 / C-TEST-ADAPT@1 |
| `demo_v2_flow.py` | 演示模式 v2 全流程：创建 → workflow_version=2 → 五段有内容 → product ≥300 字符且含四节标题 | R1/R2/R5，C-STORAGE-VERSION@1、C-PIPELINE-STAGES@1、C-AGENT-PRODUCT@1、C-API-TASK-VERSION@1 |
| `seed_v1_task.py` | 旧任务降级构造（update_task(workflow_version=1) 后跑旧四段）：四段正常读、sections.product==""、from_stage=product 400 | R3/R5，C-STORAGE-VERSION@1、C-PIPELINE-STAGES@1、C-API-TASK-VERSION@1 |
| `retry_v2_breakpoint.py` | v2 断点重试：from_stage=listing 重试后 product/insight 保留；v2 白名单含 product | R5，C-API-TASK-VERSION@1、C-PIPELINE-STAGES@1 |
| `check_openapi.sh` | 重导出 OpenAPI（`python scripts/export_openapi.py`）并校验产物 | C-OPENAPI-SCHEMA@1 |
| `check_openapi_impl.py` | 上者的校验实现：paths==68、六个新 schema、TaskBriefOut 含 workflow_version | C-OPENAPI-SCHEMA@1 |
| `contract_checks.sh` | 结构性 grep 契约检查（每条注明契约 ID），须在实现合入后运行 | design.md §2.2 全部契约 |
| `_common.py` | 共享骨架：路径定位、conftest 同款环境隔离、TestClient、Checker 判定收集 | - |

## 执行方式

```bash
# 一键执行（推荐，T6 入口）：
bash .codeartsdoer/plans/m24a-workflow-v2/verify/run_all.sh

# 或逐个执行（均可在任意工作目录运行）：
python .codeartsdoer/plans/m24a-workflow-v2/verify/demo_v2_flow.py
python .codeartsdoer/plans/m24a-workflow-v2/verify/seed_v1_task.py
python .codeartsdoer/plans/m24a-workflow-v2/verify/retry_v2_breakpoint.py
bash .codeartsdoer/plans/m24a-workflow-v2/verify/run_pytest.sh
bash .codeartsdoer/plans/m24a-workflow-v2/verify/check_openapi.sh
bash .codeartsdoer/plans/m24a-workflow-v2/verify/contract_checks.sh
```

## 判定格式（机器可解析）

- 单条检查：`CHECK <契约ID> <检查项>: PASS|FAIL — <证据>`
- 脚本级结论：`<脚本名> VERDICT: PASS|FAIL — N passed, M failed`，退出码 0/1
- pytest 判定行：`PYTEST: OK|FAILED — passed=N failed=M errors=E` 与 `BUILD: SUCCESS|FAILURE`

## 注意事项

1. pytest 必须在 `backend/` 目录下执行（`pythonpath=["."]` 在 `backend/pyproject.toml`）——`run_pytest.sh` 已处理。
2. 行为脚本通过 `fastapi.testclient` 进程内执行，隔离逻辑复制 `backend/tests/conftest.py`（先 load_dotenv 再清空外部键、固定内存仓储），不依赖外部数据库与 LLM。
3. `contract_checks.sh` 为结构性检查；语义契约已在脚本内以 `NEEDS_DYNAMIC_VERIFICATION` 注明覆盖方式（行为脚本 / pytest），不得用 grep 臆造语义判定。
4. 本目录脚本只做验收执行与判定，不做实现修复；FAIL 项由 T6 如实记录进交付日志。