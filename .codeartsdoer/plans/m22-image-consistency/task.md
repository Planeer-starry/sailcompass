# M22 生图主体一致性 — task.md

基线：feat/m22-image-consistency（自 feat/v6-baseline 343c799）。design.md §2.2 四合同已冻结（全部 READY）。

## T1: storage 层 — image_asset.data 列与 source 仓储方法

- **Objective**: 为 image_asset 提供原图字节存储与 source 记录读写能力（表列 + 幂等迁移 + 双仓储实现）。
- **Requirements**: R1, R2, R3（数据基座）
- **Write set**: backend/app/storage/models.py, backend/app/storage/db.py, backend/app/storage/repository.py
- **Provides**: C-STORAGE-SOURCE@1 (design.md §2.2)
- **Consumes**: —
- **Blocked by**: none
- **Deliverable**: models.py 的 `ImageAsset.data`（LargeBinary nullable）列；db.py 的 image_asset.data 幂等 ALTER 迁移（postgresql IF NOT EXISTS 模式与 owner_id 行一致）；repository.py 中 Protocol/MemoryRepository/SqlRepository 三处的 `add_image(..., data: bytes = b"")`、`get_image(asset_id)`、`list_source_images(limit, owner_id)`，以及 `list_images` 对 `kind=="source"` 的过滤；memory 与 sql 实现行为一致（可参照 tests/unit/test_image_asset_repo.py 的双实现参数化风格自读，不得修改该文件）。

## T2: api 层 — analyze 保存 source + sources 端点 + 生图三层解析

- **Objective**: 在 images_v1 上落地 R1/R2/R3 的全部 HTTP 行为：analyze 存原图并返回 source_asset_id、GET /sources 与 content 端点、generate 四级参考解析与降级标注。
- **Requirements**: R1, R2, R3
- **Write set**: backend/app/api/v1/images_v1.py, backend/app/api/v1/schemas.py
- **Provides**: C-API-SOURCE@1, C-API-GENERATE@1 (design.md §2.2)
- **Consumes**: C-STORAGE-SOURCE@1, C-AGENT-ANCHOR@1 (design.md §2.2)
- **Blocked by**: none（合同已冻结，T1/T3 的实现按合同对接，无需等待其完成）
- **Deliverable**: images_v1.py 中 analyze 的 source 保存与 `source_asset_id` 响应注入；`GET /api/v1/images/sources`、`GET /api/v1/images/sources/{asset_id}/content` 两个新端点；generate_image_v1 的 reference_image → source_asset_id → auto_source → 首图参考四级解析、`consistency_degraded`/`note` 响应字段、demo 分支不变；schemas.py 的 `GenerateImageRequest.source_asset_id: str = ""` 与 `auto_source: bool = False`。openapi 由 T6 统一导出，本任务不改 docs。

## T3: agents 层 — subject_lock 主体锚定 + extract_reference_bytes

- **Objective**: 提供确定性主体锚定短语构建与首图参考字节提取，并接入 _build_prompt。
- **Requirements**: R4, R3（首图字节提取）
- **Write set**: backend/app/agents/subject_lock.py, backend/app/agents/image_gen.py
- **Provides**: C-AGENT-ANCHOR@1 (design.md §2.2)
- **Consumes**: —
- **Blocked by**: none
- **Deliverable**: 新文件 subject_lock.py 的 `build_subject_anchor(product, description, kind) -> str`（纯函数、词表确定性、零命中空串、无 IO 无打印）；image_gen.py 的 `_build_prompt` 开头锚定语注入（零命中时输出与现状逐字符一致）与新函数 `extract_reference_bytes(item) -> Optional[bytes]`（image_b64 / image_path(GEN_DIR) / image_url(safe_download_image) 三形态，失败收敛 None）。

## T4: 后端测试 — M22 用例集（≥15）与既有 767 全绿

- **Objective**: 产出 M22 全部新用例（三层优先级 / analyze 保存 source / sources 隔离 / count>1 首图参考 / 降级标注 / subject_anchor / 仓储双实现），并使全量 pytest 通过。
- **Requirements**: R1, R2, R3, R4（验收口径 1）
- **Write set**: backend/tests/api/test_v1_m22_image_consistency.py, backend/tests/unit/test_image_asset_repo.py, backend/tests/unit/test_subject_lock.py（subject_anchor/_build_prompt 用例若独立成文件则写此文件，追加进 test_image_asset_repo.py 则此文件保持不动）
- **Provides**: —
- **Consumes**: C-STORAGE-SOURCE@1, C-API-SOURCE@1, C-API-GENERATE@1, C-AGENT-ANCHOR@1 (design.md §2.2)
- **Blocked by**: T1, T2, T3（证据：pytest 断言的是真实实现行为——monkeypatch 边界 patch 的是 images_v1.image_gen / images_v1.analyze_product_image 等真实模块属性，仓储用例 import MemoryRepository/SqlRepository 真实类；实现不存在则收集即失败，属真实执行依赖而非合同依赖）
- **Deliverable**: 新文件 backend/tests/api/test_v1_m22_image_consistency.py（API 级用例组：analyze 保存与 demo 不保存、sources 列表隔离与 limit 夹取、content 端点 200/404/Content-Type、generate 四级优先级逐级断言（monkeypatch generate_scene_image 捕获实参）、count=3 首图参考、首图 error 与提取失败两条降级路径与 note 精确文案、demo 分支形状不变）；tests/unit/test_image_asset_repo.py 追加双实现用例（data 参数往返、get_image/list_source_images、list_images 过滤 source）与 subject_anchor/_build_prompt 用例（可放同文件或 tests/unit/test_subject_lock.py 新文件，二选一后写入 Write set 之外需注明）。mock 手法参考 tests/api/test_v1_m15_isolation.py 的 client/登录 fixture 与 tests/conftest.py 的仓储隔离。

## T5: 前端 — photoSource store 与 PhotoFill / ImageStudio 接线

- **Objective**: 前端打通"拍照原图→生图参考"链路：识别成功存 source_asset_id 与预览、生图自动携带、参考来源展示与清除。
- **Requirements**: R5
- **Write set**: frontend/src/stores/photoSource.ts, frontend/src/api/endpoints/images.ts, frontend/src/components/fill/PhotoFill.vue, frontend/src/views/ImageStudio.vue
- **Provides**: —
- **Consumes**: C-API-SOURCE@1, C-API-GENERATE@1 (design.md §2.2)
- **Blocked by**: none（HTTP 形状由合同冻结）
- **Deliverable**: 新文件 stores/photoSource.ts 的 Pinia store `usePhotoSourceStore`（state: sourceAssetId/previewUrl；actions: set/clear）；images.ts 的 `AnalyzeResult.source_asset_id?: number`、`GenerateImagesBody.source_asset_id?: string` 与 `auto_source?: boolean`、`GenerateImagesResult.consistency_degraded?: boolean` 与 `note?: string`、`SourceImage` 类型与 `listSources(limit?)` 封装；PhotoFill.vue 识别成功时 `store.set(result.source_asset_id, 本地 dataURL 预览)`（保留既有 diff/写入逻辑）；ImageStudio.vue 生图时无手动参考则带 `source_asset_id`、参考来源徽标（用户上传/拍照原图/首图）、清除参考按钮（store.clear() 回首图模式）、降级时展示 note。样式全走 var(--*) token，无序列式动画，vue-tsc 严格模式可过。

## T6: 验收与交付 — 全量 pytest、真实生图流程、openapi、码道日志

- **Objective**: 真实执行 M22 验收（pytest 全绿 + Seedream 真实流程 a-d）并产出 openapi 与码道日志。
- **Requirements**: 全部（验收口径 1-5）
- **Write set**: docs/api/openapi.json, docs/codearts-log/M22-image-consistency-2026-12-03.md
- **Provides**: —
- **Consumes**: C-STORAGE-SOURCE@1, C-API-SOURCE@1, C-API-GENERATE@1, C-AGENT-ANCHOR@1 (design.md §2.2)
- **Blocked by**: T4（证据：验收口径 1 要求全量 pytest 含 T4 用例全绿；T4 完成蕴含 T1/T2/T3 完成，openapi 导出与真实流程依赖全部实现就位）
- **Deliverable**: 运行 `python scripts/export_openapi.py` 后 docs/api/openapi.json 新增 `/api/v1/images/sources` 与 `/api/v1/images/sources/{asset_id}/content` 两个路径；docs/codearts-log/M22-image-consistency-2026-12-03.md 记录（全量 pytest 统计、真实流程 a-d 的逐步真实输出：analyze 的 source_asset_id、带参生图主图 URL、auto_source 场景图 URL、count=3 首图参考日志证据、两图对比的一致性说明与诚实局限、openapi 路径数变化、新增用例清单）。真实流程用 TestClient 脚本（临时文件，不入库）走 .env 真实模型配置；验收完成后不得擅自 commit（staged 与否遵循停等确认纪律）。