# M33 图片持久化 · 交付日志（2026-12-05）

分支 `feat/m33-image-persist`（worktree m33-wt 隔离交付），基点 `origin/feat/v6-baseline` = `ec4c973`（任务书口径 1155 passed）。
契约来源：`docs/design/image-preview-backend-handoff.md`（80 行，主工作区未提交预置文件，随任务书读入）。

## 一、交付目标

把生成图片持久化为私有资产：每张成功图片先保存字节 → 写 `image_asset` → 返回应用自己的同源 URL（`/api/v1/images/{id}/content/original.<ext>`），让图片在刷新、重新登录、服务重启后仍可读取；供应商临时 URL、`/static/generated/` 公开静态、Base64 data URL 不再作为图集对外地址。

## 二、接口改动

### POST /api/v1/images/generate（改造）
- 响应条目从供应商形态（`url`/`image_path`/`image_url`/`image_b64`）改为 `{"id", "url"}`；`url` 为同源内容地址，filename 固定 `original.png|jpg` 与资产实际格式一致。
- 演示模式走同一保存流程：Pillow 渲染字节 → 私有资产 → `image_asset`（`demo: true` 保留；不再落 `/static/generated/`）。
- 真实模式三形态字节来源：`image_b64` 解码（魔数+大小校验）、`image_url` 走 `safe_download_image`（沿用 SSRF 白名单与 20MB 上限）、`image_path` 读公开静态中转文件后**立即删除**（不留未鉴权副本）。
- 部分成功：失败图片（error dict / 无字节 / 魔数非法 / 超限 / 保存失败）不写入历史图集、不进响应；全部失败沿用现有 `IMAGE_GENERATE_FAILED`（400）。
- 文件写入但记录提交失败 → 同步清理该次独占文件后再失败（`_save_asset_record` try/except + `objects.delete_asset`）。
- `consistency_degraded` / `note` 语义保持（M22 首图参考降级文案逐字符不变）；请求参数零改动（含 M22 `source_asset_id` / `auto_source`）。

### GET /api/v1/images（改造）
- 投影 6 键形状不变（`id/kind/scene/url/demo/created_at`，M5a 断言锁定），`url` 统一为同源内容地址。
- 旧记录惰性迁移（无需网络的两类）：①`/static/generated/` 本地文件仍在 → 读字节落私有资产并回填记录；②库内 Base64（data: URL）→ 解码校验后落私有资产。迁移成功后续请求直接走记录存储键，不重复落盘。
- 供应商旧链接 / 文件已丢失 / Base64 非法 → `url` 返回空字符串（前端显示「图片暂不可用」），条目保留。
- 账号范围、倒序、limit（1..60 夹取）、排除软删、拍照原图列表接口（`/images/sources`）全部保持。

### GET /api/v1/images/{asset_id}/content/{filename}（新增）
- 先校验会话范围与软删除状态（失效 Cookie → 401 `SESSION_EXPIRED`；不存在/非本人/已删 → 404 不泄露存在性），再从存储读取。
- `filename` 只用于校验和展示（必须等于 `original.<format>`），读取位置由资产记录的存储键（`object_key`）决定，无键时回退库内 `data` 字节。
- 200：原图二进制 + `Content-Type: image/png|image/jpeg` + `Content-Disposition: inline` + `Cache-Control: private, no-store` + `X-Content-Type-Options: nosniff`。
- 404：ID 不存在 / 不在会话范围 / 已删除 / 格式后缀不匹配 / 存储键对应文件缺失（永久）。
- 503 `SERVICE_UNAVAILABLE`：存储暂时不可用（读文件的非 FileNotFoundError OSError，与永久缺失区分）。
- 只读不调模型/供应商；访客按演示范围、管理员遵循图集现有归属规则、machine（X-App-Key）沿用免隔离。

### POST /api/v1/images/batch-delete（保持协议）
- 幂等回执、整批 404、400 校验全部不变；软删提交后新增私有文件物理回收（每张图独占存储键，无共享引用），旧 `/static/generated/` 文件清理逻辑保留。

## 三、存储设计

- `objects.py` 新增私有资产 API：`save_asset`（local: `assets/<32hex>.<ext>` 落 `ASSET_STORAGE_DIR`（默认 `backend/data/assets/`，部署可指持久挂载点）；obs: `generated-assets/` 私有对象，上传失败回落 local） / `load_asset`（FileNotFoundError=永久缺失，其他 OSError=暂时不可用） / `delete_asset` / `cleanup_assets`。
- 读取键形态用正则 `^assets/[0-9a-f]{32}\.(png|jpg)$` 白名单校验，防路径穿越。
- `ImageAsset` 新增 `format`（png/jpg）与 `object_key` 两列，`db.py` 幂等补列；`key`（url）列对新资产存空串——展示地址由存储键派生，读取位置以存储键为准，不依赖 url 列。
- 双仓储（Memory/SQL）`add_image` 补 `format/object_key` 参数、投影补两键、新增 `set_image_object`（惰性迁移回填）；`get_image`/`get_image_any` 投影带新键（M22 的 get_image 键集无断言，已核实），路由层 `list_images` 显式重建 6 键投影（列表响应形状不变）。
- 新资产绝不进 `/static/generated/` 公开静态：演示图改为内存渲染（`demo/image.py` 抽出 `generate_demo_image_bytes`，legacy `/api/generate-image` 兼容路径仍落盘）；真实模式 `image_path` 中转文件保存后即删。

## 四、旧图迁移

- 图集读取时惰性迁移两类（本地文件 / 库内 Base64），无网络操作，不拖慢列表（供应商链接不做惰性下载）。
- 受控迁移脚本 `scripts/migrate_image_assets.py`：`--download-remote` 启用供应商 https 链接下载（`safe_download_image` 安全策略），`--dry-run` 只统计；输出 migrated / already / kept(无字节) / failed / skipped 分类统计。已软删记录不在图集范围自然跳过。

## 五、测试

- 新增 `backend/tests/api/test_v1_m33_image_persist.py` **35 用例**（任务书要求 ≥25）：演示/真实保存流程、内容端点头与 404/401/503、JPG/PNG 扩展名与字节匹配、生成顺序、部分成功（3 张 2 成功）、全部失败不写记录、非法魔数/超限拒绝、DB 提交失败清理文件、sqlite 重启模拟、跨账号/访客/machine、删除后 404+物理回收、旧图三类迁移、缓存头、形状锁定。
- 测试适配（接口按任务书重定义，断言随契约更新、未放松）：
  - `test_v1_m5a.py`：generate 条目 `{"id","url"}` + 图集 url 同源（原断言 `/static/generated/`、条目 `demo` 键已随新契约调整）；legacy `/api/*` 形状断言未动（legacy 路由未改）。
  - `test_v1_m22_image_consistency.py`：`SECOND_DATA_URL` 换合法 PNG 魔数字节（M33 新增保存前魔数校验）；两条降级用例适配「失败图片不写入历史」（error dict 不再进响应，`images` 只含成功条目，degraded/note 语义逐字符保持）。
  - `tests/unit/test_image_asset_repo.py`：仓储层投影断言随 M33 新键更新——`list_images` 投影新增 `REPO_LIST_FIELDS = 契约 6 键 + owner_id/storage/format/object_key`（对外路由形状仍是契约 6 键）；`get_image` 投影（`SOURCE_GET_FIELDS`）补 `format/object_key`。路由响应形状断言未动。
  - `tests/unit/test_m24_image_prompt.py`：demo 分支形状断言随新契约更新为 `{"id","url"}` + content URL（原守护点「demo:true + 单张」保持）。
- `tests/conftest.py` 新增 autouse `_isolate_asset_dir`：资产目录指向用例临时目录，测试不污染 `backend/data/assets`。
- 全量结果：见第七节。

## 六、OpenAPI

- paths 95 → 96（+1：`/api/v1/images/{asset_id}/content/{filename}`）。
- generate 200 响应补 `{images:[{id,url}], demo, consistency_degraded, note}` schema；images 列表补图集条目 schema（url 注明同源地址与空串语义）；content 端点 200 为 `image/png`+`image/jpeg` 二进制（format: binary），401/404/503 为统一错误信封 schema。响应 schema 采用与 `brand_operations_v1.py` 先例一致的手工 content schema（FastAPI 0.162 对 responses 中 pydantic 模型的 `{"model": X}` 形式在 app.openapi() 阶段触发 ForwardRef 未定义错误，实测排除，未改运行时行为）。

## 七、验收结果（真实执行）

- 全量 pytest：**1191 passed / 0 failed / 0 error**（junitxml 实测；基线 ec4c973 collect 1156，任务书口径 1155 passed，净增恰好 35 = 新增 35 用例，零删除零改名）。

## 七点五、真实流程验收（任务书第六节）

`backend/acceptance/m33_regress_acceptance.py`（uvicorn 子进程 + 真实 HTTP + sqlite + 临时资产目录，环境变量显式覆盖 .env 强制演示模式），**13/13 PASS**：

```
PASS 服务启动
PASS 1. 演示生成 3 张返回同源 URL | status=200 demo=True n=3
PASS 2.1-2.3 打开 URL 原图可达（200 + image/png + inline + private,no-store + nosniff + PNG 魔数）
PASS 3. 刷新后图集 URL 一致
PASS 5. 保存原图扩展名与字节类型匹配（main + detail 长图 PNG 魔数与扩展名一致）
PASS 6.0 admin 登录
PASS 6.1 账号 A 打开自己的图（200）
PASS 6.2 未登录访客访问账号 A 的图 → 404
PASS 7. batch-delete 后旧 URL → 404
PASS 4. 重启服务后演示图 URL 仍可访问（ok=3/3，真实进程终止 + 全新 engine 重开 sqlite）
PASS 4.1 重启后图集 URL 不变
=== M33 验收：13/13 PASS ===
```

JPG 扩展名与字节匹配由单测 `test_jpg_extension_matches_bytes` 覆盖（演示图统一 PNG 合成；真实模式 JPEG 字节来源走 `original.jpg` + `image/jpeg`，单测断言 Content-Type 与魔数一致）。

## 八、局限
  1. ruff 未执行（本机未装，以 py_compile + 全量 pytest 为准）。
  2. OBS 私有对象读写为按 SDK 语义实现（putContent/getObject），无真实 OBS 凭据环境，未实测——缺凭据时自动回落 local。
  3. 软删不抹库内 `data` 原图字节（M26 已声明局限，本阶段保持）；供应商旧链接不迁移时图集显示「图片暂不可用」，需运维在受控环境跑迁移脚本补齐。
  4. 迁移脚本在 memory 仓储环境自动回落 sqlite 引擎初始化（面向生产库），对 memory 数据无意义。

## 九、红线自检

- 未改生图请求参数（`GenerateImageRequest` 零改动，schemas.py 无 diff）。
- 未改批量删除协议（回执/幂等/校验全保持）。
- 新资产未放 `/static/generated/`（演示改内存渲染、真实中转文件即删、私有目录白名单键）。
- 未压缩原图（保存完整字节，格式仅按魔数识别命名）。
- 前端零改动（契约向前兼容：`url` 直接可用）。