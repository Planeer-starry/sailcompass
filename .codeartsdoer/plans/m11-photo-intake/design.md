# 1. Requirements

## 1.1 Requirement Areas

### R1: 拍摄文档 OCR 端点
前端「拍摄文档翻译」调用该端点做单页 OCR；识别文字经用户核对后再走现有翻译接口。
- When 前端 `POST /api/v1/translate/ocr` 上传单个 `file`（JPG/PNG），the system shall 返回 `{ "text": "...", "warnings": [], "demo": false }`。
- The system shall 按页面阅读顺序返回 `text`，保留必要换行与表格行列关系。
- The system shall 按 Unicode 码点统计 `text`，单页最多 12000 字；超过时返回 422 `DOCUMENT_TOO_LONG`，message 提示「请分开拍摄」。
- The system shall 只提取图片中确实可读的内容，缺失字用「［无法辨认］」标注，并原样保留型号、数字、计量单位、认证编号。
- The system shall 在 `warnings` 中给出可直接展示的中文提醒（如「右下角批次号不清楚」）。
- If 图片中没有任何可读文字，the system shall 返回 422 `DOCUMENT_TEXT_UNAVAILABLE`，message 提示「拍清整页，减少反光和阴影」。
- Where 演示模式，the system shall 返回预置的、像真实说明书片段的文字，并标记 `demo: true`。

### R2: 拍商品资料表自动填报端点
前端「拍照填表 → 商品资料表」调用该端点识别整张表；多候选商品时由前端让用户先选。
- When 前端 `POST /api/v1/images/analyze-table` 上传单个 `file`（JPG/PNG），the system shall 返回 `{ "products": [...], "warnings": [], "demo": false }`。
- The system shall 支持横向多商品表与纵向单商品键值表，并保持表格顺序。
- The system shall 为每项返回 `label`（行号/SKU/名称）、`fields`、`uncertain`（数组）、可选 `evidence`（同字段键给出单元格原文）。
- The system shall 只允许 `fields` 出现 `product` / `selling_points` / `params` / `category` / `platform` / `market` / `languages`；除 `languages` 为数组外其余为字符串。
- The system shall 使 `category` / `platform` / `market` / `languages` 只取 `GET /api/v1/catalog` 的标准值；`languages` 去重且最多 3 个。
- The system shall 单次最多返回 20 项商品，超出时截断并在 `warnings` 提示分次拍摄。
- If 无可识别商品表，the system shall 返回 422 `PRODUCT_TABLE_UNAVAILABLE`。
- Where 演示模式，the system shall 返回可核对的示例行并标记 `demo: true`。

### R3: 上传校验与统一错误模型
- The system shall 按内容长度与图像签名（魔数）校验上传，不依赖 Content-Type。
- The system shall 按以下顺序判定并返回统一错误模型 `{"error":{"code","message","details"}}`：图片缺失/空/损坏 → 400；格式不支持（非 JPG/PNG 魔数）→ 415；文件超 20 MiB → 413；视觉能力未配置 → 503；限流 → 429（走现有 `RateLimitMiddleware`）。

### R4: 安全与复用
- The system shall 限制图片解码尺寸并处理 EXIF 方向，防止超大图内存爆炸。
- The system shall 复用现有视觉模型配置（`VISION_*`）与 `app/agents/vision.py` 客户端，不另建客户端。
- The system shall 在请求结束即释放临时数据，日志只记录诊断元数据（不记图片内容、不记密钥）。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

新增两个 v1 上传识别端点，全部走现有 FastAPI 装配层（`app/main.py` 已挂统一错误处理器与安全中间件）。分层与既有约定一致：

- `app/imaging.py`（新增）：上传图片的字节级安全处理——读取上限、PIL 解码、EXIF 方向校正、像素上限保护、统一重编码为 JPEG。纯函数，无全局状态。
- `app/agents/vision.py`（追加）：复用现有 `_get_vision_client` / `vision_configured`，新增 `recognize_document_text` 与 `analyze_product_table` 两个识别入口；提示词从 `agents/prompts/` 读取。
- `app/agents/prompts/translate_ocr.md`、`app/agents/prompts/product_table.md`（新增）：识别提示词（`product_table.md` 用 `{{categories}}` 等占位符，由 `load_prompt` 渲染 catalog 标准值）。
- `app/domain/photo_intake.py`（新增）：纯业务层——OCR 文本长度/可用性校验、资料表字段归一化（字段白名单、catalog 值校验、languages 去重≤3、uncertain/evidence 过滤、20 项上限）。无 IO。
- `app/demo/photo_intake.py`（新增）：演示模式预置数据（纯数据，无 IO）。
- `app/api/v1/photo_intake_v1.py`（新增）：两个端点，负责上传校验顺序、演示分支、503 判定、异常到 `ApiError` 的映射。
- `app/api/v1/__init__.py`（改）：注册新路由。
- `app/security.py`（改）：把两条新路径纳入 `_V1_LLM_RE`，使其走既有速率限制（429）。

数据模型：本特性不落库、不新增表；每次请求的图像字节仅在内存中用于一次识别，请求结束即被回收。

范围之外（Out of scope）：不改前端；不改 `/api/v1/translate` 与 `/api/v1/images/analyze` 现有行为；不改旧 `/api/*` 形状；不新增持久化。

## 2.2 Interface Contracts

### C-IMAGING@1: 上传解码工具
- Provider / Consumers: provider=`app/imaging.py`；consumers=`app/api/v1/photo_intake_v1.py`；Requirements: R3, R4
- Public surface（精确）：
  - `MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024`
  - `MAX_DECODE_PIXELS: int = 40_000_000`
  - `class ImageDecodeError(Exception): ...`
  - `def decode_image(raw: bytes) -> bytes`：成功返回经 EXIF 校正、`RGB`、重编码为 JPEG 的字节；`raw` 为空、无法解码、或解码像素超过 `MAX_DECODE_PIXELS` 时抛 `ImageDecodeError`。
- Ownership: provider 写 `backend/app/imaging.py`；consumer 写 `backend/app/api/v1/photo_intake_v1.py`。
- Failure semantics: 不返回 `None`；任何解码失败统一抛 `ImageDecodeError`，由消费者映射为 400 `VALIDATION_ERROR`。
- Interaction semantics / status: 纯函数、无状态、幂等。READY

### C-VISION@1: 视觉识别入口
- Provider / Consumers: provider=`app/agents/vision.py`；consumers=`app/api/v1/photo_intake_v1.py`；Requirements: R1, R2, R4
- Public surface（精确）：
  - `def recognize_document_text(image_bytes: bytes, mime: str, cfg=None) -> dict`：返回 `{"text": str, "warnings": list}`，或 `{"error": str}`。系统提示词取自 `load_prompt("translate_ocr")`。
  - `def analyze_product_table(image_bytes: bytes, mime: str, cfg=None) -> dict`：返回 `{"products": list[dict], "warnings": list}`，或 `{"error": str}`。系统提示词取自 `load_prompt("product_table")`。
  - 两者复用现有 `_get_vision_client(cfg)` 与 `vision_configured()`；模型名取 `(cfg or {}).get("vision_model") or os.getenv("VISION_MODEL")`；`temperature=0.1`；返回体经 `_parse_image_json` 解析（四级容错）。
- Ownership: provider 写 `backend/app/agents/vision.py`（仅追加，不改现有函数）与 `backend/app/agents/prompts/translate_ocr.md`、`backend/app/agents/prompts/product_table.md`。
- Failure semantics: 视觉未就绪（三件套不全）时抛 `RuntimeError("识图未配置")`；模型空内容/解析失败返回 `{"error": ...}`；其余异常向上抛。
- Interaction semantics / status: 每次调用一次上游请求；无状态。READY

### C-DOMAIN@1: OCR / 资料表归一化
- Provider / Consumers: provider=`app/domain/photo_intake.py`；consumers=`app/api/v1/photo_intake_v1.py`；Requirements: R1, R2
- Public surface（精确）：
  - 常量：`MAX_OCR_CHARS = 12000`、`MAX_TABLE_PRODUCTS = 20`、`MAX_TABLE_LANGUAGES = 3`、`ALLOWED_TABLE_FIELDS = ("product","selling_points","params","category","platform","market","languages")`。
  - `class PhotoIntakeError(Exception)`：属性 `code: str`、`message: str`、`status: int`。
  - `def normalize_ocr_result(raw: dict) -> dict`：`raw` 为 `{"text","warnings"}`。`text=strip` 后为空 → 抛 `PhotoIntakeError("DOCUMENT_TEXT_UNAVAILABLE","没有识别到可读文字，请拍清整页，减少反光和阴影",422)`；`len(text) > MAX_OCR_CHARS`（Python 码点长度）→ 抛 `PhotoIntakeError("DOCUMENT_TOO_LONG","单页文字超过 12000 字，请分开拍摄",422)`；否则返回 `{"text": text, "warnings": [非空中文字符串...], "demo": False}`。
  - `def normalize_table_result(raw: dict) -> dict`：`raw` 为 `{"products","warnings"}`。逐项归一化后若 `products` 为空 → 抛 `PhotoIntakeError("PRODUCT_TABLE_UNAVAILABLE","没有识别到可用的商品资料表，请拍清整页，减少反光和阴影",422)`；超过 `MAX_TABLE_PRODUCTS` 项则截断为 20 并追加 warning `"识别到超过 20 项商品，请分次拍摄以完整填入"`；返回 `{"products": [...], "warnings": [...], "demo": False}`。
  - 单项归一化规则：`fields` 仅保留 `ALLOWED_TABLE_FIELDS` 中的键；`category`/`platform`/`market` 值不在对应 catalog 标准集合内则丢弃该键；`languages` 仅保留 catalog 语言、去重、最多 3 个，为空则丢弃；字符串字段为空则丢弃；无任何字段的项被丢弃；`label` 缺省用 `f"第 {index+1} 行"`；`uncertain` 过滤为 `ALLOWED_TABLE_FIELDS` 内的键并去重；`evidence` 仅保留 `ALLOWED_TABLE_FIELDS` 键且值为非空字符串，最终为空则省略该键。
- Ownership: provider 写 `backend/app/domain/photo_intake.py`；consumer 写 `backend/app/api/v1/photo_intake_v1.py`。
- Failure semantics: 仅通过 `PhotoIntakeError` 表达 422 业务失败；不做 IO，不吞异常。
- Interaction semantics / status: 纯函数、幂等。catalog 标准集合在模块加载时由 `app.domain.catalog` 构建。READY

### C-DEMO@1: 演示数据
- Provider / Consumers: provider=`app/demo/photo_intake.py`；consumers=`app/api/v1/photo_intake_v1.py`；Requirements: R1, R2
- Public surface（精确）：
  - `def demo_document_result() -> dict`：返回 `{"text": <非空、含型号/数字/单位/认证编号的真实说明书片段>, "warnings": [至少 1 条中文提醒], "demo": True}`。
  - `def demo_table_result() -> dict`：返回 `{"products": [至少 2 项可核对示例], "warnings": [], "demo": True}`；示例项的 `category`/`platform`/`market`/`languages` 均为 catalog 标准值。
- Ownership: provider 写 `backend/app/demo/photo_intake.py`。
- Failure semantics: 纯数据，不抛异常、不做 IO。
- Interaction semantics / status: 纯函数、幂等。READY

### C-HTTP-OCR@1: `POST /api/v1/translate/ocr`
- Provider / Consumers: provider=`app/api/v1/photo_intake_v1.py`；consumer=前端 `photoIntake.ts`（已就绪）；Requirements: R1, R3, R4
- Public surface（精确）：
  - 方法/路径：`POST /api/v1/translate/ocr`；请求 `multipart/form-data`，字段名 `file`（单个）。
  - 成功 200：`{"text": str, "warnings": list[str], "demo": bool}`（由 `normalize_ocr_result` 或 `demo_document_result` 产出）。
  - 处理顺序（严格）：① `file` 缺失 → 400 `VALIDATION_ERROR`；② 先读前 16 字节，空 → 400 `VALIDATION_ERROR`；③ `sniff_image_kind(head)` 非 JPG/PNG → 415 `UNSUPPORTED_MEDIA_TYPE`；④ 总量 > `MAX_UPLOAD_BYTES` → 413 `PAYLOAD_TOO_LARGE`；⑤ `decode_image` 失败 → 400 `VALIDATION_ERROR`；⑥ 演示模式（`force_demo`）→ 直接返回 `demo_document_result()`；⑦ `llm_config.vision_ready(cfg)` 为假 → 503 `VISION_UNAVAILABLE`；⑧ 调 `vision_agent.recognize_document_text`，`{"error"}` → 500 `DOCUMENT_OCR_FAILED`，正常 → `normalize_ocr_result`，其中 `PhotoIntakeError` 按其 code/status 抛 `ApiError`。
- Ownership: provider 写 `backend/app/api/v1/photo_intake_v1.py`；consumer 前端已就绪，不改。
- Failure semantics: 全部经 `ApiError` → 统一错误模型；429 由 `RateLimitMiddleware` 外抛。上游异常不得把密钥带入 message（按 `mask_secret` 处理）。
- Interaction semantics / status: 无状态、幂等（同一图片重复请求结果一致）。演示分支在文件校验之后。READY

### C-HTTP-TABLE@1: `POST /api/v1/images/analyze-table`
- Provider / Consumers: provider=`app/api/v1/photo_intake_v1.py`；consumer=前端 `photoIntake.ts`；Requirements: R2, R3, R4
- Public surface（精确）：
  - 方法/路径：`POST /api/v1/images/analyze-table`；请求 `multipart/form-data`，字段名 `file`（单个）。
  - 成功 200：`{"products": list[dict], "warnings": list[str], "demo": bool}`（由 `normalize_table_result` 或 `demo_table_result` 产出）。
  - 处理顺序：同 C-HTTP-OCR@1 的①–⑦；⑧ 调 `vision_agent.analyze_product_table`，`{"error"}` → 500 `PRODUCT_TABLE_ANALYZE_FAILED`，正常 → `normalize_table_result`（`PhotoIntakeError` 映射）。
- Ownership: 与 C-HTTP-OCR@1 同一文件 `backend/app/api/v1/photo_intake_v1.py`。
- Failure semantics: 同 C-HTTP-OCR@1。
- Interaction semantics / status: 无状态、幂等。READY

### C-WIRING@1: 路由注册与限流
- Provider / Consumers: provider=`app/api/v1/__init__.py` + `app/security.py`；consumer=FastAPI 应用；Requirements: R3
- Public surface（精确）：
  - `app/api/v1/__init__.py`：`from . import photo_intake_v1` 并 `router.include_router(photo_intake_v1.router)`。
  - `app/security.py`：`_V1_LLM_RE` 正则新增 `translate/ocr` 与 `images/analyze-table` 两个可选分支，使 `is_llm_path("/api/v1/translate/ocr")` 与 `is_llm_path("/api/v1/images/analyze-table")` 返回真。
- Ownership: provider 写 `backend/app/api/v1/__init__.py`、`backend/app/security.py`。
- Failure semantics: 不改变现有路径的限流判定。
- Interaction semantics / status: 装配期静态注册。READY

## 2.3 Service Interaction Matrix & Open Decisions

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| `photo_intake_v1.translate_ocr_v1` | `imaging.decode_image` | `decode_image(raw)` | 无事务（纯计算） | 无锁 | 幂等 |
| `photo_intake_v1.translate_ocr_v1` | `agents.vision.recognize_document_text` | `recognize_document_text(...,cfg)` | 无事务（单次上游调用） | 无锁 | 幂等（同图同结果） |
| `photo_intake_v1.translate_ocr_v1` | `domain.photo_intake.normalize_ocr_result` | `normalize_ocr_result(raw)` | 无事务 | 无锁 | 幂等 |
| `photo_intake_v1.analyze_table_v1` | `imaging.decode_image` | `decode_image(raw)` | 无事务 | 无锁 | 幂等 |
| `photo_intake_v1.analyze_table_v1` | `agents.vision.analyze_product_table` | `analyze_product_table(...,cfg)` | 无事务 | 无锁 | 幂等 |
| `photo_intake_v1.analyze_table_v1` | `domain.photo_intake.normalize_table_result` | `normalize_table_result(raw)` | 无事务 | 无锁 | 幂等 |
| `RateLimitMiddleware` | `security.check_rate_limit` | `check_rate_limit(ip,path)` | 无事务 | `_rate_lock` | 60s 滑动窗口 |

开放决策：
- D1：演示模式触发仅由 `X-Force-Mode: demo` 决定（不由 `text_ready` 决定），以保证「视觉未配置→503」语义。影响 C-HTTP-OCR@1、C-HTTP-TABLE@1。
- D2：解码超像素按「损坏/不可处理」映射 400（非 413；413 专指文件字节超 20 MiB）。影响 C-IMAGING@1、C-HTTP-OCR@1。