# M22 生图主体一致性 — design.md

基线：feat/v6-baseline(343c799) 上的 feat/m22-image-consistency 分支。Seedream（doubao-seedream-5-0-pro-260628）已实测可用，seed 不可靠（不实现 seed 逻辑）。参考图能大幅提升一致性但不保证 100%，交付物须诚实标注。

# 1. Requirements

## 1.1 Requirement Areas

### R1: 拍照识别原图保存（source asset）
当非 demo 的 `/api/v1/images/analyze` 识别成功时，系统须把上传原图存入 image_asset（kind="source"、owner_id=当前用户、storage=当前实际后端标识、原图字节随记录保存），并在响应中返回 `source_asset_id`。
- While 演示模式（forced 或未配置），the system shall 不保存任何 source 记录、响应不含 source_asset_id。
- If 识别失败（异常/错误响应），the system shall 不产生 source 记录。

### R2: source 图列表与内容读取
系统须提供 `GET /api/v1/images/sources`，返回当前用户最近的 source 图 `[{id, url, created_at}]`，limit 默认 10，跨账号严格隔离；`url` 须指向 `GET /api/v1/images/sources/{asset_id}/content`，后者按归属校验后返回原图字节与正确 Content-Type。
- While legacy/machine（X-App-Key）身份，the system shall 不做隔离（与既有 owner_scope 语义一致）。
- If 请求者与 source 记录 owner 不匹配（user/admin/visitor），the system shall 返回 404 NOT_FOUND（不泄露存在性）。

### R3: 生图三层参考图优先级
`POST /api/v1/images/generate` 须按以下优先级解析参考图：
① 请求体 `reference_image`（用户手动上传，已有）；② `source_asset_id` 指定的拍照原图；③ `auto_source=true` 时当前用户最近一张 source 图；④ 都没有且 count>1 时，第 1 张文生图作第 2..N 张的参考（首图参考）。
- If `source_asset_id` 非法（非数字 / 不存在 / 非 source / 非本人），the system shall 返回 400 VALIDATION_ERROR 或 404 NOT_FOUND（见合同）。
- If 首图生成失败或首图字节提取失败，the system shall 后续张降级为纯文生图，且响应置 `consistency_degraded=true` 并给出 note："首图生成失败，后续图已降级为文生图，主体一致性不保证"。
- The system shall 在响应中恒返回 `consistency_degraded: bool`（未降级为 false）；note 仅降级时非空。
- While 演示模式，the system shall 保持现有 demo 行为完全不变（不解析参考图、不产生 consistency_degraded 语义变化）。

### R4: 主体锚定提示词
新增确定性（无 LLM 调用）的 `build_subject_anchor(product, description, kind)`，从产品名与描述中提取材质/颜色/结构/容量要素，生成主体锚定短语；`_build_prompt` 须把锚定短语注入提示词最前面（所有 image_kind）。
- If 无任何要素命中，the system shall 返回空串，提示词与现状完全一致（零破坏）。
- The system shall 不做网络/LLM 调用（纯函数、确定性词表规则）。

### R5: 前端配合
PhotoFill.vue 识别成功后须把 `source_asset_id` 存入 Pinia store 并保留照片预览（用户能看到"已拍照"）；ImageStudio.vue 生图时须在无手动参考图的情况下自动携带 `source_asset_id`，须显示参考来源（用户上传 / 拍照原图 / 首图），并允许清除参考（改回首图模式）。
- The system shall 样式统一走 tokens.css 设计变量（var(--*)），不硬编码颜色/字号，不加序列式动画，只做状态可见性。

### 验收口径（真实执行，来自用户）
1. pytest 全绿（基线 767 + 新增 ≥15）。
2. 真实流程：上传商品照片 → analyze 得 source_asset_id → 生图带 source_asset_id 出主图 → 再生场景图（不传参考）auto_source 自动用同一张 → 下载两张对比主体一致性。
3. count=3 无参考 → 第 2/3 张用首图作参考（日志可见）。
4. 日志含三张图 URL + 一致性说明，写 docs/codearts-log/M22-image-consistency-2026-12-03.md。
5. openapi 更新（新增 /api/v1/images/sources 与 /api/v1/images/sources/{asset_id}/content 两个路径，用户要求 +1 /images/sources，content 端点为 url 字段可用的必要补充，日志中如实说明）。

# 2. Technical Design

## 2.1 Architecture and Implementation Boundaries

- 后端三层改动，互不重叠：
  - **storage 层**：ImageAsset 表加 `data` 二进制列（原图字节）；仓储加 `get_image` / `list_source_images`、`add_image` 加 `data` 参数、`list_images` 过滤 source；db.py 幂等迁移（照抄 owner_id 的 ALTER 模式）。
  - **api 层**：images_v1.py 的 analyze 保存 source + sources 列表 + content 端点 + generate 三层解析；schemas.py 加两个请求字段。
  - **agents 层**：subject_lock.py（新，纯函数）+ image_gen.py（_build_prompt 注入锚定语、新增 extract_reference_bytes）。
- 参考图传递仍走既有 `reference_image`（base64 data URL）通道：source/首图统一在后端转成 data URL 后传给 `generate_scene_image`，其内部 images.edit 失败自动降级文生图的既有逻辑不变。
- 首图字节提取三种形态：`image_b64`（直接解码）、`image_path`（读 GEN_DIR 落盘文件）、`image_url`（safe_download_image，https+白名单）；任一失败 → 降级标注，不中断。
- 前端：新建 photoSource.ts（Pinia）承载 source_asset_id 与本地预览 dataURL；images.ts 类型扩展；PhotoFill.vue / ImageStudio.vue 按合同接线。
- out of scope：seed 逻辑（实测不可靠，用户明确不做）；demo 模式行为变化；图集 UI 结构重排；OBS 上传原图（storage 字段仅作后端标识记录，原图字节始终随 DB 记录保存，读取以 DB 为准）。

## 2.2 Interface Contracts

### C-STORAGE-SOURCE@1: image_asset source 记录与仓储扩展（READY）
- Provider: storage 层（backend/app/storage/models.py、db.py、repository.py）；Consumers: api 层 images_v1.py（T2）、测试 T4
- Public surface（精确）:
  - models.py `ImageAsset` 新增列：`data: Optional[bytes]`（`sa_column=Column(LargeBinary, nullable=True)`；从 sqlalchemy 追加导入 `LargeBinary`）。其余列不变。
  - db.py 既有幂等迁移处：追加 `ALTER TABLE image_asset ADD COLUMN {optional}data BLOB`（postgresql 前缀 `IF NOT EXISTS` 与 owner_id 行完全一致；旧库补列、新库 create_all 已含）。
  - repository.py `TaskRepository` Protocol + `MemoryRepository` + `SqlRepository` 三处同步：
    - `add_image(self, kind: str, scene: str, url: str, demo: bool, task_id: str = "", storage: str = "local", owner_id: str = "", data: bytes = b"") -> dict`：新增末位关键字参数 `data`；返回 dict 形状不变（`{"id","kind","scene","url","demo","created_at"}`）。
    - `get_image(self, asset_id: int) -> Optional[dict]`：按主键取单条；命中返回 `{"id","kind","scene","url","demo","created_at","owner_id","storage","data"}`（data 为 bytes，可为 b""）；未命中返回 None。
    - `list_source_images(self, limit: int = 10, owner_id: Optional[str] = None) -> list`：只取 `kind == "source"`；owner_id 非 None 时过滤；按 `created_at desc, id desc`；limit 夹取沿用 `_clamp_image_limit`（1..60）；返回 `{"id","kind","scene","url","demo","created_at","owner_id","storage"}`（不含 data）。
    - `list_images`（两实现）：过滤掉 `kind == "source"`（图集语义不变）。
- Failure semantics: `add_image` 为纯 INSERT（无唯一约束，每次识别新增）；`get_image`/`list_source_images` 只读。memory 实现的 data 存内部 dict；sql 实现存 ImageAsset.data。
- Interaction semantics: 一次 analyze → 一次 add_image(kind="source")；重复 analyze 同一张图产生两条 source 记录（允许）。READY。

### C-API-SOURCE@1: analyze 保存原图 + sources 两个端点（READY）
- Provider: api 层（backend/app/api/v1/images_v1.py）；Consumers: 前端 images.ts/PhotoFill.vue/ImageStudio.vue（T5）、测试 T4
- Public surface（精确）:
  - `POST /api/v1/images/analyze`：非 demo 且 `analyze_product_image` 成功时，返回前执行 `repo.add_image(kind="source", scene="", url="", demo=False, task_id="", storage=storage_backend(), owner_id=owner_key(request), data=image_bytes)`，并在响应 dict 注入 `"source_asset_id": <int>`。demo 分支与识别失败路径（400/错误响应）不注入、不保存。
  - `GET /api/v1/images/sources?limit=10`：响应 `{"sources": [{"id": int, "url": str, "created_at": float}]}`；查询 `repo.list_source_images(limit=limit, owner_id=owner_scope(request))`；limit 路由层夹取 `max(1, min(60, limit))`；`url` 恒为 `/api/v1/images/sources/{id}/content`（相对路径）。
  - `GET /api/v1/images/sources/{asset_id}/content`：`repo.get_image(asset_id)`；未命中 / `kind != "source"` / 归属不匹配（`owner_scope(request)` 非 None 且不等于 `asset["owner_id"]`）→ `ApiError("NOT_FOUND", "图片不存在", 404)`；命中 → `Response(content=asset["data"], media_type="image/jpeg" or "image/png")`（用既有 `security.sniff_image_kind(asset["data"][:16])` 判定，None 视为 png）。legacy/machine（owner_scope=None）不隔离。
- Failure semantics: analyze 保存与识别在同一成功路径内完成（保存失败按既有异常语义走 400 IMAGE_GENERATE 类错误不适用——直接让 DB 异常冒泡为 500，不吞识别结果）；content 端点 data 为空 bytes 时返回 200 + 空 body。
- Interaction semantics: 404 不区分"不存在"与"非本人"（不泄露存在性）；无状态副作用（analyze 的 add_image 除外）。READY。

### C-API-GENERATE@1: 生图三层参考图解析（READY）
- Provider: api 层（backend/app/api/v1/images_v1.py、schemas.py）；Consumers: 前端 ImageStudio.vue（T5）、测试 T4
- Public surface（精确）:
  - schemas.py `GenerateImageRequest` 追加：`source_asset_id: str = ""`、`auto_source: bool = False`（既有字段不动）。
  - generate_image_v1 参考图解析（逐级回退，取第一个命中）：
    1. `req.reference_image` 非空 → 直接作参考（不读库）。
    2. 否则 `req.source_asset_id` 非空 → `int()` 失败 → `ApiError("VALIDATION_ERROR", "source_asset_id 非法", 400)`；`repo.get_image()` None / `kind != "source"` / 归属不匹配（同 C-API-SOURCE@1 规则）→ `ApiError("NOT_FOUND", "拍照原图不存在", 404)`；`data` 空 → `ApiError("VALIDATION_ERROR", "拍照原图数据缺失", 400)`；否则转 base64 data URL（mime 嗅探同 C-API-SOURCE@1）作参考。
    3. 否则 `req.auto_source` 为 True → `repo.list_source_images(limit=1, owner_id=owner_scope(request))`；命中同上转 data URL；空 → 落第 4 级。
    4. 都没有且 `count > 1` → 第三层首图参考。
  - 第三层执行流（非 demo 分支循环改造）：
    - 第 1 张：`image_gen.generate_scene_image(...)` 正常调用（无 reference_image）。
    - `image_gen.extract_reference_bytes(first_item)` 成功 → 转 base64 data URL，第 2..N 张调用全带该 reference_image；`consistency_degraded=False`。
    - 首图为 error dict 或提取返回 None → 第 2..N 张仍文生图；响应置 `consistency_degraded: true` 且 `note: "首图生成失败，后续图已降级为文生图，主体一致性不保证"`（首图 error dict 照旧放 images[0]）。
  - 响应形状（非 demo）：`{"images": [...], "consistency_degraded": bool}` + 降级时额外 `"note": str`；`consistency_degraded` 恒在。第 1/2 级命中或 count==1 时恒 false 且无 note。
  - 落库：每张成功结果照旧 `repo.add_image(kind, scene, url, demo=False, storage, owner_id)`。
  - demo 分支完全不变（响应仍 `{"images": [...], "demo": True}`）。
- Failure semantics: source_asset_id 校验错误在任何生图调用之前发生（无半次生成）；第三层一切失败收敛为降级标注，不抛错。
- Interaction semantics: owner 校验复用 C-API-SOURCE@1 同一条规则；`int(req.source_asset_id)` 在校验链最前。READY。

### C-AGENT-ANCHOR@1: 主体锚定与首图字节提取（READY）
- Provider: agents 层（backend/app/agents/subject_lock.py 新文件、backend/app/agents/image_gen.py）；Consumers: image_gen._build_prompt（同文件）、api 层 images_v1.py（T2 消费 extract_reference_bytes）、测试 T4
- Public surface（精确）:
  - `subject_lock.build_subject_anchor(product: str, description: str, kind: str) -> str`：纯函数、无 IO、无打印（PREFERENCE_18）。确定性词表规则：从 `product + " " + description` 中按固定词表提取要素——材质（不锈钢/玻璃/陶瓷/塑料/硅胶/棉/涤纶/皮质/铝合金/竹木…）、颜色（黑/白/红/蓝/绿/粉/灰/金/银/透明…）、容量（正则 `\d+(\.\d+)?\s*(ml|ML|mL|L|oz|克|g|kg)`）、结构（带盖/翻盖/弹盖/吸管/提绳/折叠/便携/保温/保冷…）；命中 ≥1 项时返回 `"主体锚定：材质x、颜色y、容量z、结构w（按实际命中拼接，无命中项不出现）；多张图须保持同一主体外观、颜色与材质"` 风格的中文短语（单句，逗号分隔）；零命中返回 `""`。`kind` 参数仅参与措辞（如 detail 类强调"同主体不同构图"），不改变提取逻辑。
  - `image_gen._build_prompt`：函数签名不变；开头注入锚定语——`anchor = build_subject_anchor(product, description, image_kind)` 非空时 prompt = `anchor + "。" + 既有拼接结果`；为空时与现状逐字符一致。
  - `image_gen.extract_reference_bytes(item: dict) -> Optional[bytes]`：输入为 `_normalize_image_response` 的输出 dict。`image_b64`（data URL）→ 解码返回 bytes；`image_path`（"/static/generated/<fname>"）→ 读 `GEN_DIR` 下对应文件；`image_url` → `safe_download_image(url)`（https+白名单+20MB 上限，异常返回 None）；三者皆无 / 任何异常 → 返回 None（不抛）。
- Failure semantics: build_subject_anchor 永不抛错（输入 strip 后空串 → ""）；extract_reference_bytes 永不抛错，失败收敛为 None。
- Interaction semantics: subject_lock 不 import image_gen（无循环依赖）；image_gen 顶部 `from .subject_lock import build_subject_anchor`。READY。

## 2.3 Service Interaction Matrix & Open Decisions

### 服务交互矩阵（跨任务调用的唯一权威表）

| Caller | Callee | Method | Transaction boundary | Lock order | Idempotency |
| ------ | ------ | ------ | -------------------- | ---------- | ----------- |
| images_v1.analyze_image_v1 (T2) | repository (T1) | `add_image(kind="source", data=bytes, owner_id=owner_key)` | 单 INSERT，独立事务（sql 实现内 session） | 无锁（单行插入） | 非幂等：每次识别新增一条 source |
| images_v1.generate_image_v1 (T2) | repository (T1) | `get_image(asset_id)` / `list_source_images(limit=1, owner_id=owner_scope)` | 只读，无事务 | 无 | 只读天然幂等 |
| images_v1.generate_image_v1 (T2) | image_gen (T3) | `extract_reference_bytes(item)` | 无事务（读盘/HTTP 下载） | 无 | 只读天然幂等；失败收敛 None |
| images_v1.generate_image_v1 (T2) | image_gen (T3) | `generate_scene_image(..., reference_image=data_url)` | 无事务（外部 HTTP 生图） | 无 | 非幂等（每次真实生图）；降级策略在 image_gen 内部既有 |
| image_gen._build_prompt (T3) | subject_lock (T3) | `build_subject_anchor(product, description, kind)` | 同模块纯函数调用 | 无 | 确定性纯函数，同输入同输出 |
| PhotoFill.vue / ImageStudio.vue (T5) | photoSource store (T5) | `set(id, previewUrl)` / `clear()` | 内存 state | 无 | 幂等（覆盖写） |
| PhotoFill.vue (T5) | images.ts analyzeImage (T5) | `POST /api/v1/images/analyze` | HTTP | 无 | 每次识别新增 source（非幂等，允许） |
| ImageStudio.vue (T5) | images.ts generateImages (T5) | `POST /api/v1/images/generate` | HTTP | 无 | 非幂等（每次生图） |

### 已定决策（无遗留 open decisions）
- 原图字节存储位置：**唯一方案** = ImageAsset.data 二进制列（DB 内），storage 字段仅记录当前后端标识；不做 OBS 上传原图、不落独立文件。
- source 的 url 表达：**唯一方案** = 相对路径 `/api/v1/images/sources/{id}/content`，由 sources 列表端点动态拼接；add_image 的 url 参数对 source 传空串。
- openapi 路径增量：**+2**（/api/v1/images/sources、/api/v1/images/sources/{asset_id}/content），日志中如实说明。
- 三层解析实现位置：**唯一方案** = 路由层（images_v1.py）逐级解析，image_gen 不感知 source 概念，只接收 reference_image。
- 降级语义：**唯一方案** = 仅第三层失败时 `consistency_degraded=true` + note；第 1/2 级参考命中或 count==1 恒 false 无 note。
- **T6 实测修订（2026-12-03）**：Ark 无 `/images/edits` 端点（SDK `images.edit` 404），原"images.edit 失败自动降级文生图"的既有逻辑会把参考图静默丢弃。参考图传递修订为：有 reference_bytes 时直打底层 `client.post("/images/generations", body=prompt/size/image=["<data_url>"])`（Ark Seedream 原生图生图，image 为 data URL 数组）；失败再降级纯文生图。`images.edit` 分支移除。此修订归属 T7（C-AGENT-REF@1）。