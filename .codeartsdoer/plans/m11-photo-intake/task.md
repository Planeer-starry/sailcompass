# M11 拍摄录入后端计划

特性：实现两个上传识别接口 `POST /api/v1/translate/ocr` 与 `POST /api/v1/images/analyze-table`。
前端已就绪（photoIntake.ts / PhotoPicker / ProductTableFill / DocumentPhotoImport / usePhotoRecognition），只等后端。
设计依据：`docs/design/backend-ui-handoff.md` P1 两章 + 本目录 `design.md`。

## T1: 实现两个上传识别端点及其识别/校验/归一化引擎

- **Objective**: 实现文档 OCR 与商品资料表识别两个 v1 端点，包含上传解码、视觉识别、领域归一化、演示数据、路由注册与限流纳入。
- **Requirements**: R1, R2, R3, R4
- **Write set**:
  - `backend/app/imaging.py`（新增）
  - `backend/app/agents/vision.py`（追加两个识别入口）
  - `backend/app/agents/prompts/translate_ocr.md`（新增）
  - `backend/app/agents/prompts/product_table.md`（新增）
  - `backend/app/domain/photo_intake.py`（新增）
  - `backend/app/demo/photo_intake.py`（新增）
  - `backend/app/api/v1/photo_intake_v1.py`（新增）
  - `backend/app/api/v1/__init__.py`（改：注册路由）
  - `backend/app/security.py`（改：把两条新路径纳入 `_V1_LLM_RE`）
- **Provides**: C-IMAGING@1, C-VISION@1, C-DOMAIN@1, C-DEMO@1, C-HTTP-OCR@1, C-HTTP-TABLE@1, C-WIRING@1（design.md §2.2）
- **Consumes**: 现有 `app/agents/llm_config`、`app/security.sniff_image_kind`、`app/api/v1/_deps`、`app/api/v1/errors.ApiError`、`app/domain/catalog`（既有，无需契约）
- **Blocked by**: none
- **Deliverable**: 新增 `app/imaging.py`（`decode_image`/`MAX_UPLOAD_BYTES`/`ImageDecodeError`）、`app/domain/photo_intake.py`（`normalize_ocr_result`/`normalize_table_result`/`PhotoIntakeError`/常量）、`app/demo/photo_intake.py`（`demo_document_result`/`demo_table_result`）、两个提示词文件、`app/api/v1/photo_intake_v1.py`（`translate_ocr_v1`/`analyze_table_v1` 两个路由函数）；在 `app/agents/vision.py` 追加 `recognize_document_text`/`analyze_product_table`；`app/api/v1/__init__.py` 注册 `photo_intake_v1.router`；`app/security.py` 的 `_V1_LLM_RE` 命中两条新路径。

## T2: 新增 ≥20 个 pytest 用例覆盖两接口

- **Objective**: 为两个上传识别端点编写满足需求 D 的覆盖用例，全部通过且不破坏既有 390 用例。
- **Requirements**: R1, R2, R3（验证层面）, R4
- **Write set**:
  - `backend/tests/api/test_v1_m11_photo_intake.py`（新增）
- **Provides**: -
- **Consumes**: C-HTTP-OCR@1, C-HTTP-TABLE@1, C-DOMAIN@1, C-DEMO@1（design.md §2.2）
- **Blocked by**: T1（证据：用例需导入 `app.main:app` 并实际请求两条新路由，路由与识别入口由 T1 产出，缺 T1 则端点 404、无法执行）
- **Deliverable**: 新增 `backend/tests/api/test_v1_m11_photo_intake.py`，含 ≥20 个用例，覆盖：两接口演示模式 `demo:true`；中英混排/表格行列/型号与认证编号保留；12000 字通过、12001 → 422 `DOCUMENT_TOO_LONG`；无可读文字 → 422 `DOCUMENT_TEXT_UNAVAILABLE`；无商品表 → 422 `PRODUCT_TABLE_UNAVAILABLE`；伪造 MIME → 415；超 20MiB → 413；空文件/损坏图 → 400；视觉未配置 → 503；catalog 值校验（非标准平台/类目被丢弃）；languages 去重且 ≤3；资料表 20 项上限与顺序。