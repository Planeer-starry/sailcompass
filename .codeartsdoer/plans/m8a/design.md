# 1. Requirements

## 1.1 Requirement Areas

### R1: 竞品链接导入
- When 前端提交 `POST /api/v1/competitors/import`，the 服务端 shall 按 SSRF 策略（仅 https、拒绝内网/保留地址、可选主机白名单、≤5MB、10s 超时）抓取公开页面并返回结构化产品资料。
- The 服务端 shall 复用现有 LLM 网关抽取 `name` / `quote` / `specs` / `selling_points`，`source_url` 取抓取后的最终 URL。
- If 演示模式（`X-Force-Mode: demo` 或文本模型未配置），the 服务端 shall 返回内置示例并标记 `demo: true`，不访问外网。
- If 抓取失败、页面不是 HTML 或模型抽取失败，the 服务端 shall 返回 422 与可直接展示的中文业务错误。
- If URL 非 https 或指向内网/保留地址，the 服务端 shall 返回 400 拒绝。
- The 服务端 shall 绝不返回原始 HTML 正文。

### R2: 竞品对比与 AI 分析
- When 前端提交 `POST /api/v1/competitors/compare`，the 服务端 shall 校验 `own_product` 与 1–4 个 `competitors` 的字段（`name` 1–100 字符、`specs`/`selling_points` ≤240 字符、`source_url` ≤2048、`quote` 币种在 USD/EUR/GBP/JPY/CAD/AUD/CNY/HKD 内、`amount_minor` 为非负整数）。
- The 服务端 shall 用 `amount_minor` 整数计算价差，返回 `status` ∈ `comparable|currency_mismatch|missing_quote`。
- When `analyze` 为 true，the 服务端 shall 返回 `analysis.summary`、`strengths`、`opportunities`、`caveats`，且每条证据的 `product_index` 指向真实输入（自家=0，竞品从 1 起）、`field` ∈ `quote|specs|selling_points` 且该字段在对应输入中有值。
- If 演示模式，the 服务端 shall 返回内置示例并标记 `demo: true`。
- If 模型不可用或返回空/无法解析的分析，the 服务端 shall 返回 503。

### R3: 任务模型调用证据
- When 前端请求 `GET /api/v1/tasks/{task_id}/trace`，the 服务端 shall 返回 `calls`（该任务的 `llm_call` 记录）与 `tools`（任务实际记录的工具证据）。
- If 任务不存在，the 服务端 shall 返回 404 统一错误结构。
- The 响应 shall 不含密钥、请求头或原始提示词。

### R4: 小罗盘问答 v1 化
- When 前端提交 `POST /api/v1/ask`，the 服务端 shall 校验 `question`（去首尾空白后 1–200 字符）与可选 `history`（≤6 条、`role` ∈ user/assistant、`content` 非空）。
- The 成功响应 shall 为 `{"answer": "...", "demo": false}`；演示模式 shall 返回 `demo: true`。
- If 输入无效，the 服务端 shall 返回 400；If 触发限流，shall 返回 429；If 模型不可用或回答为空，shall 返回 503。
- The 旧 `POST /api/ask` shall 保持既有请求/响应格式不变。
- The 前端 `ask.ts` shall 改调 `/api/v1/ask`。

### R5: 前端对齐与降级移除
- The 前端 `competitors.ts` shall 继续按既有类型消费 `product` 与 `analysis`，并保留 404 降级分支作为无害兜底。
- The 前端 `ask.ts` shall 不再依赖 v1 缺失时的旧路径降级。

### R6: 回归与验收证据
- 既有 207 个后端测试 shall 全部通过。
- The 变更 shall 新增 ≥15 个后端用例，覆盖 SSRF 拒绝、演示模式、503/400/429、trace 与旧路由兼容。
- The OpenAPI 导出 shall 新增 4 条路径。
- 验收输出与结论 shall 记录在 `docs/codearts-log/M8a-2026-12-01.md`。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 后端沿用既有分层：`api/v1/*` 只做 HTTP 关注点（校验、错误模型、响应组装），业务与外部访问放在 `domain/*` 与 `security_net.py`，模型调用复用 `agents.client`（`call_llm_messages` / `load_prompt`）与 `agents.llm_config`，落库复用 `storage.repository`。
- 竞品域新增 `backend/app/domain/competitors.py`：字段归一化、价差计算、演示示例、模型输出解析与证据清洗。
- 出网安全在既有 `backend/app/security_net.py` 内扩展 `safe_fetch_page`，与图片下载共享主机/内网判定策略，但独立常量（5MB / 10s）。
- `domain/competitors.py` 新增两份提示词 `backend/app/agents/prompts/competitor_extract.md`、`competitor_analysis.md`。
- 竞品 HTTP 层新增 `backend/app/api/v1/competitors.py`；问答 v1 新增 `backend/app/api/v1/ask_v1.py`；trace 端点直接加在既有 `backend/app/api/v1/tasks_v1.py`。
- 请求模型追加到 `backend/app/api/v1/schemas.py`；路由注册在 `backend/app/api/v1/__init__.py`；限流识别在 `backend/app/security.py` 的 `_V1_LLM_RE` 增加两条竞品路径。
- 仓储层 `storage/repository.py` 的 `TaskRepository` / `MemoryRepository` / `SqlRepository` 增加 `list_llm_calls(task_id)`。
- 数据模型不变（`llm_call` 表已就绪，不新增表、不改列）。
- 不在范围内：P0 导出按版本核对、P1 从失败段重试、前端竞品视图与 Ask 视图的交互改动（仅改 `ask.ts` 路径与对应单测断言）。

## 2.2 Interface Contracts

### C-SAFE-FETCH@1: 出网页面抓取
- Provider / Consumers: `backend/app/security_net.py` → `backend/app/domain/competitors.py`; Requirements: R1
- Public surface（module `app.security_net`）:
  - `PAGE_MAX_BYTES = 5 * 1024 * 1024`；`PAGE_TIMEOUT = 10`；`PAGE_REDIRECT_LIMIT = 3`；`PAGE_ALLOWLIST_ENV = "COMPETITOR_HOST_ALLOWLIST"`
  - `class UnsafePageError(RuntimeError)` —— 一切不满足策略的目标或抓取失败
  - `def safe_fetch_page(url: str, allowlist: Optional[list[str]] = None, max_bytes: int = PAGE_MAX_BYTES, timeout: int = PAGE_TIMEOUT) -> tuple[str, str]` 返回 `(final_url, html_text)`
- 策略（全部 raise `UnsafePageError`）:
  - `urlsplit(url).scheme.lower() != "https"` → `UnsafePageError("只允许 https 链接")`
  - 主机为空、等于 `localhost`、以 `.local` / `.internal` / `.localhost` 结尾、或解析为回环/私有/链路本地/保留地址（`ipaddress.ip_address` 判定 `is_private`、`is_loopback`、`is_link_local`、`is_reserved`、`is_unspecified`；含 IPv4 与 IPv6）→ `UnsafePageError`
  - `allowlist` 为 None 时读 `COMPETITOR_HOST_ALLOWLIST`（逗号分隔，去空白小写）；集合非空时主机必须命中，否则 `UnsafePageError`
  - 重定向手工处理（`urllib.request.HTTPRedirectHandler` 自定义为不自动跟随）：每跳重新执行 scheme/主机校验，超过 `PAGE_REDIRECT_LIMIT` 跳 → `UnsafePageError`
  - 响应 `Content-Type` 不含 `text/html` / `application/xhtml+xml` / `text/plain` → `UnsafePageError`
  - `Content-Length` 或累计读取超过 `max_bytes` → `UnsafePageError`；网络异常/超时 → `UnsafePageError`
  - 解码：按响应 charset，缺失用 `utf-8`、`errors="replace"`
- Ownership: 仅 `backend/app/security_net.py`（provider）；消费者只读调用，不修改该文件。

### C-COMPETITOR-DOMAIN@1: 竞品域逻辑
- Provider / Consumers: `backend/app/domain/competitors.py` → `backend/app/api/v1/competitors.py`、后端测试; Requirements: R1, R2
- Public surface（module `app.domain.competitors`）:
  - 常量：`CURRENCIES: tuple[str, ...] = ("USD","EUR","GBP","JPY","CAD","AUD","CNY","HKD")`；`MAX_NAME = 100`；`MAX_TEXT = 240`；`MAX_URL = 2048`；`MIN_COMPETITORS = 1`；`MAX_COMPETITORS = 4`
  - `class FieldValidationError(ValueError)`：`__init__(self, field: str, message: str)`，属性 `field`、`message`
  - `def normalize_product(raw: dict, prefix: str = "") -> dict`：返回 `{"name": str, "quote": dict|None, "specs": str|None, "selling_points": str|None, "source_url": str|None}`；`name` 去空白后为空或 >100 → `FieldValidationError(prefix+"name", ...)`；`specs`/`selling_points` 去空白后 >240 → `FieldValidationError(prefix+"specs"|prefix+"selling_points", ...)`；`source_url` 非字符串或 >2048 → `FieldValidationError(prefix+"source_url", ...)`；超长文本按 240 截断（不报错）仅适用于模型抽取产物路径 `normalize_extracted`
  - `def normalize_quote(raw) -> dict|None`：`None`/缺失 → `None`；非 dict、`amount_minor` 非 `int`（`bool` 除外）或 <0、`currency` 不在 `CURRENCIES` → `FieldValidationError(prefix+"quote", ...)`
  - `def compute_price_difference(own_quote: dict|None, competitor_quote: dict|None) -> dict`：任一为 None → `{"status": "missing_quote", "delta_minor": None}`；币种不同 → `{"status": "currency_mismatch", "delta_minor": None}`；否则 `{"status": "comparable", "delta_minor": competitor.amount_minor - own.amount_minor}`（正整数表示自家更低）
  - `def build_comparisons(own: dict, competitors: list[dict]) -> list[dict]`：保留录入顺序，每项 `{"competitor": <原竞品 dict>, "price_difference": compute_price_difference(...)}`
  - `def demo_product(url: str) -> dict`：内置示例（`name` 非空、`quote` 为合法 `amount_minor` 整数 + `USD`、`specs`/`selling_points` 非空、`source_url` = 入参 url）；纯函数、不访问网络
  - `def demo_analysis(own: dict, competitors: list[dict]) -> dict`：返回 `{"summary","strengths","opportunities","caveats"}`；`strengths` 至少 1 条、`opportunities` 至少 1 条、`caveats` 至少 1 条；`strengths` 的证据引用 `product_index=0` 且字段在 `own` 中非空；`opportunities` 的证据引用 `product_index=1`（存在竞品时）且字段在该竞品中非空，否则回落 `product_index=0`；纯函数
  - `def parse_model_json(text: str) -> dict`：去 ``` 包裹后 `json.loads`；失败或非 object → `ValueError`
  - `def normalize_analysis(raw: dict, products: list[dict]) -> dict`：`products[0]` 为自家、其后为竞品；`summary` 为空串 → `ValueError`；`strengths`/`opportunities` 中每项 `title`/`detail` 必须为非空字符串，`evidence` 仅保留 `product_index` 为 int 且 `0 <= idx < len(products)`、`field ∈ {"quote","specs","selling_points"}`、且 `products[idx][field]` 非 None 的项（同项去重）；evidence 清洗后为空的 finding 丢弃；`caveats` 仅保留非空字符串（最多 8 条）；清洗后无任何 finding 且 summary 非空仍返回
  - `def normalize_extracted(raw: dict, url: str) -> dict`：在 `normalize_product` 之上做抽取容错——`name` 缺失/空 → `FieldValidationError("name", ...)`，`name` >100 截断到 100，`specs`/`selling_points` >240 截断，`quote` 不合法时置 `None`，`source_url` 固定为 `url`
  - `def extract_product(html: str, url: str, cfg=None) -> dict`：`load_prompt("competitor_extract")` 作为 system、截断到 60000 字符的 html 文本作为 user 调 `call_llm_messages`；`parse_model_json` + `normalize_extracted`；任何异常向上抛出（由 HTTP 层转 422/503）
  - `def analyze_products(own: dict, competitors: list[dict], cfg=None) -> dict`：`load_prompt("competitor_analysis")` 作为 system，user 为 JSON 序列化的产品快照；`parse_model_json` + `normalize_analysis(raw, [own, *competitors])`；任何异常向上抛出
- Failure semantics: `FieldValidationError` 由 HTTP 层转 400（`details.field`）；`ValueError`（解析失败）由 HTTP 层转 422 或 503（见 C-COMPETITOR-HTTP@1）；本模块不写仓储、不写文件。
- Ownership: 仅 `backend/app/domain/competitors.py`（provider）；同任务另建 `backend/app/agents/prompts/competitor_extract.md`、`backend/app/agents/prompts/competitor_analysis.md`。

### C-COMPETITOR-HTTP@1: 竞品 HTTP 端点
- Provider / Consumers: `backend/app/api/v1/competitors.py` → 前端 `competitors.ts`、后端测试; Requirements: R1, R2
- Public surface:
  - `router = APIRouter()`，两个端点：
    - `POST /api/v1/competitors/import`，body `CompetitorImportRequest`，成功 200 `{"product": {"name","quote","specs","selling_points","source_url"}, "demo": bool}`
    - `POST /api/v1/competitors/compare`，body `CompetitorCompareRequest`，成功 200 `{"analysis": {"summary","strengths":[{"title","detail","evidence":[{"product_index","field"}]}],"opportunities":[...],"caveats":[str]}, "demo": bool, "own_product": {...}, "comparisons": [{"competitor": {...}, "price_difference": {"status","delta_minor"}}]}`
  - `backend/app/api/v1/schemas.py` 追加（字段类型宽松，业务校验交给 domain）：
    - `class ComparisonProductModel(BaseModel)`: `name: str = ""`；`quote: dict | None = None`；`specs: str | None = None`；`selling_points: str | None = None`；`source_url: str | None = None`
    - `class CompetitorImportRequest(BaseModel)`: `url: str = ""`
    - `class CompetitorCompareRequest(BaseModel)`: `own_product: ComparisonProductModel = ComparisonProductModel()`；`competitors: list[ComparisonProductModel] = []`；`analyze: bool = True`
  - `backend/app/api/v1/__init__.py`：`from . import ... competitors, ask_v1 ...` 并 `router.include_router(competitors.router)`、`router.include_router(ask_v1.router)`
- 行为约定:
  - import 流程：`force_demo(request)` 或 `not llm_config.text_ready(cfg)` → 直接返回 `{"product": demo_product(url), "demo": True}`；否则 `safe_fetch_page(url)` → `extract_product(html, final_url, cfg=agent_cfg(cfg))` → `{"product": product, "demo": False}`
  - compare 流程：`normalize_product(req.own_product, "own_product.")` 与逐个 `normalize_product(item, f"competitors[{i}].")`；`len(competitors)` 不在 1–4 → `ApiError("VALIDATION_ERROR", "...", 400, {"field": "competitors"})`；`build_comparisons`；`analyze` 为 True 时：演示模式 → `demo_analysis`，否则 `analyze_products`（异常 → 503）；`analyze` 为 False 时省略 `analysis` 键，`demo` 为当前模式
  - 错误映射（全部 `ApiError`）：
    - `FieldValidationError` → `ApiError("VALIDATION_ERROR", exc.message, 400, {"field": exc.field})`
    - `UnsafePageError` → `ApiError("UNSAFE_URL", f"链接不可用：{exc}", 400)`
    - `extract_product` 抛 `ValueError` → `ApiError("PRODUCT_DATA_UNAVAILABLE", "页面没有可识别的商品资料，请手动填写", 422)`；抛其他异常 → `ApiError("PRODUCT_DATA_UNAVAILABLE", "商品页解析失败，请手动填写", 422)`
    - `safe_fetch_page` 抛 `UnsafePageError` 且 URL 校验阶段已通过（即抓取网络阶段失败）→ `ApiError("FETCH_FAILED", "商品页抓取失败，请检查链接后重试", 422)`
    - `analyze_products` 任何异常 → `ApiError("LLM_UNAVAILABLE", "AI 分析暂时不可用，请稍后重试", 503)`
  - `backend/app/security.py` 的 `_V1_LLM_RE` 增加 `competitors/import|competitors/compare`（与 `ask` 同档 10/min）
- Ownership: `backend/app/api/v1/competitors.py`、`backend/app/api/v1/schemas.py`、`backend/app/api/v1/__init__.py`、`backend/app/security.py`。

### C-ASK-V1@1: 小罗盘问答 v1
- Provider / Consumers: `backend/app/api/v1/ask_v1.py` → 前端 `ask.ts`、后端测试; Requirements: R4
- Public surface: `router = APIRouter()`；`POST /api/v1/ask`，body 复用 `app.api.v1.schemas.AskRequest`（`question: str`、`history: list[dict] = []`）
- 行为约定:
  - 校验顺序：`question.strip()` 为空 → `ApiError("VALIDATION_ERROR", "请先输入问题", 400)`；`len(question.strip()) > 200` → `ApiError("VALIDATION_ERROR", "问题太长了，请精简到 200 字以内", 400)`；`len(history) > 6` → `ApiError("VALIDATION_ERROR", "历史消息最多 6 条", 400)`；history 任一项 `role not in {"user","assistant"}` 或 `content` 非字符串/去空白为空 → `ApiError("VALIDATION_ERROR", "历史消息格式不正确", 400)`
  - 演示：`force_demo(request)` 或 `not llm_config.text_ready(cfg)` → `{"answer": demo_ask_answer(question.strip()), "demo": True}`
  - 真实：`ask_conch(question.strip(), history[-6:], cfg=agent_cfg(cfg))` → `{"answer": answer, "demo": False}`；空回答或异常 → `ApiError("LLM_UNAVAILABLE", "小罗盘暂时不可用，请稍后再试", 503)`
  - 限流 429 由 `security.RateLimitMiddleware` 负责（路径已匹配）
- Ownership: `backend/app/api/v1/ask_v1.py`；路由注册由 C-COMPETITOR-HTTP@1 的 owner 写入 `backend/app/api/v1/__init__.py`。
- 兼容：`backend/app/api/v1/ask.py` 不改动，`POST /api/ask` 行为与响应形状保持原样。

### C-TRACE@1: 任务调用证据
- Provider / Consumers: `backend/app/storage/repository.py` + `backend/app/api/v1/tasks_v1.py` → 前端报告侧栏（后续接入）、后端测试; Requirements: R3
- Public surface（module `app.storage.repository`，`TaskRepository` / `MemoryRepository` / `SqlRepository` 三方同步新增）:
  - `def list_llm_calls(self, task_id: str) -> list[dict]`：返回该任务全部 `llm_call` 行，按 `created_at` 升序；每项键固定为 `{"task_id","section","capability","provider","model","prompt_version","latency_ms","tokens_in","tokens_out","status","error","created_at"}`
- Public surface（`app.api.v1.tasks_v1`）:
  - `GET /api/v1/tasks/{task_id}/trace`，成功 200 `{"calls": [...], "tools": {...}}`
  - `calls` 每项：`{"section","capability","provider","model","prompt_version","latency_ms","tokens_in","tokens_out","status","error","created_at"}`；数值 0 → `null`，空字符串 → `null`；`created_at` 缺失 → `null`
  - `tools` = `task["result"]["tool_trace"]`，缺失或非 dict → `{}`（演示任务含 `word_check` / `trademark_check` 等键）
  - 任务不存在 → `ApiError("NOT_FOUND", "任务不存在", 404)`
- Interaction semantics: 只读，无状态变更；不触发模型调用、不写任何表。
- Ownership: `backend/app/storage/repository.py`、`backend/app/api/v1/tasks_v1.py`。

### C-FRONTEND-ASK@1: 前端问答路径
- Provider / Consumers: 后端 C-ASK-V1@1 → 前端 `frontend/src/api/endpoints/ask.ts`、`frontend/src/api/__tests__/endpoints.spec.ts`; Requirements: R4, R5
- Public surface: `ask(question: string, history: AskMessage[] = []): Promise<AskResult>` 保持签名不变，内部改调 `post<AskResult>('/api/v1/ask', { question, history })`；`AskResult` 保持 `{answer: string; demo?: boolean}`
- 测试约定: `endpoints.spec.ts` 中断言 URL 为 `/api/v1/ask`；400 用例的后端 mock 响应改为 `{"error":{"code":"VALIDATION_ERROR","message":"请先输入问题"}}`，断言 `error.code === 'VALIDATION_ERROR'`、`error.status === 400`
- Ownership: `frontend/src/api/endpoints/ask.ts`、`frontend/src/api/__tests__/endpoints.spec.ts`。
- 说明：`frontend/src/api/endpoints/competitors.ts` 不改动（其 404 降级分支保留，无害）。

### C-M8A-TESTS@1: 新增测试覆盖
- Provider / Consumers: `backend/tests/api/test_v1_m8a.py`、`backend/tests/security/test_competitor_net.py` → 验收证据; Requirements: R1–R4, R6
- Public surface: 使用既有 `client` / `auth_headers` fixture（`X-Force-Mode: demo`）；真实模式用例通过 `client` 覆盖请求头（`headers={"X-Force-Mode": ""}` 或 `monkeypatch.setattr` 领域函数）切换；抓取与模型均通过 monkeypatch 替代，禁止真实外网。
- 覆盖清单（至少 15 条，可再拆分）：
  1. import 演示 200 且 `demo: true`、`product` 四字段齐全、响应不含 `"<html"`；2. `http://127.0.0.1/admin` → 400 `UNSAFE_URL`；3. `https://192.168.1.10/p` → 400；4. `https://localhost/p` → 400；5. `https://[::1]/p` → 400；6. `safe_fetch_page` 非 https、内网、超限（monkeypatch urlopen）、Content-Type 非 HTML 均抛 `UnsafePageError`；7. import 抓取阶段失败 → 422 `FETCH_FAILED`；8. import 模型输出非 JSON → 422 `PRODUCT_DATA_UNAVAILABLE`；9. compare 演示 2 竞品 → 三数组非空且 evidence 索引/字段合法；10. compare 空名称 → 400 且 `details.field` 以 `own_product.name` 开头；11. compare 竞品 0 个 / 5 个 → 400；12. compare 缺报价 → `missing_quote` 且 `delta_minor is None`；13. 跨币种 → `currency_mismatch`；14. 同币种 2490 vs 1999 → `delta_minor == 491`；15. compare 模型异常 → 503 `LLM_UNAVAILABLE`；16. ask v1 演示 200 `{answer, demo:true}`；17. ask 201 字 → 400；18. ask 空问题 → 400；19. ask history 7 条 → 400；20. ask 触发限流（`SECURITY_RATE_LIMIT=1/120`）→ 429；21. 旧 `/api/ask` 兼容 200 且无 `demo` 键；22. trace 任务不存在 → 404；23. trace 演示任务 `calls == []` 且 `tools` 非空；24. trace 真实记录（手工 `record_llm_call`）字段齐全且不含 `api_key`；25. openapi 含 4 条新路径。
- Ownership: `backend/tests/api/test_v1_m8a.py`、`backend/tests/security/test_competitor_net.py`。

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| `api/v1/competitors.py::import_competitor` | `app.security_net.safe_fetch_page` | `safe_fetch_page(url)` | 无事务（纯网络读取） | 无锁 | 只读、可重复；每次请求重新抓取 |
| `api/v1/competitors.py::import_competitor` | `app.domain.competitors.extract_product` | `extract_product(html, final_url, cfg)` | 无事务；网络+模型调用成功后才组装响应 | 无锁 | 不落库，重试无副作用（除 `llm_call` 追加一行） |
| `api/v1/competitors.py::compare_competitors` | `app.domain.competitors.build_comparisons` | `build_comparisons(own, competitors)` | 无事务（纯函数） | 无锁 | 纯函数，幂等 |
| `api/v1/competitors.py::compare_competitors` | `app.domain.competitors.analyze_products` | `analyze_products(own, competitors, cfg)` | 无事务；失败不写任何表 | 无锁 | 不落库，重试无副作用 |
| `api/v1/ask_v1.py::ask_v1` | `app.agents.chat_agents.ask_conch` | `ask_conch(question, history[-6:], cfg)` | 无事务；`llm_call` 由 gateways 追加（无 task_id 上下文 → 空 task_id） | 无锁 | 只读问答，重试无副作用 |
| `api/v1/tasks_v1.py::get_task_trace_v1` | `app.storage.repository.list_llm_calls` | `list_llm_calls(task_id)` | 只读查询（Sql 会话短生命周期） | 无写锁 | 只读、幂等 |
| `agents/client.py::_record_llm_call` | `app.storage.repository.record_llm_call` | `record_llm_call(**kwargs)`（既有） | 每次调用一行 INSERT，独立于业务事务 | 无锁 | 追加式，非幂等（每次模型调用必记一行） |

Open decisions（已定）：

- 竞品 import 的上游失败一律 422（用户指令优先于交接文档的 502/504），避免前端需要区分网关错误。
- `competitors` 数量下限为 1（用户指令 `analyze` 流程与交接文档一致）；`compare` 响应在 `{analysis, demo}` 基础上附带 `own_product` / `comparisons` 超集字段，前端只读所需字段。
- 演示模式判定统一复用既有 `force_demo()` + `llm_config.text_ready(cfg)`，不新增开关。
- trace 的 `tools` 直接暴露 `tool_trace`（不含密钥/提示词），不新增 `tool_call` 表。