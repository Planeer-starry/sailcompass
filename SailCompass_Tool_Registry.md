# SailCompass 3.0 · Tool Registry（工具注册中心）

> 代码：`backend/app/domain/tool_registry.py`；查询：`GET /api/v1/agent/tools`（需登录）。
> 当前是**静态受限注册表**，不是模型可自行注册的工具平台。

## 字段

`tool_name, display_name, description, input_schema, output_schema, required_permissions,
side_effect_level("none"|"generate"), approval_required, timeout_seconds, estimated_cost(恒 null),
enabled, version("1"), dependencies[], kind("tool"|"agent"|"catalog_only")`；
`catalog_only` 条目带 `unavailable_reason`。

## enabled=true（11，Planner 可调度）

| tool_name | 说明 | 副作用 | 需确认 | 超时(s) |
|---|---|---|---|---:|
| project.read | 读取当前项目基础资料 | none | 否 | 5 |
| evidence.read | 检索本人项目资料/文档摘录/已核验规则，返回 citations | none | 否 | 10 |
| market.read / listing.read / gallery.read / brand.read / risk.read | 读取当前版本报告摘录 / 图片计数 / 品牌方案 / 审查状态 | none | 否 | 5 |
| product, insight, listing, compliance | 四 Agent 步骤（只有完整 REPORT 链可执行，compliance 不可跳过） | generate | 是 | 300 |

输入 Schema（全部工具）：`{"type":"object","properties":{"source":{"type":"string","enum":["current_project"]}},"required":["source"],"additionalProperties":false}`。

## enabled=false（10，目录登记：服务存在但未接入受限计划执行）

`competitor.analysis, sales.forecast, profit.calculate, warehouse.risk, translate.text,
brand.operations, image.generate, certificate.verify, report.export, product.selection`

→ `enabled:false, kind:"catalog_only", unavailable_reason:"尚未接入受限计划执行（请在对应工具页面使用）"`。
**不得**把它们的 enabled 当可执行，也不得用模型文本冒充其结果。

## 校验函数

`tool_registry.validate_arguments(name, arguments)` → `[]` 或 `["UNKNOWN_TOOL…"|"TOOL_DISABLED…"|"MISSING_ARGUMENT…"|"UNKNOWN_ARGUMENT…"|"INVALID_ARGUMENT…"]`。
`tool_registry.catalog(include_disabled=True)` / `get_tool(name)` / `summary()`。

## 测试

`tests/api/test_agent_registry.py::test_tools_catalog_requires_login_and_is_honest`、`test_registry_argument_validation`。


## Phase 5a-1 更新（统一注册中心）

- `tool_registry.py` 成为唯一来源：`openai_tools()` 导出 4 个 FC 工具的 OpenAI JSON Schema；`validate_fc_arguments` / `execute_tool` 也在注册中心；`function_calling.py` 仅负责循环（`TOOL_SPECS == tool_registry.openai_tools()`）。
- FC 工具（`exposed_to_fc=true`）：`read_product_context`、`inventory_coverage`、`compliance_risk_query`、`evidence_read`（别名；planner 名 `evidence.read` 保留，映射 `FC_ALIASES`）。
- Planner 工具仍为 10 个（project.read/market.read/listing.read/gallery.read/brand.read/risk.read/product/insight/listing/compliance）+ evidence（见 FC 条目）→ catalog enabled=14。
- `summary()` 新增 `fc_tools`；每个条目新增 `exposed_to_fc`。`CATALOG_VERSION="2"`。


## Phase 5a-2 更新

- FC 工具 +1：`listing_generate`（`side_effect_level:"generate"`, `approval_required:true`, timeout 120s，输入可选 `requirement`）。
- 新增错误码 `CONFIRMATION_REQUIRED`（缺有效确认凭据时工具记录 rejected）。
- 现 FC 工具 5 个：read_product_context, inventory_coverage, compliance_risk_query, evidence_read, listing_generate。


## Phase 5a-2b 更新

- `listing_generate`：额度 = 当月 AI 分析额度（预留→结算/释放，账本 ai-call/v1）；幂等 digest = owner+project+tool+requirement；确认凭据绑定首次使用 digest。
- 新错误码：`PLAN_LIMIT_REACHED`、`CONFIRMATION_BINDING_MISMATCH`、`EMPTY_RESULT`。


## Phase 5a-2c 更新

- FC 工具 +1：`compliance_review`（generate / approval_required / 180s）。
- 幂等 digest：listing_generate = owner+project+tool+requirement+product/insight 版本；compliance_review = owner+project+tool+product/insight/listing 版本。
- 确认凭据按 tool 绑定 digest：同凭据同工具换参数 → `CONFIRMATION_BINDING_MISMATCH`；不同工具可依次使用同一确认。
- 新错误码：`AUDIT_STALE`。


## Phase 6b 更新

- `compliance_review` 输入新增可选 `auto_fix`（boolean，默认 true）；timeout 300s；digest 含 auto_fix。
- 自动纠错复用 `repair_agent_output` + 版本保存 + `run_standalone_audit` 复审，受 repair_budget()/120s/无进展限制。
