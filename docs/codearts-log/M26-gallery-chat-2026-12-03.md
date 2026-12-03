# M26 图集批量删除与产品分析段追问（2026-12-03）

## 一、任务与分支事实

- 任务：A 图集批量删除 `POST /api/v1/images/batch-delete`；B `POST /api/v1/tasks/{task_id}/chat` 的 section 增加 `product`。契约出自 `docs/design/report-followup-and-gallery-delete-handoff.md`（33 行，预置 untracked，未改动）。
- 分支：`feat/m26-gallery-chat`。**分支基点说明（诚实记录）**：本地 `feat/v6-baseline` = a6b959f（含 m25 测试修复），领先 `origin/feat/v6-baseline`（753c7e0）一个提交；从 origin 切换会与工作区预置前端改动（13 个 M 文件）冲突。按用户意图「最新 baseline a6b959f」从本地 HEAD 建分支，等价于 origin + a6b959f 修复。
- 基线实测：`python -m pytest -o addopts= -q --tb=no` 在 a6b959f = **949 passed**（278.31s），与任务书一致。
- 前端预置未提交改动（images.ts / ChatPanel.vue / ImageStudio.vue 等 13 文件）全程未触碰。

## 二、任务 A：图集批量删除

### 软删除机制选择（任务书要求说明两种方式）

现有图集（image_asset）**没有**软删除机制，本次二选一：

| 方式 | 说明 | 结论 |
| --- | --- | --- |
| **软删除（采用）** | ImageAsset 加 `deleted_at` 列（0=未删除）；列表/单查过滤，记录与归属信息保留 | 幂等重试天然成立：软删记录仍保留 `owner_id`，重试校验通过并返回相同回执；一次 ALTER 幂等补列即可 |
| 物理删除 + 删除记录表（未采用） | 物理删行 + 新表保存 (asset_id, owner_id, deleted_at) 供重试核对 | 物理删后幂等必须靠新表重建归属，双份数据一致性复杂；无收益 |

### 实现

- `models.py`：ImageAsset 加 `deleted_at: float = 0.0`；`db.py` 幂等补列（ALTER ADD COLUMN DEFAULT 0，旧行回填）。
- `repository.py`（Protocol + Memory + SQL 三处）：
  - `get_image_any(asset_id)`：含已软删记录，投影带 `deleted_at`，仅供 batch-delete 幂等重试校验归属；
  - `soft_delete_images(asset_ids)`：只删未删的（`deleted_at == 0`），返回本次新删行数，幂等重试返回 0；
  - `get_image` / `list_images` / `list_source_images`：已软删记录视为不存在（既有投影形状不变，M22 的 `SOURCE_GET_FIELDS` 精确断言不破坏——首版 Memory 投影多带 `deleted_at` 键导致 1 例红，已修正复验）。
- `images_v1.py`：`POST /api/v1/images/batch-delete`
  - 校验链：ids 非数组或不在 1-60 个 → 400 `VALIDATION_ERROR`；逐项 `isinstance(int)` 且排除 bool 且 ≥1（0/负数/浮点/字符串/null 一律 400）→ 去重（保序）；
  - 整批校验通过才删：任一 ID 不存在或归属不匹配（scope 非 None 时）→ 整批 404 `NOT_FOUND`「图片不存在」，**原列表保留**；
  - 成功 → `soft_delete_images` → DB 提交后清理本服务控制的独占文件（`/static/generated/<fname>`，basename 防路径穿越，尽力而为不抛错）→ 返回 `{"deleted_ids": [...]}`（与请求去重后一致）。

### 裁量说明

1. **混入其他账号图片 → 整批 404 而非 400**：任务书规则 8 与验收项「（或按既有权限策略）」给了口径；既有策略（`GET /images/sources/{id}/content`）是「不存在/非本人一律 404 不泄露存在性」，批量接口沿用同策略（校验通过才删的整批语义不受影响——什么都不删）。
2. **拍照原图索引同步**：source 记录软删后，`/api/v1/images/sources` 列表排除、content 端点 404、生图 `source_asset_id` 参考解析（走 get_image）视作不存在 → 404、auto_source 静默跳过。
3. **外部托管链接与共享文件**：外部模型服务 URL / data URL 无本地文件，随记录软删即「移除」；photo_intake 引用记录按现有保留规则不动；**source 软删后 data 原图字节仍保留在 DB**（软删除不抹数据），存储回收如需抹字节另行处理——诚实记录。

## 三、任务 B：产品分析段追问

- `chat_v1.py`：`CHAT_SECTIONS` 加 `product`（→ 五段）；product 上下文走既有 `str(result.get(section, ""))` 分支，服务端从已授权任务（`require_task` 归属校验）读取**当前产品分析正文**作回答依据。
- 响应形状：非 demo 分支由 `{"answer"}` 统一改为 `{"answer", "demo": False}`（handoff 明确「延用 {answer, demo:false} 响应」）；demo 分支 `demo: True` 不变。全测试库核查：现有用例只断言 404/状态码与 demo:true 用例形状，此改动零破坏（实测佐证）。
- 错误：正文为空（`product: ""`）或旧任务/降级任务缺 product 段 → 400 `VALIDATION_ERROR`（复用既有「本页暂无报告内容」路径）；演示模式行为与四段一致（不因缺正文拒绝）。
- `schemas.py`：`ChatV1Request.section` 加 description「追问段落：product / insight / listing / compliance / quality，缺省 insight」（OpenAPI 说明更新；未用 Literal 枚举——那会把非法 section 的 400 VALIDATION_ERROR 变成 pydantic 422，破坏既有错误码契约）。
- 会话记录：按任务与段落落库（`append_chat(tid, "product", ...)`），既有机制直接复用。

## 四、验收（真实执行）

- **最终全量：`python -m pytest -o addopts= -q --tb=short` = 975 passed / 0 failed**（262.18s）= 基线 949 + 新增 26。
- 新增 26 用例（`backend/tests/api/test_v1_m26_gallery_chat.py`，要求 ≥15）：
  - A 组 17：回执形状、刷新后排除、幂等重试相同回执、ids 去重、混入他人整批 404+原列表保留（visitor 身份）、缺失 ID 整批 404+保留、空 ids 400、61 个 400、非法类型参数化 7 例（0/负数/浮点/字符串/bool/null/混合，均 400 且列表保留）、source 索引同步（列表排除 + content 404）、本地独占文件 DB 提交后清理（monkeypatch GEN_DIR 到 tmp_path，外部 URL 记录同时删除无副作用）；
  - B 组 9：demo 追问+落库（user/assistant 两条）、demo 不要求正文（v1 降级任务也 demo:true）、visitor 跨任务 404、四段 demo 仍可问、非 demo context 精确断言（含产品正文、不含 insight 正文，`answer_question` 实参捕获）、空正文 400、旧任务缺段 400、admin→user 跨账号 404、四段非 demo 仍可问且 demo:false。
- openapi：paths 79 → **80**（`/api/v1/images/batch-delete` +1；ChatV1Request.section description 含 product）。导出命令 `python scripts/export_openapi.py`，落盘 `docs/api/openapi.json`。
- 过程修复（真实记录）：① 首版编辑误删 images_v1.py 的 `_deps` import 行（force_demo NameError 致 A 组 6 例红），补回后复验；② Memory get_image 投影多带 deleted_at 键违反 M22 形状断言（1 例红），收敛为「含删查询才带该键」后 60 例（仓储 34 + M26 26）复验绿。

## 五、局限与未覆盖

- ruff 未执行（本机未装，沿既有口径：py_compile 全部通过 + 全量 pytest 为准）。
- 验收为 API 级（TestClient）；未做真实浏览器多选交互（前端已就绪且任务书要求不改前端）。
- 软删除不回收 DB 内 data 原图字节与本地文件之外的存储（如未来 OBS 对象）——按 handoff「可在数据库提交后清理」的最低语义落地，仅覆盖 `/static/generated/` 独占文件。
- batch-delete 未加显式限流/审计（与图集既有接口同级；machine/legacy 身份免隔离沿用既有 `_access` 语义）。
- 非 demo chat 响应形状变更（加 `demo: False`）是全接口级统一，前端 `body.demo ?? false` 兼容，但严格说是契约面变化——已在第三节说明理由（handoff 明文）。

## 六、改动清单

- 后端（7 改 + 1 新）：`app/api/v1/chat_v1.py`、`app/api/v1/images_v1.py`、`app/api/v1/schemas.py`、`app/storage/db.py`、`app/storage/models.py`、`app/storage/repository.py`、`docs/api/openapi.json`（重新导出）+ `backend/tests/api/test_v1_m26_gallery_chat.py`（新增）。
- 分支 `feat/m26-gallery-chat`（基点 a6b959f），未 commit，停等用户验收确认。