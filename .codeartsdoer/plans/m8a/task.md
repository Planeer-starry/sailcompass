# M8a 任务计划

## T1: 竞品域与出网安全层

- **Objective**: 在 `security_net.py` 中提供 SSRF 安全的页面抓取，并在新模块中实现竞品字段归一化、价差、演示示例与模型抽取/分析。
- **Requirements**: R1, R2
- **Write set**: `backend/app/security_net.py`, `backend/app/domain/competitors.py`, `backend/app/agents/prompts/competitor_extract.md`, `backend/app/agents/prompts/competitor_analysis.md`
- **Provides**: C-SAFE-FETCH@1, C-COMPETITOR-DOMAIN@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: `app.security_net.safe_fetch_page` / `UnsafePageError` / `PAGE_MAX_BYTES` / `PAGE_TIMEOUT` / `PAGE_REDIRECT_LIMIT` / `PAGE_ALLOWLIST_ENV`；`app.domain.competitors` 的 `normalize_product`、`normalize_quote`、`compute_price_difference`、`build_comparisons`、`normalize_extracted`、`normalize_analysis`、`parse_model_json`、`demo_product`、`demo_analysis`、`extract_product`、`analyze_products`、`FieldValidationError`、`CURRENCIES`、`MAX_NAME`、`MAX_TEXT`、`MAX_URL`、`MIN_COMPETITORS`、`MAX_COMPETITORS`；两份提示词文件。

## T2: 竞品与问答 v1 HTTP 层

- **Objective**: 新增竞品 import/compare 与 `/api/v1/ask` 端点，补齐请求模型、路由注册与限流路径识别。
- **Requirements**: R1, R2, R4
- **Write set**: `backend/app/api/v1/competitors.py`, `backend/app/api/v1/ask_v1.py`, `backend/app/api/v1/schemas.py`, `backend/app/api/v1/__init__.py`, `backend/app/security.py`
- **Provides**: C-COMPETITOR-HTTP@1, C-ASK-V1@1 (design.md §2.2)
- **Consumes**: C-SAFE-FETCH@1, C-COMPETITOR-DOMAIN@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `app.api.v1.competitors.router` 提供 `POST /api/v1/competitors/import`、`POST /api/v1/competitors/compare`；`app.api.v1.ask_v1.router` 提供 `POST /api/v1/ask`；`schemas.py` 的 `ComparisonProductModel`、`CompetitorImportRequest`、`CompetitorCompareRequest`；`__init__.py` 注册两个新 router；`security._V1_LLM_RE` 覆盖两条竞品路径。

## T3: 任务调用证据端点

- **Objective**: 仓储层暴露按任务查询的 `llm_call` 读取能力，并在任务路由新增 trace 端点。
- **Requirements**: R3
- **Write set**: `backend/app/storage/repository.py`, `backend/app/api/v1/tasks_v1.py`
- **Provides**: C-TRACE@1 (design.md §2.2)
- **Consumes**: none
- **Blocked by**: none
- **Deliverable**: `TaskRepository` / `MemoryRepository` / `SqlRepository` 的 `list_llm_calls(task_id)`；`app.api.v1.tasks_v1` 的 `GET /api/v1/tasks/{task_id}/trace` 返回 `{"calls": [...], "tools": {...}}`，任务不存在时 404。

## T4: 前端问答切到 v1

- **Objective**: `ask.ts` 改调 `/api/v1/ask`，同步更新对应单测断言。
- **Requirements**: R4, R5
- **Write set**: `frontend/src/api/endpoints/ask.ts`, `frontend/src/api/__tests__/endpoints.spec.ts`
- **Provides**: C-FRONTEND-ASK@1 (design.md §2.2)
- **Consumes**: C-ASK-V1@1 (design.md §2.2)
- **Blocked by**: none
- **Deliverable**: `ask()` 请求 `/api/v1/ask`（签名与 `AskResult` 不变）；`endpoints.spec.ts` 的 ask 两个用例断言 v1 路径与 `VALIDATION_ERROR` 归一。

## T5: 后端新增验收用例

- **Objective**: 按 C-M8A-TESTS@1 覆盖清单新增 ≥15 个后端用例（含 SSRF 拒绝）。
- **Requirements**: R1, R2, R3, R4, R6
- **Write set**: `backend/tests/api/test_v1_m8a.py`, `backend/tests/security/test_competitor_net.py`
- **Provides**: C-M8A-TESTS@1 (design.md §2.2)
- **Consumes**: C-SAFE-FETCH@1, C-COMPETITOR-DOMAIN@1, C-COMPETITOR-HTTP@1, C-ASK-V1@1, C-TRACE@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3 (evidence: 用例需导入并调用 `app.domain.competitors`、`app.api.v1.competitors`、`app.api.v1.ask_v1`、`app.api.v1.tasks_v1` 的真实符号，并执行 `python -m pytest` 验证通过；这些符号在 T1–T3 完成前不存在)
- **Deliverable**: `backend/tests/api/test_v1_m8a.py` 与 `backend/tests/security/test_competitor_net.py`，覆盖 C-M8A-TESTS@1 列出的 25 个场景（竞品 import/compare、ask v1、trace、旧路由兼容、openapi）。